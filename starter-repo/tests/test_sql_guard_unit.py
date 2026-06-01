"""Unit tests for SQL guard module."""
import pytest

from app.guards.sql import SQLGuardError, enforce_tenant_scope, validate_readonly


def test_blocks_delete():
    with pytest.raises(SQLGuardError, match="SELECT"):
        validate_readonly("DELETE FROM bookings")


def test_blocks_multi_statement():
    with pytest.raises(SQLGuardError, match="single"):
        validate_readonly("SELECT 1; SELECT 2")


def test_blocks_unknown_table():
    with pytest.raises(SQLGuardError, match="Unknown table"):
        enforce_tenant_scope("SELECT * FROM users", "hotel_a")


def test_enforces_tenant_filter():
    sql = enforce_tenant_scope(
        "SELECT COUNT(*) AS c, property_id FROM bookings GROUP BY property_id",
        "hotel_a",
    )
    assert "hotel_a" in sql
    assert "property_id" in sql


def test_blocks_cross_tenant_literal():
    with pytest.raises(SQLGuardError, match="Cross-tenant"):
        enforce_tenant_scope(
            "SELECT * FROM bookings WHERE property_id = 'hotel_b'",
            "hotel_a",
        )
