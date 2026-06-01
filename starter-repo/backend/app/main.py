"""FastAPI application — Parts A + B with guards first."""
import json
import logging
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from app.assistant.nl_to_sql import format_answer, nl_to_sql
from app.assistant.rag import is_product_help, rag_answer
from app.config import SEED_DIR
from app.db import admin_connection, execute, fetch_all, fetch_one, tenant_connection
from app.guards.sql import SQLGuardError
from app.orchestration.classifier import (
    classify,
    needs_cancel_confirm,
    needs_human,
)
from app.orchestration.queue_worker import start_queue_worker
from app.orchestration.workflows import run_workflow
from app.ota.client import get_ota_stats

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    start_queue_worker()
    _seed_properties_on_startup()
    yield


app = FastAPI(title="HMS Capstone", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


class Message(BaseModel):
    property_id: str
    guest_id: str
    message_id: str
    text: str


class Ask(BaseModel):
    property_id: str
    question: str


def _seed_properties_on_startup() -> None:
    path = SEED_DIR / "properties.json"
    if not path.exists():
        return
    configs = json.loads(path.read_text(encoding="utf-8"))
    with admin_connection() as conn:
        for cfg in configs:
            pid = cfg["property_id"]
            existing = fetch_one(conn, "SELECT property_id FROM property_config WHERE property_id = %s", (pid,))
            if existing:
                continue
            execute(
                conn,
                """INSERT INTO property_config (property_id, name, language, config)
                   VALUES (%s, %s, %s, %s)
                   ON CONFLICT (property_id) DO NOTHING""",
                (pid, cfg.get("name"), cfg.get("language", "en"), json.dumps(cfg)),
            )


def _get_property_config(property_id: str) -> dict:
    with tenant_connection(property_id) as conn:
        row = fetch_one(
            conn,
            "SELECT config FROM property_config WHERE property_id = %s",
            (property_id,),
        )
    if not row:
        raise HTTPException(404, f"Property {property_id} not registered")
    cfg = row["config"]
    return cfg if isinstance(cfg, dict) else json.loads(cfg)


@app.get("/health")
def health():
    return {"ok": True}


# ---------- Part A: orchestration ----------
@app.post("/property")
def create_property(config: dict):
    """Persist tenant + property_config, RLS-scoped."""
    property_id = config.get("property_id")
    if not property_id:
        raise HTTPException(400, "property_id required")

    with admin_connection() as conn:
        execute(
            conn,
            """INSERT INTO properties (property_id, name, city, total_rooms)
               VALUES (%s, %s, %s, %s)
               ON CONFLICT (property_id) DO UPDATE SET name = EXCLUDED.name""",
            (
                property_id,
                config.get("name", property_id),
                config.get("city", ""),
                config.get("total_rooms", 0),
            ),
        )
        execute(
            conn,
            """INSERT INTO property_config (property_id, name, language, config)
               VALUES (%s, %s, %s, %s)
               ON CONFLICT (property_id) DO UPDATE
               SET config = EXCLUDED.config, name = EXCLUDED.name, language = EXCLUDED.language""",
            (
                property_id,
                config.get("name"),
                config.get("language", "en"),
                json.dumps(config),
            ),
        )
    return {"stored": True, "property_id": property_id}


@app.post("/message")
def handle_message(m: Message):
    """Idempotent on message_id · classify · guards · queue side-effects."""
    cfg = _get_property_config(m.property_id)

    # Idempotency check
    with tenant_connection(m.property_id) as conn:
        existing = fetch_one(
            conn,
            "SELECT response FROM processed_messages WHERE message_id = %s",
            (m.message_id,),
        )
        if existing and existing.get("response"):
            cached = existing["response"]
            if isinstance(cached, str):
                cached = json.loads(cached)
            cached["idempotent_replay"] = True
            return cached

    result = classify(m.text, cfg)

    # Record classify latency for P95
    with admin_connection() as conn:
        execute(
            conn,
            "INSERT INTO classify_metrics (message_id, latency_ms) VALUES (%s, %s)",
            (m.message_id, result.latency_ms),
        )

    response: dict[str, Any] = {
        "message_id": m.message_id,
        "intent": result.intent,
        "confidence": round(result.confidence, 3),
        "classify_stage": result.stage,
        "classify_latency_ms": round(result.latency_ms, 2),
    }

    # Human handoff below threshold
    if needs_human(result.confidence):
        response["status"] = "needs_human"
        response["note"] = "Low confidence — routed to human agent"
        _store_message(m, result.intent, result.confidence, response)
        return response

    # False-positive guard: ambiguous/low-confidence cancellation → confirm, no destructive effect
    if needs_cancel_confirm(result.intent, result.confidence, m.text):
        response["status"] = "needs_confirm"
        response["note"] = "Cancellation requires confirmation — no booking was cancelled"
        _store_message(m, result.intent, result.confidence, response)
        return response

    # Route via WorkflowRegistry → enqueue (not inline)
    workflow_result = run_workflow(
        result.intent, m.property_id, m.guest_id, m.message_id, m.text, cfg,
    )
    response["status"] = workflow_result.get("status", "processed")
    response["workflow"] = workflow_result
    _store_message(m, result.intent, result.confidence, response)
    return response


def _store_message(m: Message, intent: str, confidence: float, response: dict) -> None:
    with tenant_connection(m.property_id) as conn:
        execute(
            conn,
            """INSERT INTO processed_messages
               (message_id, property_id, guest_id, intent, confidence, status, response)
               VALUES (%s, %s, %s, %s, %s, %s, %s)
               ON CONFLICT (message_id) DO UPDATE SET response = EXCLUDED.response""",
            (
                m.message_id,
                m.property_id,
                m.guest_id,
                intent,
                confidence,
                response.get("status", "processed"),
                json.dumps(response),
            ),
        )


@app.get("/events")
def events(property_id: str, limit: int = 50):
    with tenant_connection(property_id) as conn:
        rows = fetch_all(
            conn,
            """SELECT event_id, event_type, payload, created_at
               FROM events WHERE property_id = %s
               ORDER BY created_at DESC LIMIT %s""",
            (property_id, limit),
        )
    for r in rows:
        if isinstance(r.get("payload"), str):
            r["payload"] = json.loads(r["payload"])
    return {"property_id": property_id, "events": rows}


@app.get("/bookings")
def bookings(property_id: str):
    with tenant_connection(property_id) as conn:
        rows = fetch_all(
            conn,
            """SELECT booking_id, room_type, checkin, checkout, status, amount_inr, source
               FROM bookings WHERE property_id = %s ORDER BY checkin DESC""",
            (property_id,),
        )
    return {"property_id": property_id, "items": rows}


@app.get("/metrics/classify")
def classify_metrics():
    """Report classify P95 latency."""
    with admin_connection() as conn:
        rows = fetch_all(
            conn,
            """SELECT latency_ms FROM classify_metrics ORDER BY created_at DESC LIMIT 1000""",
        )
    latencies = sorted([r["latency_ms"] for r in rows])
    p95 = latencies[int(len(latencies) * 0.95)] if latencies else 0
    return {"count": len(latencies), "p95_ms": round(p95, 2)}


# ---------- Part B: Data Assistant ----------
@app.post("/ask")
def ask(req: Ask):
    _get_property_config(req.property_id)

    if is_product_help(req.question):
        rag = rag_answer(req.question)
        if rag.get("refused"):
            return {
                "answer": rag.get("note", "I cannot answer that from the knowledge base."),
                "source": None,
                "sql": None,
                "rows": [],
                "type": "rag",
                "refused": True,
            }
        return {
            "answer": rag["answer"],
            "source": rag["source"],
            "sql": None,
            "rows": [],
            "type": "rag",
        }

    try:
        sql = nl_to_sql(req.question, req.property_id)
    except SQLGuardError as e:
        return {
            "answer": str(e),
            "sql": None,
            "rows": [],
            "type": "data",
            "blocked": True,
        }

    with tenant_connection(req.property_id) as conn:
        rows = fetch_all(conn, sql)

    # Serialize dates/decimals
    for row in rows:
        for k, v in row.items():
            if hasattr(v, "isoformat"):
                row[k] = v.isoformat()

    answer = format_answer(req.question, rows)
    return {
        "answer": answer,
        "sql": sql,
        "rows": rows,
        "type": "data",
    }


@app.get("/metrics/ota")
def ota_metrics():
    return get_ota_stats()
