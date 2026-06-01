#!/usr/bin/env bash
# One-command test runner: starts DB if needed, runs pytest
set -e
cd "$(dirname "$0")"

if ! docker compose ps db 2>/dev/null | grep -q "running"; then
  echo "Starting database..."
  docker compose up -d db
  echo "Waiting for Postgres..."
  sleep 5
fi

export DATABASE_URL="${DATABASE_URL:-postgresql://hms:hms@localhost:5432/hms}"
export PYTHONPATH="${PYTHONPATH:-backend}"

pip install -q -r backend/requirements.txt
pytest -q "$@"
