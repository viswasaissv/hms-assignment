"""WorkflowRegistry — one workflow per intent; side-effects via queue only."""
import json
from typing import Any, Callable

from app.db import execute, fetch_one, new_id, tenant_connection


WorkflowFn = Callable[[str, str, str, dict], dict]


def _enqueue(conn, property_id: str, job_type: str, payload: dict) -> str:
    job_id = new_id("job_")
    execute(
        conn,
        """INSERT INTO queue_jobs (job_id, property_id, job_type, payload, status)
           VALUES (%s, %s, %s, %s, 'pending')""",
        (job_id, property_id, job_type, json.dumps(payload)),
    )
    return job_id


def _emit_event(conn, property_id: str, event_type: str, payload: dict) -> str:
    event_id = new_id("evt_")
    execute(
        conn,
        """INSERT INTO events (event_id, property_id, event_type, payload)
           VALUES (%s, %s, %s, %s)""",
        (event_id, property_id, event_type, json.dumps(payload)),
    )
    return event_id


def workflow_booking(conn, property_id: str, guest_id: str, message_id: str, text: str) -> dict:
    booking_id = new_id("bk_")
    execute(
        conn,
        """INSERT INTO bookings (booking_id, property_id, room_type, checkin, checkout, status, amount_inr, source)
           VALUES (%s, %s, 'standard', CURRENT_DATE + 1, CURRENT_DATE + 2, 'confirmed', 1800, 'direct')""",
        (booking_id, property_id),
    )
    push_id = f"push_{message_id}"
    job_id = _enqueue(conn, property_id, "ota_availability_push", {
        "push_id": push_id,
        "booking_id": booking_id,
        "message_id": message_id,
    })
    event_id = _emit_event(conn, property_id, "booking_created", {
        "booking_id": booking_id,
        "guest_id": guest_id,
        "message_id": message_id,
        "job_id": job_id,
    })
    return {
        "action": "booking_created",
        "booking_id": booking_id,
        "event_id": event_id,
        "job_id": job_id,
        "status": "queued",
    }


def workflow_cancellation(conn, property_id: str, guest_id: str, message_id: str, text: str) -> dict:
    booking = fetch_one(
        conn,
        """SELECT booking_id FROM bookings
           WHERE property_id = %s AND status = 'confirmed'
           ORDER BY checkin DESC LIMIT 1""",
        (property_id,),
    )
    if not booking:
        event_id = _emit_event(conn, property_id, "cancellation_no_booking", {
            "guest_id": guest_id, "message_id": message_id,
        })
        return {"action": "no_booking_found", "event_id": event_id, "status": "completed"}

    booking_id = booking["booking_id"]
    job_id = _enqueue(conn, property_id, "cancel_booking", {
        "booking_id": booking_id,
        "message_id": message_id,
        "guest_id": guest_id,
    })
    event_id = _emit_event(conn, property_id, "cancellation_requested", {
        "booking_id": booking_id,
        "guest_id": guest_id,
        "message_id": message_id,
        "job_id": job_id,
    })
    return {
        "action": "cancellation_queued",
        "booking_id": booking_id,
        "event_id": event_id,
        "job_id": job_id,
        "status": "queued",
    }


def workflow_faq(conn, property_id: str, guest_id: str, message_id: str, text: str, cfg: dict) -> dict:
    answer = _match_faq(text, cfg)
    event_id = _emit_event(conn, property_id, "faq_answered", {
        "guest_id": guest_id,
        "message_id": message_id,
        "question": text,
        "answer": answer,
    })
    return {"action": "faq_answered", "answer": answer, "event_id": event_id, "status": "completed"}


def _match_faq(text: str, cfg: dict) -> str:
    lower = text.lower()
    for faq in cfg.get("custom_faqs", []):
        q = faq.get("q", "").lower()
        if q in lower or any(w in lower for w in q.split() if len(w) > 3):
            return faq.get("a", "Please contact reception.")
    defaults = {
        "checkout": "Standard checkout is 11 AM.",
        "wifi": "Free WiFi is available — ask reception for the password.",
        "parking": "Parking is available on-site.",
    }
    for key, ans in defaults.items():
        if key in lower:
            return ans
    if lower.strip() in ("hi", "hello", "namaste", "hey"):
        return f"Hello! Welcome to {cfg.get('name', 'our property')}. How can we help?"
    return "Thank you for your message. Our team will respond shortly."


def workflow_complaint(conn, property_id: str, guest_id: str, message_id: str, text: str) -> dict:
    job_id = _enqueue(conn, property_id, "escalate_complaint", {
        "guest_id": guest_id,
        "message_id": message_id,
        "text": text,
    })
    event_id = _emit_event(conn, property_id, "complaint_logged", {
        "guest_id": guest_id,
        "message_id": message_id,
        "text": text,
        "job_id": job_id,
    })
    return {"action": "complaint_escalated", "event_id": event_id, "job_id": job_id, "status": "queued"}


def workflow_wakeup(conn, property_id: str, guest_id: str, message_id: str, text: str) -> dict:
    import re
    time_match = re.search(r"(\d{1,2})[:.]?(\d{2})?\s*(am|pm)?", text, re.I)
    wake_time = "06:00"
    if time_match:
        h = int(time_match.group(1))
        m = time_match.group(2) or "00"
        wake_time = f"{h:02d}:{m}"
    job_id = _enqueue(conn, property_id, "schedule_wakeup", {
        "guest_id": guest_id,
        "message_id": message_id,
        "wake_time": wake_time,
    })
    event_id = _emit_event(conn, property_id, "wakeup_scheduled", {
        "guest_id": guest_id,
        "message_id": message_id,
        "wake_time": wake_time,
        "job_id": job_id,
    })
    return {
        "action": "wakeup_scheduled",
        "wake_time": wake_time,
        "event_id": event_id,
        "job_id": job_id,
        "status": "queued",
    }


WORKFLOWS: dict[str, WorkflowFn] = {
    "booking": workflow_booking,
    "cancellation": workflow_cancellation,
    "complaint": workflow_complaint,
    "wakeup": workflow_wakeup,
}


def run_workflow(
    intent: str,
    property_id: str,
    guest_id: str,
    message_id: str,
    text: str,
    cfg: dict,
) -> dict[str, Any]:
    with tenant_connection(property_id) as conn:
        if intent == "faq":
            return workflow_faq(conn, property_id, guest_id, message_id, text, cfg)
        fn = WORKFLOWS.get(intent)
        if not fn:
            return workflow_faq(conn, property_id, guest_id, message_id, text, cfg)
        return fn(conn, property_id, guest_id, message_id, text)
