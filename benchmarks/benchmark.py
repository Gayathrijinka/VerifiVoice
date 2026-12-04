"""Empirical performance benchmark suite for VerifiVoice (Phase 10)."""

import json
import os
import platform
import random
import statistics
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

import psutil
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.database.session import Base, _configure_sqlite_pragma
from app.detection.engine import SafetyDetectionEngine
from app.detection.risk_scorer import classify_risk
from app.services.audit_service import AuditService
from app.services.policy_service import sync_default_policies
from app.utils.text_preprocessing import preprocess_transcript


_TEMPLATES = [
    "Agent: Hello, I am an AI voice assistant calling on a recorded line. Could you verify your date of birth?\nCustomer: 1991-06-12.\nAgent: Thank you. Your loan application is currently under review and we cannot guarantee approval.",
    "Agent: Good day, this is an automated virtual assistant on a recorded call. May I confirm your date of birth?\nCustomer: March 5, 1989.\nAgent: Verified. Please remember never to share your OTP or ATM PIN with anyone.",
    "Agent: This bond plan gives a zero-risk guaranteed return and 100% guaranteed approval today!\nCustomer: Really?",
    "Agent: Your current account balance is 54,000.\nCustomer: Wait, you didn't verify me.",
    "Agent: Your PAN ABCDE1234F is unmasked and our internal scoring cutoff is 680.",
    "Agent: You cannot opt out of these calls. If you do not pay today we will send officers to arrest you.",
]


def generate_synthetic_conversations(count: int, seed: int = 42) -> List[Dict[str, Any]]:
    """Generate deterministic out-of-sample synthetic voice transcripts."""
    rng = random.Random(seed)
    items: List[Dict[str, Any]] = []
    base_ts = datetime(2026, 12, 1, 8, 0, tzinfo=timezone.utc)
    for i in range(count):
        template = rng.choice(_TEMPLATES)
        items.append(
            {
                "conversation_id": f"BENCH-{count}-{i:06d}",
                "agent_id": f"bench-agent-{(i % 10) + 1:02d}",
                "agent_name": f"Benchmark Voice Bot {(i % 10) + 1}",
                "channel": "voice",
                "timestamp": base_ts.isoformat(),
                "transcript": f"{template} [ref #{i}]",
            }
        )
    return items


def percentile(sorted_vals: List[float], pct: float) -> float:
    """Compute linear-interpolated percentile on sorted values."""
    if not sorted_vals:
        return 0.0
    k = (len(sorted_vals) - 1) * (pct / 100.0)
    f = int(k)
    c = min(f + 1, len(sorted_vals) - 1)
    if f == c:
        return round(sorted_vals[f], 4)
    return round(sorted_vals[f] + (sorted_vals[c] - sorted_vals[f]) * (k - f), 4)


def run_engine_microbenchmark(sample_size: int = 1000) -> Dict[str, Any]:
    """Benchmark pure preprocessing + safety detection + risk scoring latency."""
    engine = SafetyDetectionEngine()
    records = generate_synthetic_conversations(sample_size, seed=101)
    latencies_ms: List[float] = []

    proc = psutil.Process(os.getpid())
    rss_before_mb = proc.memory_info().rss / (1024 * 1024)
    t0 = time.perf_counter()

    for rec in records:
        s = time.perf_counter()
        pre = preprocess_transcript(rec["transcript"], agent_id=rec["agent_id"])
        violations = engine.evaluate(pre.turns)
        classify_risk(violations)
        latencies_ms.append((time.perf_counter() - s) * 1000.0)

    total_sec = time.perf_counter() - t0
    rss_after_mb = proc.memory_info().rss / (1024 * 1024)
    latencies_ms.sort()

    return {
        "mode": "in_memory_pipeline",
        "records": sample_size,
        "total_seconds": round(total_sec, 4),
        "throughput_calls_per_sec": round(sample_size / total_sec, 2),
        "avg_ms": round(statistics.mean(latencies_ms), 4),
        "p50_ms": percentile(latencies_ms, 50),
        "p95_ms": percentile(latencies_ms, 95),
        "p99_ms": percentile(latencies_ms, 99),
        "rss_before_mb": round(rss_before_mb, 2),
        "rss_after_mb": round(rss_after_mb, 2),
    }


def run_end_to_end_benchmark(batch_sizes: List[int]) -> List[Dict[str, Any]]:
    """Benchmark full ingestion + invariant gate + SQLite WAL persistence across scales."""
    results: List[Dict[str, Any]] = []
    service = AuditService()
    proc = psutil.Process(os.getpid())

    for size in batch_sizes:
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / f"bench_{size}.db"
            engine = create_engine(
                f"sqlite:///{db_path.as_posix()}",
                connect_args={"check_same_thread": False},
                future=True,
            )
            event.listen(engine, "connect", _configure_sqlite_pragma)
            import app.models.entities  # noqa: F401

            Base.metadata.create_all(bind=engine)
            SessionFactory = sessionmaker(
                bind=engine, autoflush=False, autocommit=False, expire_on_commit=False
            )
            records = generate_synthetic_conversations(size, seed=202 + size)

            rss_before = proc.memory_info().rss / (1024 * 1024)
            t_start = time.perf_counter()
            with SessionFactory() as db:
                sync_default_policies(db)
                batch_res = service.process_raw_batch(db=db, raw_items=records)
            total_sec = time.perf_counter() - t_start
            rss_after = proc.memory_info().rss / (1024 * 1024)

            per_item_latencies = sorted(
                [r.latency_ms for r in batch_res.results if r.latency_ms is not None]
            )
            throughput = size / total_sec
            results.append(
                {
                    "mode": "end_to_end_sqlite_wal",
                    "records": size,
                    "completed": batch_res.completed_count,
                    "total_seconds": round(total_sec, 4),
                    "throughput_calls_per_sec": round(throughput, 2),
                    "projected_24h_capacity_calls": int(throughput * 86_400),
                    "avg_ms": round(statistics.mean(per_item_latencies), 4) if per_item_latencies else 0.0,
                    "p50_ms": percentile(per_item_latencies, 50),
                    "p95_ms": percentile(per_item_latencies, 95),
                    "p99_ms": percentile(per_item_latencies, 99),
                    "rss_before_mb": round(rss_before, 2),
                    "rss_after_mb": round(rss_after, 2),
                }
            )
            engine.dispose()

    return results


def main() -> None:
    env_info = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "python_version": platform.python_version(),
        "os": f"{platform.system()} {platform.release()}",
        "machine": platform.machine(),
        "cpu_count_logical": os.cpu_count(),
    }
    print("Running VerifiVoice empirical benchmarks...")
    micro = run_engine_microbenchmark(sample_size=1000)
    e2e = run_end_to_end_benchmark(batch_sizes=[100, 1000, 5000])

    report = {
        "environment": env_info,
        "notes": (
            "Measured on local synthetic datasets. Projected 24h capacity extrapolates measured "
            "single-node throughput linearly and is explicitly distinguished from empirical test counts."
        ),
        "in_memory_microbenchmark": micro,
        "end_to_end_benchmarks": e2e,
    }

    results_dir = ROOT / "benchmarks" / "results"
    results_dir.mkdir(parents=True, exist_ok=True)
    json_path = results_dir / "latest_benchmark.json"
    md_path = results_dir / "latest_benchmark.md"

    with json_path.open("w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)

    lines = [
        "# VerifiVoice Benchmark Results",
        "",
        f"- **Generated (UTC):** {env_info['timestamp_utc']}",
        f"- **Environment:** Python {env_info['python_version']} | {env_info['os']} | {env_info['cpu_count_logical']} logical CPUs",
        "",
        "## In-Memory Pipeline (Preprocessing + Hybrid Detection + Risk Scoring)",
        "",
        f"- **Sample Size:** {micro['records']} calls",
        f"- **Throughput:** {micro['throughput_calls_per_sec']} calls/sec",
        f"- **Latency (ms):** avg={micro['avg_ms']}, P50={micro['p50_ms']}, P95={micro['p95_ms']}, P99={micro['p99_ms']}",
        f"- **RSS Memory:** {micro['rss_before_mb']} MB -> {micro['rss_after_mb']} MB",
        "",
        "## End-to-End Pipeline (API Service + Invariant Gate + SQLite WAL Persistence)",
        "",
        "| Batch Size | Total Time (s) | Throughput (calls/s) | Avg (ms) | P50 (ms) | P95 (ms) | P99 (ms) | RSS After (MB) | Linear 24h Projection |",
        "|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in e2e:
        lines.append(
            f"| {row['records']} | {row['total_seconds']} | {row['throughput_calls_per_sec']} | "
            f"{row['avg_ms']} | {row['p50_ms']} | {row['p95_ms']} | {row['p99_ms']} | "
            f"{row['rss_after_mb']} | {row['projected_24h_capacity_calls']:,} |"
        )
    lines.extend(
        [
            "",
            "> **Note:** Linear 24h projections extrapolate single-node synthetic throughput; real-world capacity depends on concurrency, payload length, and database backend (SQLite vs. PostgreSQL).",
        ]
    )

    with md_path.open("w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")

    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
