"""Database connection with RLS tenant session management."""
import contextlib
import uuid
from typing import Any, Generator

import psycopg2
import psycopg2.extras
from psycopg2.extensions import connection as PgConnection

from app.config import DATABASE_URL


def get_connection() -> PgConnection:
    conn = psycopg2.connect(DATABASE_URL)
    conn.autocommit = False
    return conn


@contextlib.contextmanager
def tenant_connection(property_id: str) -> Generator[PgConnection, None, None]:
    """Open a connection with RLS session variable set for the tenant."""
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT set_config('app.current_property_id', %s, true)", (property_id,))
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


@contextlib.contextmanager
def admin_connection() -> Generator[PgConnection, None, None]:
    """Connection for bootstrap/queue ops — sets admin flag, NOT for tenant API reads."""
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT set_config('app.is_admin', 'true', true)")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def fetch_all(conn: PgConnection, sql: str, params: tuple = ()) -> list[dict[str, Any]]:
    with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
        cur.execute(sql, params)
        rows = cur.fetchall()
        return [dict(r) for r in rows]


def fetch_one(conn: PgConnection, sql: str, params: tuple = ()) -> dict[str, Any] | None:
    rows = fetch_all(conn, sql, params)
    return rows[0] if rows else None


def execute(conn: PgConnection, sql: str, params: tuple = ()) -> None:
    with conn.cursor() as cur:
        cur.execute(sql, params)


def new_id(prefix: str = "") -> str:
    return f"{prefix}{uuid.uuid4().hex[:12]}"
