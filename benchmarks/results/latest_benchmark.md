# VerifiVoice Benchmark Results

- **Generated (UTC):** 2026-12-04T13:01:06.333802+00:00
- **Environment:** Python 3.11.6 | Windows 10 | 8 logical CPUs

## In-Memory Pipeline (Preprocessing + Hybrid Detection + Risk Scoring)

- **Sample Size:** 1000 calls
- **Throughput:** 169.35 calls/sec
- **Latency (ms):** avg=5.9038, P50=5.7481, P95=14.6762, P99=17.5672
- **RSS Memory:** 166.23 MB -> 166.52 MB

## End-to-End Pipeline (API Service + Invariant Gate + SQLite WAL Persistence)

| Batch Size | Total Time (s) | Throughput (calls/s) | Avg (ms) | P50 (ms) | P95 (ms) | P99 (ms) | RSS After (MB) | Linear 24h Projection |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 100 | 1.0949 | 91.33 | 7.5353 | 7.178 | 15.8821 | 19.2371 | 168.68 | 7,891,143 |
| 1000 | 10.901 | 91.73 | 7.5724 | 6.9445 | 16.2868 | 21.7641 | 179.39 | 7,925,868 |
| 5000 | 65.8385 | 75.94 | 8.6651 | 7.963 | 17.6552 | 22.8274 | 220.98 | 6,561,505 |

> **Note:** Linear 24h projections extrapolate single-node synthetic throughput; real-world capacity depends on concurrency, payload length, and database backend (SQLite vs. PostgreSQL).
