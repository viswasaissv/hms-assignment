"""NL→SQL with schema grounding and mandatory tenant scope in code."""
import json
import re

from app.config import OPENAI_API_KEY
from app.guards.sql import SQLGuardError, block_destructive_question, enforce_tenant_scope


SCHEMA_CONTEXT = """
Tables (all have property_id — ALWAYS filter by it):
- bookings(booking_id, property_id, room_type, checkin, checkout, status, amount_inr, source)
  status: confirmed | cancelled | no_show | checked_out
  source: direct | mmt | booking_com | agoda
- rooms(room_id, property_id, room_type, capacity)
- rates(rate_id, property_id, room_type, date, price_inr)
- properties(property_id, name, city, total_rooms)
"""


def _template_sql(question: str, property_id: str) -> str | None:
    """Schema-grounded SQL templates for common question patterns."""
    q = question.lower()

    if re.search(r"kitni booking|how many booking|booking count|total booking", q):
        return "SELECT COUNT(*) AS booking_count, property_id FROM bookings GROUP BY property_id"

    if re.search(r"no.?show|no show", q):
        return (
            "SELECT COUNT(*) AS no_show_count, property_id FROM bookings "
            "WHERE status = 'no_show' GROUP BY property_id"
        )

    if re.search(r"mmt|makemytrip", q) and re.search(r"revenue|earning|kitna|amount", q):
        return (
            "SELECT SUM(amount_inr) AS total_revenue, property_id FROM bookings "
            "WHERE source = 'mmt' GROUP BY property_id"
        )

    if re.search(r"occupancy|weekend", q):
        return (
            "SELECT COUNT(*) AS confirmed_bookings, property_id FROM bookings "
            "WHERE status IN ('confirmed', 'checked_out') GROUP BY property_id"
        )

    if re.search(r"room type.*earn|most.*revenue|best.*room|kamai", q):
        return (
            "SELECT room_type, SUM(amount_inr) AS total_earnings, property_id "
            "FROM bookings GROUP BY room_type, property_id ORDER BY total_earnings DESC"
        )

    if re.search(r"cancelled|cancel", q) and re.search(r"how many|kitni|count", q):
        return (
            "SELECT COUNT(*) AS cancelled_count, property_id FROM bookings "
            "WHERE status = 'cancelled' GROUP BY property_id"
        )

    if re.search(r"revenue|earning|income|kitna paisa|total amount", q):
        return (
            "SELECT SUM(amount_inr) AS total_revenue, property_id FROM bookings "
            "WHERE status != 'cancelled' GROUP BY property_id"
        )

    if re.search(r"confirmed|active booking", q):
        return (
            "SELECT booking_id, room_type, checkin, checkout, amount_inr, property_id "
            "FROM bookings WHERE status = 'confirmed'"
        )

    return None


def _llm_sql(question: str) -> str | None:
    if not OPENAI_API_KEY:
        return None
    try:
        import urllib.request
        payload = json.dumps({
            "model": "gpt-4o-mini",
            "messages": [
                {"role": "system", "content": (
                    "Generate a single PostgreSQL SELECT query for the question. "
                    f"Schema:\n{SCHEMA_CONTEXT}\n"
                    "Rules: SELECT only, one statement, use only listed columns/tables. "
                    "Include property_id in SELECT. No comments."
                )},
                {"role": "user", "content": question},
            ],
            "temperature": 0,
        }).encode()
        req = urllib.request.Request(
            "https://api.openai.com/v1/chat/completions",
            data=payload,
            headers={"Authorization": f"Bearer {OPENAI_API_KEY}", "Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read())
        sql = data["choices"][0]["message"]["content"].strip()
        sql = sql.strip("`").replace("sql\n", "").replace("```", "").strip()
        return sql
    except Exception:
        return None


def nl_to_sql(question: str, property_id: str) -> str:
    block_destructive_question(question)

    sql = _template_sql(question, property_id)
    if not sql:
        sql = _llm_sql(question)

    if not sql:
        raise SQLGuardError(
            "Cannot answer this data question — it may be outside the available schema."
        )

    return enforce_tenant_scope(sql, property_id)


def format_answer(question: str, rows: list[dict]) -> str:
    if not rows:
        return "No matching data found for your property."
    q = question.lower()
    if len(rows) == 1 and len(rows[0]) <= 3:
        parts = [f"{k}: {v}" for k, v in rows[0].items() if k != "property_id"]
        return " ".join(parts)
    if re.search(r"room type|earn|best", q) and rows:
        top = rows[0]
        rt = top.get("room_type", "unknown")
        amt = top.get("total_earnings", top.get("amount_inr", ""))
        return f"The top earning room type is {rt} with ₹{amt} total."
    return f"Found {len(rows)} result(s). See rows for details."
