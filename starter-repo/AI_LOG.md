# AI_LOG — tools, prompts, corrections, design decisions

## Tools used

| Tool | Purpose |
|------|---------|
| Cursor Agent (Claude) | Primary implementation — backend, frontend, tests, docs |
| FastAPI + psycopg2 | Backend API + Postgres with RLS |
| sqlparse | SQL parsing for read-only / single-statement guards |
| Docker Compose | Local Postgres + backend + mock OTA + frontend |
| pytest + TestClient | E2E API tests |

## Key design decisions

### 1. RLS over app-code WHERE (Part A guard)

**Decision:** Enable `FORCE ROW LEVEL SECURITY` on all tenant tables; set `app.current_property_id` via `set_config()` per request.

**Why:** Assignment explicitly requires RLS, not app-layer filtering. API endpoints use `tenant_connection(property_id)` which sets the session variable before any query.

**Trade-off:** Admin/bootstrap operations need `app.is_admin=true` session flag for property registration. Tenant API paths never set this flag.

### 2. Idempotency via processed_messages table

**Decision:** Store full response JSON keyed by `message_id`; replay returns cached response with `idempotent_replay: true`.

**Why:** Simpler than deduplicating per side-effect type; satisfies "exactly one side-effect" for message handling.

### 3. Queue-based side effects (not inline)

**Decision:** Background thread worker polls `queue_jobs` table; workflows only INSERT jobs + events synchronously.

**Why:** Assignment hard-fails on inline side-effects. Decouples HTTP response from OTA push / cancellation latency.

### 4. SQL tenant scope in code, not LLM

**Decision:** `enforce_tenant_scope()` appends `AND property_id = '{property_id}'` after validating read-only SQL. Cross-tenant literals in questions/SQL are blocked before execution.

**Why:** Never trust LLM to add tenant filter. Held-out grading includes injection and cross-tenant probes.

### 5. Rule-based classifier + optional LLM fallback

**Decision:** Stage 1 keyword rules with confidence scores; Stage 2 heuristics; optional OpenAI if `OPENAI_API_KEY` set.

**Why:** Works offline for development/CI; generalises via patterns not seed hard-coding. Ambiguous cancellation patterns explicitly penalised to <0.5 confidence.

### 6. RAG via keyword overlap (not embeddings)

**Decision:** Simple keyword matching over `kb/*.md` with citation of filename.

**Why:** KB is 3 small files; embeddings add infra complexity without benefit at this scale. Citation requirement still met.

## Where AI was wrong and how I caught it

| Issue | AI mistake | How caught |
|-------|-----------|------------|
| RLS blocked admin inserts | Initial RLS policies had no admin bypass → POST /property would fail | Reasoning about FORCE RLS + table owner; added `is_admin_session()` policy |
| Subselect tenant wrap | Wrapping SQL in subselect failed when inner query lacked `property_id` column | Template review; switched to append `AND property_id = ...` |
| Queue jobs RLS | Enabled RLS on queue_jobs → worker couldn't read cross-tenant pending jobs | Removed RLS from internal ops tables |
| Classifier over-confidence on m14 | First rule pass matched "cancel" keyword with high confidence | Added `AMBIGUOUS_CANCEL` patterns that cap confidence at 0.45 |

## Prompts used (representative)

- "Implement enforce_tenant_scope that never trusts LLM output — block cross-tenant literals and inject property_id filter in Python code"
- "2-stage classifier: rules with confidence, ambiguous cancellation must not auto-cancel"
- "Queue worker background thread — workflows enqueue only, no inline OTA push"

## Honest limitations

- Classifier is rule/heuristic-based without API key; held-out Hinglish may need LLM fallback in production.
- NL→SQL uses templates for common patterns; novel questions need `OPENAI_API_KEY` or refuse gracefully.
- Frontend polls every 10s rather than WebSocket realtime.
- Deployment URLs in RESULTS.md need to be filled after Render/Railway deploy.
