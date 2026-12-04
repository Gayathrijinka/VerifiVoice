$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

Write-Host "1/4 Building React dashboard..."
Set-Location "$Root\frontend"
npm run build

Write-Host "2/4 Running automated pytest suite..."
Set-Location $Root
& "$Root\.venv\Scripts\python.exe" -m pytest

Write-Host "3/4 Seeding sample evaluation dataset..."
& "$Root\.venv\Scripts\python.exe" "$Root\scripts\seed_sample_data.py"

Write-Host "4/4 Starting VerifiVoice server on http://127.0.0.1:8000 ..."
$env:PYTHONPATH = "$Root\backend"
& "$Root\.venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8000
