"""Pytest configuration and shared fixtures."""
import json
import os
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

os.environ.setdefault("DATABASE_URL", "postgresql://hms:hms@localhost:5432/hms")
os.environ.setdefault("OTA_BASE_URL", "http://localhost:9000")


def _db_available() -> bool:
    try:
        import psycopg2
        conn = psycopg2.connect(os.environ["DATABASE_URL"])
        conn.close()
        return True
    except Exception:
        return False


DB_AVAILABLE = _db_available()


@pytest.fixture(scope="session")
def client():
    if not DB_AVAILABLE:
        pytest.skip("Postgres not available — start with: docker compose up -d db")
    from fastapi.testclient import TestClient
    from app.main import app  # noqa: E402
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session")
def db_seeded():
    if not DB_AVAILABLE:
        pytest.skip("Postgres not available")
    from app.db import admin_connection, execute, fetch_one  # noqa: E402
    props_path = ROOT / "seed" / "properties.json"
    configs = json.loads(props_path.read_text(encoding="utf-8"))
    with admin_connection() as conn:
        for cfg in configs:
            pid = cfg["property_id"]
            execute(
                conn,
                """INSERT INTO property_config (property_id, name, language, config)
                   VALUES (%s, %s, %s, %s)
                   ON CONFLICT (property_id) DO UPDATE SET config = EXCLUDED.config""",
                (pid, cfg.get("name"), cfg.get("language", "en"), json.dumps(cfg)),
            )
    return True


def post_message(client, message_id, property_id, text, guest_id="guest_test"):
    return client.post("/message", json={
        "property_id": property_id,
        "guest_id": guest_id,
        "message_id": message_id,
        "text": text,
    })


def wait_for_queue(timeout=5):
    time.sleep(timeout)
