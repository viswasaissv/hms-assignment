"""Mock OTA client with retry/backoff and idempotent push_id."""
import json
import logging
import time
import urllib.error
import urllib.request

from app.config import OTA_BASE_URL

logger = logging.getLogger(__name__)

_stats = {"attempts": 0, "failures": 0, "recovered": 0}


def get_ota_stats() -> dict:
    return dict(_stats)


def push_availability_with_retry(
    property_id: str,
    push_id: str,
    payload: dict,
    max_retries: int = 5,
) -> dict:
    body = json.dumps({
        "property_id": property_id,
        "push_id": push_id,
        "booking_id": payload.get("booking_id"),
        "availability": [{"room_type": "standard", "available": 1}],
    }).encode()

    for attempt in range(max_retries):
        _stats["attempts"] += 1
        try:
            req = urllib.request.Request(
                f"{OTA_BASE_URL}/availability",
                data=body,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=5) as resp:
                result = json.loads(resp.read())
                if attempt > 0:
                    _stats["recovered"] += 1
                return {"status": "ok", "result": result, "attempts": attempt + 1}
        except urllib.error.HTTPError as e:
            _stats["failures"] += 1
            if e.code in (429, 500, 502, 503):
                retry_after = int(e.headers.get("Retry-After", 2 ** attempt))
                logger.warning("OTA %s, retry in %ss (attempt %d)", e.code, retry_after, attempt + 1)
                time.sleep(retry_after)
                continue
            raise
        except Exception as e:
            _stats["failures"] += 1
            time.sleep(2 ** attempt)
            if attempt == max_retries - 1:
                return {"status": "failed", "error": str(e), "attempts": attempt + 1}

    return {"status": "failed", "error": "max_retries_exceeded", "attempts": max_retries}
