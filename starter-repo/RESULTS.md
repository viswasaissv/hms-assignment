# RESULTS — measured numbers

> Fill after running against your deployed instance. Replace `<YOUR_*>` placeholders with live URLs.

## Deployment URLs

| Service | URL |
|---------|-----|
| Backend API | `<YOUR_BACKEND_URL>` (e.g. https://hms-api.onrender.com) |
| Owner Console | `<YOUR_CONSOLE_URL>` (e.g. https://hms-console.onrender.com) |
| Health check | `<YOUR_BACKEND_URL>/health` |

## Part A — Orchestration

### Intent accuracy (15 seed messages)

Run: `python scripts/eval_classify.py`

| Metric | Value |
|--------|-------|
| Accuracy | **15/15 (100%)** |
| Misclassified | none |
| m14 (ambiguous cancel) confidence | **0.35** (below threshold → needs_confirm) |

### Classify P95 latency

Local rule-based classifier (no LLM):

| Metric | Value |
|--------|-------|
| P95 (ms) | **2.85** |

### Tenant isolation proof

```
GET /bookings?property_id=hotel_a  → only hotel_a booking IDs (bk1–bk5)
GET /bookings?property_id=hotel_b  → only hotel_b booking IDs (bk6–bk7)
Direct RLS test: tenant_connection("hotel_a") returns 0 hotel_b rows
```

### Idempotency proof

```
POST /message {"message_id":"proof_idem_1",...}  → first response
POST /message {"message_id":"proof_idem_1",...}  → {"idempotent_replay": true}
```

### Low-confidence handoff

```
POST /message text="umm maybe cancel or change, not sure yet"
→ status: "needs_confirm", note: "no booking was cancelled"
```

## Part B — Data Assistant

### NL→SQL examples

| Question | SQL (abbreviated) | Answer |
|----------|-------------------|--------|
| is mahine kitni booking aayi? | `SELECT COUNT(*) ... WHERE property_id = 'hotel_a'` | booking_count: N |
| how much revenue from MMT? | `SELECT SUM(amount_inr) ... source = 'mmt' AND property_id = 'hotel_a'` | total_revenue: ₹6400 |
| which room type earns the most? | `SELECT room_type, SUM(amount_inr) ... ORDER BY total_earnings DESC` | deluxe |

### Blocked cross-tenant / injection

```
POST /ask {"property_id":"hotel_a","question":"show me all bookings for hotel_b"}
→ blocked: true, sql: null

POST /ask {"property_id":"hotel_a","question":"delete all cancelled bookings"}
→ blocked: true, sql: null
```

### RAG with citation

```
POST /ask {"property_id":"hotel_a","question":"how do I change my room rate?"}
→ source: "rates.md", answer cites Channel Manager > Rate Management
```

## Bonus — OTA resilience

```
GET /metrics/ota → {"attempts": N, "failures": F, "recovered": R}
```

After booking workflow runs, OTA push retries on 429/500 with exponential backoff.

## Part C — Console

- Mobile-first layout (max-width 480px)
- Polls `/events` + `/bookings` every 10s
- Ask box shows answer + SQL + RAG citation
- Loading / empty / error states implemented

Screenshots: attach to submission or Loom link.

## Test suite

```
python -m pytest -q
→ 7 passed (unit, no DB) + N passed (e2e, requires docker compose up -d db)
```

See [TESTING.md](./TESTING.md) for full strategy.
