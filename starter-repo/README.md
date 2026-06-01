# HMS Capstone — Multi-Tenant Receptionist + Data Assistant + Owner Console

Full-stack implementation: orchestration (Part A), data assistant (Part B), owner console (Part C), and e2e tests (Part D).

**Guards first:** RLS tenant isolation, message idempotency, SQL safety, ambiguous-cancellation guard.

## Quick start

```bash
# Start all services (Postgres + backend + mock OTA + frontend)
docker compose up --build

# Backend:  http://localhost:8000
# Console:  http://localhost:5173
# Mock OTA: http://localhost:9000
```

## Run tests (one command)

```bash
# Linux/macOS
./run_tests.sh

# Windows
.\run_tests.ps1
```

## Project structure

```
backend/app/          FastAPI — Parts A + B
frontend/src/         React + TS owner console (Part C)
tests/                pytest e2e suite (Part D)
seed/                 Schema, data, RLS policies
kb/                   RAG knowledge base
mock_ota/             Flaky OTA simulator (:9000)
```

## API endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/health` | Health check |
| POST | `/property` | Register tenant + config |
| POST | `/message` | Classify + workflow (idempotent) |
| GET | `/events?property_id=` | Tenant-scoped events |
| GET | `/bookings?property_id=` | Tenant-scoped bookings |
| POST | `/ask` | NL→SQL or RAG |
| GET | `/metrics/classify` | Classify P95 latency |
| GET | `/metrics/ota` | OTA retry stats |

## Environment variables

| Variable | Default | Description |
|----------|---------|-------------|
| `DATABASE_URL` | `postgresql://hms:hms@localhost:5432/hms` | Postgres connection |
| `OTA_BASE_URL` | `http://localhost:9000` | Mock OTA server |
| `OPENAI_API_KEY` | (empty) | Optional LLM for classify + NL→SQL |
| `VITE_BACKEND_URL` | `http://localhost:8000` | Frontend API base |

## Deliverables

- [TESTING.md](./TESTING.md) — test strategy
- [RESULTS.md](./RESULTS.md) — measured numbers (fill after deploy)
- [AI_LOG.md](./AI_LOG.md) — AI usage and design decisions

## Deployment

Deploy backend (Dockerfile.backend) and frontend (frontend/Dockerfile) to Render, Railway, or Fly.io. Set `DATABASE_URL` to a Postgres instance with seed SQL applied.

See original assignment spec in sections below.

---

# Engineering Capstone — Assignment Brief

A single full-stack build that mirrors the real platform end to end. Three parts share **one multi-tenant Postgres** and **one deployment**. Pitched a notch above day-to-day work — we want to see range + judgment, not just one slice.

**Final-round task. Prioritise correctness of the guards (tenant isolation, idempotency, SQL safety) over UI polish.**

## Part A — Conversation Orchestration + Lifecycle (backend)

- `POST /property` — register a tenant + `property_config`
- `POST /message` — 2-stage classify → WorkflowRegistry → queue side-effects
- `GET /events`, `GET /bookings` — tenant-scoped via RLS

## Part B — Data Assistant: Hinglish NL→SQL + RAG

- `POST /ask` — data questions → guarded SQL; product help → RAG with citation

## Part C — Owner Console (frontend)

- React + TS SPA, mobile-first, lifecycle feed + Ask the Assistant

## Part D — QA & Testing

- Runnable e2e suite + TESTING.md strategy

See [TESTING.md](./TESTING.md) for how to run tests.
