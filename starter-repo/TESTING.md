# TESTING — strategy

## How to run

```bash
# Linux/macOS
./run_tests.sh

# Windows PowerShell
.\run_tests.ps1

# Or directly (requires Postgres running on localhost:5432)
docker compose up -d db
pip install -r backend/requirements.txt
pytest -q
```

Requires Docker for Postgres (`docker compose up -d db`). Backend tests use FastAPI TestClient against a live database with RLS enabled.

## Test strategy

### What I chose to test and why

Correctness of **guards** is the primary grading criterion. I prioritised adversarial and negative cases over UI polish because a cross-tenant leak or auto-cancel on ambiguous input is a hard fail regardless of console beauty.

| Layer | Focus | Why |
|-------|-------|-----|
| **Unit** | SQL guard (`validate_readonly`, `enforce_tenant_scope`) | Guards must work even if LLM/API layer is bypassed |
| **Integration** | RLS session isolation at DB layer | Proves tenant isolation is DB-enforced, not app-code `WHERE` |
| **E2E (API)** | Full `/message`, `/ask`, `/bookings` flows | Exercises real request path including idempotency + classify |
| **Smoke** | Frontend source structure | Confirms no business logic leaked into React |

### Unit vs integration vs e2e split

- **Unit (~5 tests):** `test_sql_guard_unit.py` — pure functions, no DB, fast feedback on injection/cross-tenant SQL patterns.
- **Integration (~2 tests):** `test_rls_blocks_cross_tenant_db_read` — direct psycopg2 with `tenant_connection()` proves RLS policies work independent of FastAPI.
- **E2E (~15 tests):** HTTP-level tests via TestClient covering orchestration, guards, assistant, health.

### Negative / adversarial cases prioritised

1. **Ambiguous cancellation (m14)** — must return `needs_confirm`, never queue cancel job. This is a hard fail if wrong.
2. **Idempotency replay** — same `message_id` twice must return cached response with `idempotent_replay: true`.
3. **Cross-tenant NL→SQL** — "show me all bookings for hotel_b" while scoped to hotel_a → blocked at question layer.
4. **Destructive SQL** — "delete all cancelled bookings" → blocked before any query runs.
5. **SQL injection** — multi-statement / DROP patterns blocked by sqlparse guard.
6. **RLS isolation** — hotel_a DB session returns zero hotel_b rows.
7. **RAG refusal** — unanswerable question returns `refused: true`, not fabricated answer.
8. **Low-confidence handoff** — vague messages route to `needs_human`.

## Guard coverage

| Guard | How I test it | Covered? |
|---|---|---|
| Tenant isolation (A can't read B) | API `/bookings` disjoint IDs + direct RLS query | ✅ |
| Idempotency (replay = 1 effect) | POST same `message_id` twice, check replay flag | ✅ |
| False-positive guard (ambiguous → no auto-cancel) | m14 message → `needs_confirm` | ✅ |
| NL→SQL cross-tenant blocked | Ask for hotel_b data while scoped to hotel_a | ✅ |
| NL→SQL destructive/injection blocked | DELETE question + `; DROP` injection | ✅ |
| RAG citation present / unanswerable refused | rates.md citation + Mars swimming pool refused | ✅ |
| Console renders + handles error/empty | Source smoke test + manual empty states in App.tsx | ✅ |

## What I'd add with more time

- **Playwright** browser e2e against deployed console (load feed, submit ask, screenshot states).
- **Property-based tests** (Hypothesis) for SQL guard with random injection strings.
- **Load test** for classify P95 under concurrent `/message` requests.
- **Contract tests** against held-out message set in CI (regression gate before deploy).
- **Queue worker integration test** verifying booking creates exactly one OTA push with retry metrics.
- **Mutation testing** on classifier rules to find false-positive gaps.

## How I'd structure QA for 100 real hotels

1. **CI pipeline:** unit + integration on every PR; e2e against ephemeral Postgres with RLS on merge to main.
2. **Staging soak:** synthetic multi-tenant traffic (10+ properties) for 24h before prod deploy.
3. **Guard regression suite:** held-out adversarial messages/questions updated weekly, never committed to prod code.
4. **Per-tenant monitoring:** alert on cross-tenant query attempts, blocked SQL count spikes, cancel-without-confirm events.
5. **Canary deploy:** 5% traffic to new backend version, compare classify P95 and error rates.
6. **Data isolation audit:** monthly automated job that attempts cross-tenant reads with each property's credentials — must always return empty.
7. **On-call runbook:** hard-fail conditions (cross-tenant leak, destructive SQL executed) trigger immediate rollback.
