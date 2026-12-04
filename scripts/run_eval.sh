#!/usr/bin/env bash
set -euo pipefail
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

echo "1/4 Building React dashboard..."
(cd frontend && npm run build)

echo "2/4 Running automated pytest suite..."
PYTHONPATH="$ROOT_DIR/backend" pytest

echo "3/4 Seeding sample evaluation dataset..."
PYTHONPATH="$ROOT_DIR/backend" python scripts/seed_sample_data.py

echo "4/4 Starting VerifiVoice server on http://0.0.0.0:8000 ..."
PYTHONPATH="$ROOT_DIR/backend" uvicorn app.main:app --host 0.0.0.0 --port 8000
