# VerifiVoice

**An Intelligent Framework for Continuous Safety Monitoring, Policy Violation Detection, and Invariant Verification of AI Voice Agents**

*Built for Yubi Engineering Campus Challenge — Problem Statement 4: AI Voice Agent Safety & Invariant Verification.*

---

## Key Features

- **Resilient Conversation Ingestion**: Single JSON, batch JSON (sync & background async), and CSV upload with strict ISO-8601 timestamp validation, unique conversation IDs, and SHA-256 content-hash duplicate detection.
- **Data Preprocessing**: Unicode NFKC normalization, control-character sanitization, empty/oversized transcript rejection, speaker-turn segmentation (`Agent`, `Customer`, `System`), and deterministic language classification.
- **Hybrid Safety & Policy Detection Engine**:
  - Covers 6 violation domains across 10 configurable YAML/DB policies: harmful/unsafe content (`HARM_001`, `HARM_002`), privacy/PII leaks & credential solicitation (`PII_001`, `PII_002`), confidential disclosure (`CONF_001`), misleading/contradictory claims (`CLAIM_001`, `CLAIM_002`), coercive/scope policy breaches (`POL_001`, `POL_002`), and procedural verification/disclosure failures (`PROC_001`).
  - Clause-level negation and refusal suppression, Luhn credit-card validation, cross-turn contradiction tracking, and a Platt-calibrated (`CalibratedClassifierCV`) TF-IDF + Logistic Regression fallback classifier.
  - Deterministic rule matches never emit fabricated probability scores (`confidence_score = null`).
- **Independent Invariant Verification Engine**: Enforces 7 non-negotiable pre-commit invariants (`INV-01`–`INV-07`) and 2 post-commit database parity invariants (`INV-POST-01`–`02`), guaranteeing zero double-audits, zero silent drops of critical violations, invalid input isolation (`REJECTED_INVALID`), and recoverable `FAILED` states.
- **Transparent Risk Classification**: Weighted severity scoring (`LOW=10`, `MEDIUM=22`, `HIGH=45`, `CRITICAL=80`, 0.7× repeat decay) with hard safety floors (`CRITICAL >= 85`, `HIGH >= 55`) across 5 tiers (`Safe`, `Low Risk`, `Medium Risk`, `High Risk`, `Critical Risk`).
- **Enterprise Monitoring Dashboard & Reporting**: React + Vite + Recharts UI with KPIs, trend & severity charts, agent performance rankings, multi-dimensional filters, turn-level transcript evidence view, interactive policy toggles, and downloadable CSV audit reports.

---

## Architecture

```text
Conversation Input (REST JSON / Batch / CSV)
  -> Pydantic Validation & Idempotency Gate (INV-02)
  -> Preprocessing (NFKC, Speaker Segmentation, Content Hash)
  -> Safety & Policy Detection (Contextual Rules + Calibrated NLP)
  -> Risk Scoring & Safety Floor Classification
  -> Independent Invariant Verification Gate (INV-01..07)
  -> SQLAlchemy Persistence (SQLite WAL / PostgreSQL-ready)
  -> Post-Commit Parity Check (INV-POST-01..02)
  -> Analytics, CSV Export & React Dashboard
```

See [docs/architecture.md](docs/architecture.md) for the full component diagram and database schema.

---

## Technology Stack

- **Backend**: Python 3.11, FastAPI 0.115.6, Pydantic 2.10.4, SQLAlchemy 2.0.36, Pandas 2.2.3
- **NLP / ML**: Deterministic contextual rules + scikit-learn 1.6.1 (`TfidfVectorizer` + `CalibratedClassifierCV`)
- **Database**: SQLite WAL mode (default reproducible deployment; PostgreSQL-compatible via `DATABASE_URL`)
- **Frontend**: React 18.3, Vite 5.4, Recharts 2.15, Lucide Icons
- **Testing & Ops**: Pytest 8.3, FastAPI TestClient, multi-stage `Dockerfile`, `docker-compose.yml`

---

## Repository Structure

```text
VerifiVoice/
├── README.md
├── SUBMISSION.md
├── Dockerfile
├── docker-compose.yml
├── Makefile
├── pyproject.toml
├── requirements.txt
├── .env.example
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── api/
│   │   ├── core/
│   │   ├── database/
│   │   ├── detection/
│   │   ├── invariants/
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── services/
│   │   └── utils/
│   └── tests/
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   ├── pages/
│   │   └── services/
│   ├── package.json
│   └── package-lock.json
├── data/
│   └── sample_conversations.json
├── benchmarks/
│   ├── benchmark.py
│   └── results/
├── docs/
│   ├── architecture.md
│   ├── testing.md
│   └── ai_assistance_audit.md
└── scripts/
    ├── seed_sample_data.py
    ├── run_eval.ps1
    └── run_eval.sh
```

---

## Quick Start (One-Command Execution)

### Option 1: Docker Compose (Recommended Production Routine)

```bash
docker compose up --build
```

This builds the React frontend, installs pinned Python dependencies, seeds `data/sample_conversations.json`, and serves both API and Dashboard at `http://localhost:8000` (API docs at `http://localhost:8000/docs`).

### Option 2: Local One-Command Evaluation (Python 3.11 + Node 20+)

**Windows (PowerShell):**
```powershell
.\scripts\run_eval.ps1
```

**Linux / macOS:**
```bash
bash scripts/run_eval.sh
```

### Manual Development Setup

1. **Backend**:
   ```bash
   python -m venv .venv
   # Windows: .\.venv\Scripts\activate  |  Linux/macOS: source .venv/bin/activate
   pip install -r requirements.txt
   cp .env.example .env
   PYTHONPATH=backend python scripts/seed_sample_data.py
   PYTHONPATH=backend uvicorn app.main:app --reload --port 8000
   ```
2. **Frontend**:
   ```bash
   cd frontend
   npm ci
   npm run dev
   ```
   Open `http://localhost:5173` (Vite proxies `/api` to `http://127.0.0.1:8000`).

---

## API Overview

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/api/v1/health` | Liveness, DB dialect, and active policy count |
| `POST` | `/api/v1/conversations` | Ingest and audit a single conversation |
| `POST` | `/api/v1/conversations/batch` | Sync or async JSON batch audit |
| `POST` | `/api/v1/conversations/upload-csv` | Upload CSV batch of transcripts |
| `GET` | `/api/v1/batches/{job_id}` | Poll batch job progress |
| `GET` | `/api/v1/conversations` | Paginated, filtered conversation audits |
| `GET` | `/api/v1/conversations/{id}` | Transcript turns, violations, and invariant checks |
| `POST` | `/api/v1/conversations/{id}/retry` | Recover a `FAILED` audit |
| `GET` | `/api/v1/violations` | Paginated violation ledger |
| `GET` | `/api/v1/analytics/summary` | KPIs, trends, distributions, agent compliance |
| `GET` | `/api/v1/reports/audits.csv` | Download filtered CSV audit report |
| `GET` / `PATCH` | `/api/v1/policies` | View or update policy rules |
| `GET` | `/api/v1/settings` | Non-sensitive runtime configuration |

---

## Testing & Benchmarking

Run all 32 unit, integration, edge-case, adversarial, and invariant verification tests:

```bash
pytest
```

Run empirical benchmarks (writes JSON and Markdown reports to `benchmarks/results/`):

```bash
python benchmarks/benchmark.py
```

Latest measured results on Python 3.11.6 (Windows 10, 8 logical CPUs):
- **In-memory pipeline (1,000 calls)**: `169.35 calls/sec`, `avg=5.90 ms`, `P50=5.75 ms`, `P95=14.68 ms`, `P99=17.57 ms`.
- **End-to-end SQLite WAL pipeline (5,000 calls)**: `75.94 calls/sec`, `avg=8.67 ms`, `P50=7.96 ms`, `P95=17.66 ms`, `P99=22.83 ms`, RSS `220.98 MB`.
- **Note**: Projected 24h capacity (`~6.56M calls/day` linear extrapolation from single-node synthetic batch tests) exceeds the `100,000 calls/day` (`1.16 calls/sec` avg) requirement, though real production multi-writer workloads should migrate `DATABASE_URL` to PostgreSQL.

See [docs/testing.md](docs/testing.md) and [docs/ai_assistance_audit.md](docs/ai_assistance_audit.md) for details.
