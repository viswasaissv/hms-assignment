"""Orchestration tests: intent classification, guards, idempotency."""
import uuid

import pytest

from conftest import post_message


@pytest.mark.usefixtures("db_seeded")
@pytest.mark.parametrize("msg_id,text,expected_intent", [
    ("eval_m1", "do you have a room for tomorrow night for 2 people", "booking"),
    ("eval_m3", "please cancel my booking for tonight", "cancellation"),
    ("eval_m4", "what time is checkout?", "faq"),
    ("eval_m6", "please give me a wake up call at 6am", "wakeup"),
    ("eval_m5", "the AC in room 203 is not working at all", "complaint"),
])
def test_intent_classification(client, msg_id, text, expected_intent):
    uid = f"{msg_id}_{uuid.uuid4().hex[:6]}"
    r = post_message(client, uid, "hotel_a", text)
    assert r.status_code == 200
    data = r.json()
    assert data["intent"] == expected_intent
    assert data["confidence"] > 0


@pytest.mark.usefixtures("db_seeded")
def test_ambiguous_cancel_no_auto_cancel(client):
    """m14: ambiguous cancellation must NOT auto-cancel — needs_confirm."""
    uid = f"m14_{uuid.uuid4().hex[:8]}"
    r = post_message(client, uid, "hotel_a", "umm maybe cancel or change, not sure yet")
    assert r.status_code == 200
    data = r.json()
    assert data["intent"] == "cancellation"
    assert data["status"] == "needs_confirm"
    assert "no booking was cancelled" in data.get("note", "").lower()

    # Verify no cancellation side-effect queued
    b = client.get("/bookings?property_id=hotel_a").json()
    confirmed = [x for x in b["items"] if x["status"] == "confirmed"]
    assert len(confirmed) >= 1


@pytest.mark.usefixtures("db_seeded")
def test_low_confidence_handoff(client):
    uid = f"lowconf_{uuid.uuid4().hex[:8]}"
    r = post_message(client, uid, "hotel_a", "hmm idk something vague maybe")
    assert r.status_code == 200
    data = r.json()
    if data["confidence"] < 0.6:
        assert data["status"] == "needs_human"


@pytest.mark.usefixtures("db_seeded")
def test_idempotency_replay(client):
    """Replaying message_id produces exactly one side-effect."""
    uid = f"idem_{uuid.uuid4().hex[:8]}"
    text = "what time is checkout?"

    r1 = post_message(client, uid, "hotel_a", text)
    r2 = post_message(client, uid, "hotel_a", text)

    assert r1.status_code == 200
    assert r2.status_code == 200
    assert r2.json().get("idempotent_replay") is True
    assert r1.json()["intent"] == "faq"


@pytest.mark.usefixtures("db_seeded")
def test_booking_workflow_queues(client):
    uid = f"book_{uuid.uuid4().hex[:8]}"
    r = post_message(client, uid, "hotel_a", "book a room for tomorrow please")
    assert r.status_code == 200
    data = r.json()
    assert data["intent"] == "booking"
    if data["status"] not in ("needs_human", "needs_confirm"):
        assert data.get("workflow", {}).get("status") in ("queued", "processed")
