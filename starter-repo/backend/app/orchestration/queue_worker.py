"""Background queue worker — processes side-effects asynchronously (not inline)."""
import json
import logging
import threading
import time

from app.db import admin_connection, execute, fetch_all, tenant_connection
from app.ota.client import push_availability_with_retry

logger = logging.getLogger(__name__)

_worker_started = False
_lock = threading.Lock()


def _process_cancel(conn, property_id: str, payload: dict) -> None:
    booking_id = payload["booking_id"]
    execute(
        conn,
        "UPDATE bookings SET status = 'cancelled' WHERE booking_id = %s AND property_id = %s",
        (booking_id, property_id),
    )


def _process_ota_push(property_id: str, payload: dict) -> None:
    push_id = payload["push_id"]
    result = push_availability_with_retry(property_id, push_id, payload)
    with tenant_connection(property_id) as conn:
        execute(
            conn,
            """INSERT INTO events (event_id, property_id, event_type, payload)
               VALUES (%s, %s, 'ota_push_result', %s)
               ON CONFLICT DO NOTHING""",
            (f"evt_ota_{push_id}", property_id, json.dumps(result)),
        )


def _process_job(job: dict) -> None:
    job_id = job["job_id"]
    property_id = job["property_id"]
    job_type = job["job_type"]
    payload = job["payload"] if isinstance(job["payload"], dict) else json.loads(job["payload"])

    try:
        if job_type == "cancel_booking":
            with tenant_connection(property_id) as conn:
                _process_cancel(conn, property_id, payload)
        elif job_type == "ota_availability_push":
            _process_ota_push(property_id, payload)
        elif job_type in ("escalate_complaint", "schedule_wakeup"):
            with tenant_connection(property_id) as conn:
                execute(
                    conn,
                    """INSERT INTO events (event_id, property_id, event_type, payload)
                       VALUES (%s, %s, %s, %s)""",
                    (f"evt_{job_id}", property_id, f"{job_type}_done", json.dumps(payload)),
                )

        with admin_connection() as conn:
            execute(
                conn,
                "UPDATE queue_jobs SET status = 'done', processed_at = NOW() WHERE job_id = %s",
                (job_id,),
            )
    except Exception as e:
        logger.exception("Job %s failed: %s", job_id, e)
        with admin_connection() as conn:
            execute(
                conn,
                """UPDATE queue_jobs SET status = 'failed', attempts = attempts + 1,
                   last_error = %s WHERE job_id = %s""",
                (str(e)[:500], job_id),
            )


def _worker_loop() -> None:
    while True:
        try:
            with admin_connection() as conn:
                jobs = fetch_all(
                    conn,
                    """SELECT job_id, property_id, job_type, payload
                       FROM queue_jobs WHERE status = 'pending'
                       ORDER BY created_at LIMIT 5""",
                )
            for job in jobs:
                _process_job(job)
        except Exception:
            logger.exception("Queue worker error")
        time.sleep(1)


def start_queue_worker() -> None:
    global _worker_started
    with _lock:
        if _worker_started:
            return
        _worker_started = True
        t = threading.Thread(target=_worker_loop, daemon=True, name="queue-worker")
        t.start()
        logger.info("Queue worker started")
