# One-command test runner (Windows)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$dbRunning = docker compose ps db 2>$null | Select-String "running"
if (-not $dbRunning) {
    Write-Host "Starting database..."
    docker compose up -d db
    Start-Sleep -Seconds 8
}

$env:DATABASE_URL = if ($env:DATABASE_URL) { $env:DATABASE_URL } else { "postgresql://hms:hms@localhost:5432/hms" }
$env:PYTHONPATH = "backend"

pip install -q -r backend/requirements.txt
pytest -q @args
