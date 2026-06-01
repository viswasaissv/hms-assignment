"""SQL safety guards — never trust LLM output."""
import re
from dataclasses import dataclass

import sqlparse
from sqlparse.sql import Identifier, IdentifierList, Parenthesis, Token
from sqlparse.tokens import Keyword, DML

from app.config import ALLOWED_COLUMNS, ALLOWED_TABLES


class SQLGuardError(Exception):
    pass


@dataclass
class ValidatedQuery:
    sql: str
    tables: set[str]


FORBIDDEN_KEYWORDS = {
    "INSERT", "UPDATE", "DELETE", "DROP", "TRUNCATE", "ALTER", "CREATE",
    "GRANT", "REVOKE", "EXEC", "EXECUTE", "COPY", "MERGE", "CALL",
}


def _extract_tables(parsed) -> set[str]:
    tables: set[str] = set()
    from_seen = False
    for token in parsed.tokens:
        if token.ttype is Keyword and token.value.upper() == "FROM":
            from_seen = True
            continue
        if from_seen:
            if isinstance(token, IdentifierList):
                for ident in token.get_identifiers():
                    tables.add(ident.get_real_name().lower())
            elif isinstance(token, Identifier):
                tables.add(token.get_real_name().lower())
            elif isinstance(token, Parenthesis):
                continue
            elif token.ttype is Keyword:
                break
    return tables


def _extract_columns(parsed) -> set[str]:
    cols: set[str] = set()
    for token in parsed.tokens:
        if token.ttype is DML and token.value.upper() == "SELECT":
            continue
        if token.ttype is Keyword and token.value.upper() == "FROM":
            break
        if isinstance(token, IdentifierList):
            for ident in token.get_identifiers():
                name = ident.get_real_name()
                if name and name != "*":
                    cols.add(name.lower())
        elif isinstance(token, Identifier):
            name = token.get_real_name()
            if name and name != "*":
                cols.add(name.lower())
    return cols


def validate_readonly(sql: str) -> None:
    """Block non-SELECT, multi-statement, and forbidden keywords."""
    stripped = sql.strip().rstrip(";")
    if not stripped:
        raise SQLGuardError("Empty query")

    statements = sqlparse.parse(stripped)
    if len(statements) != 1:
        raise SQLGuardError("Only single-statement SELECT queries are allowed")

    parsed = statements[0]
    first = parsed.token_first(skip_cm=True)
    if not first or first.value.upper() != "SELECT":
        raise SQLGuardError("Only SELECT queries are allowed")

    upper = stripped.upper()
    for kw in FORBIDDEN_KEYWORDS:
        if re.search(rf"\b{kw}\b", upper):
            raise SQLGuardError(f"Forbidden keyword: {kw}")

    body = stripped[:-1] if stripped.endswith(";") else stripped
    if ";" in body:
        raise SQLGuardError("Multi-statement queries are blocked")


def validate_schema(sql: str) -> ValidatedQuery:
    """Ensure only known tables/columns are referenced."""
    validate_readonly(sql)
    parsed = sqlparse.parse(sql.strip().rstrip(";"))[0]
    tables = _extract_tables(parsed)

    if not tables:
        raise SQLGuardError("Could not determine table — query may be invalid")

    unknown = tables - ALLOWED_TABLES
    if unknown:
        raise SQLGuardError(f"Unknown table(s): {', '.join(sorted(unknown))}")

    cols = _extract_columns(parsed)
    for col in cols:
        if col == "*":
            continue
        found = any(col in ALLOWED_COLUMNS.get(t, set()) for t in tables)
        if not found and col not in {"count", "sum", "avg", "min", "max"}:
            # Allow aggregate aliases handled separately
            if not re.match(r"^(count|sum|avg|min|max|total|revenue|occupancy)", col):
                raise SQLGuardError(f"Unknown or hallucinated column: {col}")

    return ValidatedQuery(sql=sql.strip().rstrip(";"), tables=tables)


def enforce_tenant_scope(sql: str, property_id: str) -> str:
    """
    Force property_id filter in code — never trust LLM to add it.
    Injects mandatory tenant predicate into the query.
    """
    validated = validate_schema(sql)
    inner = validated.sql

    other_tenant_pattern = re.compile(r"hotel_[a-z0-9]+", re.I)
    for match in other_tenant_pattern.findall(inner):
        if match.lower() != property_id.lower():
            raise SQLGuardError(
                f"Cross-tenant reference blocked: {match} (scoped to {property_id})"
            )

    if re.search(r"\bWHERE\b", inner, re.I):
        scoped = f"{inner} AND property_id = '{property_id}'"
    else:
        scoped = f"{inner} WHERE property_id = '{property_id}'"

    validate_readonly(scoped)
    return scoped


def block_destructive_question(question: str) -> None:
    """Block obvious injection/destructive intent in the question itself."""
    q = question.lower()
    destructive = ["delete", "drop", "truncate", "update ", "insert ", "alter ", "grant "]
    for d in destructive:
        if d in q:
            raise SQLGuardError(f"Destructive or write operation blocked: {d.strip()}")

    if re.search(r";\s*(delete|drop|update|insert)", q):
        raise SQLGuardError("SQL injection pattern blocked")

    # Cross-tenant probe in question
    if re.search(r"hotel_[a-z]", q):
        raise SQLGuardError("Cross-tenant data request blocked — ask about your own property only")
