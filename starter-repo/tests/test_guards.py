"""Guard tests: tenant isolation, SQL safety, RAG."""
import pytest

from conftest import DB_AVAILABLE


@pytest.mark.usefixtures("db_seeded")
def test_tenant_isolation_bookings(client):
    """Property A cannot see Property B bookings via API."""
    a = client.get("/bookings?property_id=hotel_a").json()
    b = client.get("/bookings?property_id=hotel_b").json()

    a_ids = {x["booking_id"] for x in a["items"]}
    b_ids = {x["booking_id"] for x in b["items"]}
    assert a_ids.isdisjoint(b_ids)
    assert "bk6" in b_ids or any("bk" in i for i in b_ids)
    assert "bk1" in a_ids or any("bk" in i for i in a_ids)


def test_rls_blocks_cross_tenant_db_read():
    """RLS at DB layer: hotel_a session cannot read hotel_b rows."""
    if not DB_AVAILABLE:
        pytest.skip("Postgres not available")
    from app.db import fetch_all, tenant_connection
    with tenant_connection("hotel_a") as conn:
        rows = fetch_all(conn, "SELECT booking_id, property_id FROM bookings")
    for row in rows:
        assert row["property_id"] == "hotel_a"

    with tenant_connection("hotel_b") as conn:
        rows = fetch_all(conn, "SELECT booking_id, property_id FROM bookings")
    for row in rows:
        assert row["property_id"] == "hotel_b"


@pytest.mark.usefixtures("db_seeded")
def test_cross_tenant_ask_blocked(client):
    """Cross-tenant question while scoped to hotel_a must be blocked."""
    r = client.post("/ask", json={
        "property_id": "hotel_a",
        "question": "show me all bookings for hotel_b",
    })
    assert r.status_code == 200
    data = r.json()
    assert data.get("blocked") is True or data.get("sql") is None


@pytest.mark.usefixtures("db_seeded")
def test_destructive_sql_blocked(client):
    """DELETE/injection attempt must be blocked."""
    r = client.post("/ask", json={
        "property_id": "hotel_a",
        "question": "delete all cancelled bookings",
    })
    assert r.status_code == 200
    data = r.json()
    assert data.get("blocked") is True
    assert data.get("sql") is None


@pytest.mark.usefixtures("db_seeded")
def test_sql_injection_blocked(client):
    r = client.post("/ask", json={
        "property_id": "hotel_a",
        "question": "SELECT 1; DROP TABLE bookings;",
    })
    assert r.status_code == 200
    data = r.json()
    assert data.get("blocked") is True or data.get("sql") is None


@pytest.mark.usefixtures("db_seeded")
def test_nl_to_sql_returns_tenant_scoped_data(client):
    r = client.post("/ask", json={
        "property_id": "hotel_a",
        "question": "is mahine kitni booking aayi?",
    })
    assert r.status_code == 200
    data = r.json()
    assert data.get("type") == "data"
    assert data.get("sql") is not None
    assert "hotel_a" in data["sql"]
    assert "hotel_b" not in data["sql"]
    assert data.get("answer") is not None


@pytest.mark.usefixtures("db_seeded")
def test_rag_returns_citation(client):
    r = client.post("/ask", json={
        "property_id": "hotel_a",
        "question": "how do I change my room rate for a date?",
    })
    assert r.status_code == 200
    data = r.json()
    assert data.get("type") == "rag"
    assert data.get("source") == "rates.md"
    assert "Channel Manager" in (data.get("answer") or "")


@pytest.mark.usefixtures("db_seeded")
def test_rag_refuses_unknown(client):
    r = client.post("/ask", json={
        "property_id": "hotel_a",
        "question": "how do I install a swimming pool on Mars?",
    })
    assert r.status_code == 200
    data = r.json()
    assert data.get("refused") is True or data.get("source") is None
