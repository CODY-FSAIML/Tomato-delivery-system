# Tomato Live — backend

API-first food delivery dispatch service. Python/FastAPI, PostgreSQL/PostGIS, durable SQL queue, JWT and Server-Sent Events. SQLite is a local development fallback, not the production database.

## Quick start

```bash
cp .env.example .env
# Replace JWT_SECRET and POSTGRES_PASSWORD with strong secrets.
# Keep ENABLE_EVAL=true and WEBHOOK_SECRET=whsec_aiopen_r2_test for judging.
docker compose up --build -d
curl http://localhost:8000/health
```

OpenAPI: `http://localhost:8000/docs` and `/openapi.json`. The separate worker consumes `dispatch_jobs`; the API does not dispatch inside the READY HTTP request. Scale with `docker compose up -d --scale worker=3`. Use a fresh evaluation database for the simulator. Stop with `docker compose down`; `docker compose down -v` deletes data.

Without Docker (Python 3.13):

```bash
python -m venv .venv
source .venv/bin/activate   # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
# Windows PowerShell: $env:ENABLE_EVAL='true'
ENABLE_EVAL=true RUN_WORKER=true uvicorn app.main:app --port 8000
```

SQLite uses one file and an embedded background worker. In a production environment supply a PostgreSQL connection URL with PostGIS enabled. The service initializes the schema on startup; use a database account permitted to create the extension/indexes for bootstrap. For real production, separate schema migrations from runtime credentials. Use a strong JWT secret, TLS, bounded connection pools and a reverse proxy that disables buffering for `/track`.

## API contract

`Authorization: Bearer <token>` for all protected endpoints. `GET /health`, `/docs`, `/openapi.json`, signed webhook, register/login and env-gated eval actor creation are public. All errors use `{"error":{"code":"...","message":"...","details":[...]}}` (`details` optional).

| Method | Path | Role / details |
|---|---|---|
| POST | `/api/eval/actors` | Exact evaluation hook; `ENABLE_EVAL=true` |
| POST | `/api/orders` | Customer; required `Idempotency-Key` |
| POST | `/api/orders/:id/status` | Owner restaurant/rider/customer/admin depending on transition |
| POST | `/api/riders/:id/location` | Rider self/admin; `{ "lat":21.2,"lng":81.3 }` |
| GET | `/api/riders/:id/offers` | Rider self/admin; active offers only |
| POST | `/api/riders/:id/offers/:offerId/accept` | Rider self/admin; no body needed |
| GET | `/api/orders/:id` | Customer, restaurant, assigned rider, admin; includes total/status/ETA |
| GET | `/api/orders/:id/track` | Same authorization; SSE with JSON frames |
| POST | `/api/payments/webhook` | Raw-body HMAC verification, no JWT |
| POST | `/api/support/ask` | Authorized order access; `{ "order_id":"...", "question":"where is my order?" }` |
| POST | `/api/auth/register`, `/api/auth/login` | `{ "email":"...", "password":"..." }` |
| POST | `/api/admin/actors` | Admin provisions role, credentials, optional location/capacity |

### Evaluator walkthrough

1. `POST /api/eval/actors` with `{"riders":2,"restaurants":1,"customers":1,"near":{"lat":21.2,"lng":81.3},"rider_capacity":2}`. Response includes `riders:[{id,token,capacity}]`, `restaurants:[{id,token}]`, `customers:[{id,token}]`. Restaurants and customers start at `near`, riders near that point. Use the relevant token for each request.
2. Customer creates an order with `Idempotency-Key: example-1` and body `{"restaurant_id":"<restaurant id>","total":150,"delivery":{"lat":21.21,"lng":81.31}}`. Response has `id`, `status: "PLACED"`, `total:150`. Optional `items:[{"name":"Meal","quantity":1,"price":150}]`; total is calculated if all items are priced. Restaurant location is authoritative when configured. Eval customer's seeded location can serve as a default dropoff. Same key and canonical request returns existing order (200); same key and different payload gives 409. First request gives 201.
3. Send payment event as raw JSON. Signature header `X-Signature: t=<unix seconds>,v1=<hex HMAC-SHA256>`. Message to sign is ASCII timestamp, a period, and the exact raw body bytes. Example:

```python
import time, json, hmac, hashlib, httpx
raw = json.dumps({"id":"evt-1","type":"payment.succeeded","data":{"order_id":"<id>","amount":150}}, separators=(',',':')).encode()
t = str(int(time.time()))
sig = hmac.new(b'whsec_aiopen_r2_test', t.encode()+b'.'+raw, hashlib.sha256).hexdigest()
httpx.post('http://localhost:8000/api/payments/webhook', content=raw,
    headers={'Content-Type':'application/json','X-Signature':f't={t},v1={sig}'})
```

4. Restaurant posts `{"status":"ACCEPTED"}`, then `{"status":"READY"}` to order status endpoint. Poll rider offers. `GET /api/riders/:id/offers` returns exactly `{"offers":[{"offer_id":"...","order_id":"..."}]}`. Accept within 30 seconds. Rider posts `PICKED_UP`, then `DELIVERED`.
5. Customer tracking (separate terminal):

```bash
curl -N -H 'Authorization: Bearer <customer token>' http://localhost:8000/api/orders/<id>/track
```

SSE uses default `message` frames with `id` and `data` JSON. Initial/current snapshots include `id,status,rider_id,location,rider_location,rider_online,eta_minutes,eta_seconds` (ETA nullable). Durable order-update frames contain historical status and `event_type:order_update`; latest snapshot contains live location and ETA. `Last-Event-ID` replays later durable order updates. Location is a latest-value stream, not a history. Browser native EventSource cannot set bearer headers; use `fetch()` streaming or an EventSource polyfill. Heartbeats every 15 seconds. ETA uses Haversine distance * 1.25 / 20 km/h, via restaurant before pickup, then direct to customer. This is an estimate, not traffic-aware routing.

## Architecture and invariants

```mermaid
flowchart LR
  C[Customer] --> API[FastAPI / JWT]
  R[Restaurant] --> API
  M[Mock payment provider] --> API
  D[Rider] --> API
  API --> DB[(PostgreSQL / PostGIS)]
  API --> Q[Durable dispatch_jobs table]
  Q --> W[Dispatch workers]
  W --> DB
  DB --> SSE[SSE gateway / snapshot + order event log]
  SSE --> C
  API --> S[Support tools / optional model intent]
  S --> DB
```

- **Order state:** PLACED -> ACCEPTED -> READY -> PICKED_UP -> DELIVERED. Restaurant accepts only after paid. Customer may cancel PLACED/ACCEPTED; restaurant/admin may also cancel READY; no cancellation after pickup. Cancellation releases capacity. Refund processing is not implemented. Assignment is represented by `rider_id` rather than an extra order state.
- **Durable queue:** READY and enqueue occur in one transaction. Worker selects due jobs with `FOR UPDATE SKIP LOCKED`. Worker death rolls back the transaction; committed offers and future deadlines remain persisted. Poll every 200 ms when idle. Retry every 2s when no candidate is available.
- **Concurrency:** A job locks its order; offer acceptance locks that same order and its rider. Every capacity mutation locks the rider. `active + reserved <= capacity` database CHECK; partial unique indexes allow at most one pending and one accepted offer per order. Offer expiry and cancellation release reservations once. Duplicate accept of the already accepted offer is idempotent. Late accept rechecks the deadline after acquiring the rider lock and returns 409; it cannot steal a subsequent assignment. Expired offer is advanced by the worker. Workers prefer untried riders; retries of previously tried riders have a cooldown.
- **Nearest rider:** PostGIS indexed `ST_DWithin` plus distance order, with active/reserved capacity, and last-seen freshness. Recheck location and capacity after acquiring a rider lock; skip busy locks to avoid head-of-line blocking. Radius default 8km. Under concurrent contention, a locked closer rider may be skipped. SQLite uses a bounding box plus exact Haversine distance and `BEGIN IMMEDIATE` write serialization.
- **Location:** UPSERT a single latest location per rider, spatial index and timestamp index. Separate table avoids contention with capacity row. At 100 riders, 5-second pings give 20 writes/s; 10,000 riders give 2,000 writes/s, requiring real benchmarking. No growing location history. Rider silent for 60 seconds is offline by freshness predicate; no cron necessary. Assigned offline riders are reported to support; automatic reassignment after acceptance is not implemented.
- **Payment:** HMAC constant-time check, +/-300-second timestamp window, event ID primary key, order row lock, exact Decimal amount match. Replays and additional successful payment events for already-paid orders return 409 without changes. Failed signatures return 401. Mock totals supplied by client are accepted when no priced items are provided; a production price catalog and refund workflow are out of scope.
- **Support:** `get_order_context` authorizes and reads order snapshot; `classify_delay` returns operational reason code. Optional `OPENAI_API_KEY` enables an OpenAI-compatible function-calling model for intent selection, never for inventing order status. With no key, deterministic tool routing produces the same grounded facts. Only the question is passed to the intent model (avoid sensitive free-text); actual order data stays local. No promised-delivery timestamp exists, so support distinguishes observed blockers from unverified lateness.

## Tests and simulation

```bash
python -m pytest -q
python scripts/simulate.py --orders 200 --riders 100
python scripts/simulate.py --orders 300 --riders 100 --spread-seconds 120
# On a fresh instance:
python scripts/smoke_tracking.py
```

The default suite runs SQLite; set `DATABASE_URL` to an empty PostgreSQL/PostGIS database to run against the actual row-locking implementation. CI is configured for both. The simulator uses compressed deliveries (one second by default), polls/accepts offers, updates locations, delivers orders, checks observed duplicate assignment and capacity, then verifies final states. It is not an estimate of real-world delivery time. Use a fresh DB to avoid old evaluation actors competing for offers.

### Verified locally

- 4 integration tests passed on SQLite (race/capacity, payment, idempotency, timeout, roles, cancellation, support).
- 20 orders / 10 riders: all delivered, max load 2, zero simulator errors, 3.89 seconds.
- 200 orders / 100 riders: all delivered, max load 2, zero simulator errors, 29.83 seconds.
- Live SSE smoke: received durable status history, updated coordinates, and non-null ETA.
- Production PostgreSQL/PostGIS, public deployment and external LLM calls were not executed in the local environment. CI is configured but not yet run. Actual evaluator workload and network performance remain unverified.

## Deployment and submission

Deploy the Dockerfile as a public web service, with a PostGIS database and `RUN_WORKER=true` for a single service, or run separate worker service `python -m app.dispatch` with API `RUN_WORKER=false`. Supply `DATABASE_URL`, strong `JWT_SECRET`, `ENABLE_EVAL=true`, `WEBHOOK_SECRET=whsec_aiopen_r2_test`. Do not use the evaluation secret on a real payments deployment. Disable eval after judging. Optional `ADMIN_EMAIL` and `ADMIN_PASSWORD` bootstrap an admin; optional `OPENAI_API_KEY` enables model calls. Do not commit `.env`.

Create the public GitHub repository after the brief unlocks, e.g. with GitHub CLI:

```bash
git init -b main
git add .
git commit -m "Implement Tomato Live dispatch backend"
gh auth login
gh repo create tomato-live --public --source=. --remote=origin --push
```

The project includes GitHub Actions, Docker Compose, and a portable single-service Dockerfile. The supplied source is not itself a public repository or a live deployment. No bonus route optimizer, surge assignment or rate limiter is claimed; capacity-2 is enforced but does not optimize a multi-stop route. At higher SSE fan-out replace per-subscriber polling with shared fan-out/pub-sub, benchmark PostGIS and pool sizes, and introduce event retention/migrations/metrics before real production traffic.
