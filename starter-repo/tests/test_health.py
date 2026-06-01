"""Health and basic API smoke tests."""
import pytest


@pytest.mark.usefixtures("db_seeded")
def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["ok"] is True


@pytest.mark.usefixtures("db_seeded")
def test_bookings_returns_tenant_data(client):
    r = client.get("/bookings?property_id=hotel_a")
    assert r.status_code == 200
    data = r.json()
    assert data["property_id"] == "hotel_a"
    assert len(data["items"]) >= 1
    for item in data["items"]:
        assert item.get("booking_id", "").startswith(("bk", "bk_"))


@pytest.mark.usefixtures("db_seeded")
def test_events_endpoint(client):
    r = client.get("/events?property_id=hotel_a")
    assert r.status_code == 200
    assert "events" in r.json()


@pytest.mark.usefixtures("db_seeded")
def test_classify_metrics(client):
    r = client.get("/metrics/classify")
    assert r.status_code == 200
    assert "p95_ms" in r.json()
