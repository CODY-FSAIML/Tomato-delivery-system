# Tomato Live — backend

API-first food delivery dispatch service. Python/FastAPI, PostgreSQL/PostGIS, durable SQL queue, JWT and Server-Sent Events. SQLite is a local development fallback, not the production database.

[Submission and five-minute demo](SUBMISSION.md) | [Verification and monitoring](VERIFICATION.md) | [Live Azure docs](https://tomato-live-drh8f8f8e5bbgxdf.austriaeast-01.azurewebsites.net/docs) | [Architecture](ARCHITECTURE.md) | [Verification matrix](REQUIREMENTS_MATRIX.md) | [Test evidence](TEST_REPORT.md) | [Walkthrough](WALKTHROUGH.md)

## Feature status

| Area | Status and evidence |
|---|---|
| M1 Authentication and roles | JWT and ownership checks passed. Azure denied unauthorized access. |
| M2 Orders | State transitions and idempotent creation tested. Four synthetic Azure orders reached delivery. |
| M3 Locations | Latest-location UPSERT and 60-second timeout tested. PostGIS index plans checked locally. |
| M4 Dispatch | Durable jobs and reservation races tested on PostGIS. Azure offered both nearby orders to the closest eligible rider. |
| M5 Tracking | Azure SSE delivered movement, status and ETA updates. Replay tested locally. |
| M6 Payments | Azure rejected a modified body, a replay and an unpaid acceptance. |
| M7 AI support | Both hosted questions used model tool calls. Server code reads the order and classifies delay reasons. |
| G1 Race tests | PostgreSQL suite covers concurrent workers, acceptance, expiration, cancellation and delivery. |
| G2 Simulator | Local 200 orders / 100 riders passed. Local 300 orders / 100 riders over 120 seconds passed. Hosted load remains untested. |
| Bonus A Batching | Azure showed two pickups and two drops on one rider's route. |
| Bonus B Surge | Azure offered the higher-pressure job first in a two-zone check. |
| Bonus C Rate limiting | API quotas are per process. The hosted demo allows 3 concurrent sessions and 5 starts per client address per 10 minutes. |

See the [contract and checklist audit](COMPLIANCE.md) for evidence boundaries and the outstanding five-day commit history requirement.

## Quick start

```bash
cp -n .env.example .env
# Check that DATABASE_URL is unset for local Compose. An override connects BOTH services to that database.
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

## Test Logins and Evaluation Actors

Use [Swagger on Azure](https://tomato-live-drh8f8f8e5bbgxdf.austriaeast-01.azurewebsites.net/docs) or a local evaluation instance. Each call creates new identities. There are no shared test passwords or reusable JWTs in this guide.

1. With `ENABLE_EVAL=true`, open `POST /api/eval/actors` in Swagger, select **Try it out** and submit the example below without authentication. With evaluation disabled, a valid request returns 404.
2. Read `customers[0].token`, `restaurants[0].token` and `riders[0].token` from the private response. Keep the matching IDs. The rider also has a capacity. Tokens expire after 24 hours. Calling the hook again creates different actors who cannot access the previous customer's orders.
3. In **Authorize**, enter the token alone. For an HTTP client use `Authorization: Bearer <token>`. Switch tokens between roles. The customer creates and tracks the order, the owning restaurant accepts and marks it ready, and the rider checks offers, accepts, picks up and delivers. The payment webhook uses a signature instead of a bearer token.
4. For password-based testing, send your own disposable email and a unique 8?128 character password to `POST /api/auth/register`, then the same fields to `POST /api/auth/login`. Registration creates customers only. The evaluation hook issues tokens directly without passwords. Admin credentials are private and unnecessary for the evaluator flow.

```json
{
  "riders": 2,
  "restaurants": 1,
  "customers": 1,
  "near": {"lat": 21.1904, "lng": 81.2849},
  "rider_capacity": 2
}
```

Do not publish the actor response, bearer headers or Swagger screenshots containing tokens. The judging webhook fixture is public by design. Disable the evaluation hook and replace the fixture before any non-evaluation use.

## API contract

`Authorization: Bearer <token>` for all protected endpoints. `GET /health`, `/docs`, `/openapi.json`, signed webhook, register/login and env-gated eval actor creation are public. All errors use `{"error":{"code":"...","message":"...","details":[...]}}` (`details` optional).

| Method | Path | Role / details |
|---|---|---|
| POST | `/api/eval/actors` | Exact evaluation hook; `ENABLE_EVAL=true` |
| POST | `/api/orders` | Customer; required `Idempotency-Key` |
| POST | `/api/orders/:id/status` | Owner restaurant/rider/customer/admin depending on transition |
| POST | `/api/riders/:id/location` | Rider self; `{ "lat":21.2,"lng":81.3 }` |
| GET | `/api/riders/:id/offers` | Rider self; active offers only |
| POST | `/api/riders/:id/offers/:offerId/accept` | Rider self; no body needed |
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
- **Durable queue:** READY and enqueue occur in one transaction. Worker selects due jobs with `FOR UPDATE SKIP LOCKED`. Worker death rolls back the transaction; committed offers and future deadlines remain persisted. Poll every 200 ms when idle. Retry after 2 to 8 seconds when no candidate is available.
- **Concurrency:** A job locks its order; offer acceptance locks that same order and its rider. Every capacity mutation locks the rider. `active + reserved <= capacity` database CHECK; partial unique indexes allow at most one pending and one accepted offer per order. Offer expiry and cancellation release reservations once. Duplicate accept of the already accepted offer is idempotent. Late accept rechecks the deadline after acquiring the rider lock and returns 409; it cannot steal a subsequent assignment. Expired offer is advanced by the worker. Workers prefer untried riders; retries of previously tried riders have a cooldown.
- **Nearest rider:** PostGIS nearest-neighbor probe, then indexed `ST_DWithin` plus distance order, with active/reserved capacity, and last-seen freshness. Recheck location and capacity after acquiring a rider lock; skip busy locks to avoid head-of-line blocking. Radius default 8km. Under concurrent contention, a locked closer rider may be skipped. SQLite uses a bounding box plus exact Haversine distance and `BEGIN IMMEDIATE` write serialization.
- **Location:** UPSERT a single latest location per rider, spatial index and timestamp index. Separate table avoids contention with capacity row. At 100 riders, 5-second pings give 20 writes/s; 10,000 riders give 2,000 writes/s, requiring real benchmarking. No growing location history. Rider silent for 60 seconds is offline by freshness predicate; no cron necessary. Assigned offline riders are reported to support; automatic reassignment after acceptance is not implemented.
- **Payment:** HMAC constant-time check, +/-300-second timestamp window, event ID primary key, order row lock, exact Decimal amount match. Replays and additional successful payment events for already-paid orders return 409 without changes. Failed signatures return 401. Mock totals supplied by client are accepted when no priced items are provided; a production price catalog and refund workflow are out of scope.
- **Support** uses an authorized order snapshot and dispatch facts. The provider receives only allowlisted intent keywords. It can request get_order_context with where or late. The backend supplies every fact, classifies observed blockers and never claims lateness without a promised time. Missing credentials, invalid tool arguments and provider failures use deterministic support.

## Gemini and Azure bonus settings

The operator confirmed the Azure provider and model below. The bonus values are the evaluation configuration. Configure GEMINI_API_KEY separately as a secret. Never paste a key into source or commit .env.

```dotenv
AI_PROVIDER=gemini
AI_MODEL=gemini-3.1-flash-lite
BATCH_ROUTES=true
MAX_DETOUR_KM=2
MAX_DELAY_MIN=8
SURGE=true
SURGE_WINDOW=3
RATE_LIMIT=true
```

Use rider_capacity=2 in the evaluator actor request to exercise paired routes. No settings were changed during submission preparation. The local default keeps batching and surge off. [Google documents the stable model and function calling](https://ai.google.dev/gemini-api/docs/models/gemini-3.1-flash-lite). With an authorized key in the process environment, run `python scripts/check_model.py` to verify model access and both intents with synthetic data. This makes two potentially billable requests after the model availability check.

## Tests and simulation

```bash
python -m pytest -q
python scripts/simulate.py --orders 200 --riders 100
python scripts/simulate.py --orders 300 --riders 100 --spread-seconds 120
# On a fresh instance:
python scripts/smoke_tracking.py
```

The simulator and tracking commands above require an empty, dedicated evaluation instance. For reproducible local runs, activate the virtual environment and use Docker Desktop with the following commands. Each creates and stops a disposable PostgreSQL database bound to loopback. The test suite ignores DATABASE_URL. CI supplies TOMATO_TEST_PORT and TOMATO_TEST_PASSWORD for a dedicated local database named tomato_test. Never point this port at a forwarded database. Integration tests clear their tables.

```bash
python scripts/isolated.py
python scripts/isolated.py sse
python scripts/isolated.py 20 10 0
python scripts/isolated.py 200 100 0
python scripts/isolated.py 300 100 120 --seed 42 --capacity 2 --concurrency 24 --delivery-seconds 1
```

The simulator checks observed rider loads and verifies final order states. The disposable runner also verifies SQL assignments, expired offers and remaining loads. Direct HTTP-only runs return null for expired offers because the public API hides expired offers. Delivery time is compressed. The seed controls client randomness, while scheduling, IDs and server-side actor jitter vary.

## Configuration and deployment

Set environment values outside Git. The API reads process variables. Compose reads .env for interpolation and Azure uses App Service settings. Do not use a cloud DATABASE_URL for local tests. For the isolated runner ignore any existing .env and use its generated database.

| Setting | Use |
|---|---|
| DATABASE_URL | Supabase session pooler on 5432 with a URL-encoded password. Remote PostgreSQL requires SSL. Prefer sslmode=verify-full with a trusted sslrootcert path. |
| JWT_SECRET | Stable high-entropy signing key shared by all API processes. Missing value gives an ephemeral per-process key. |
| ENABLE_EVAL, WEBHOOK_SECRET | For judging set true and whsec_aiopen_r2_test. Disable eval afterward and configure a private provider secret. The public judging secret offers no real payment protection. |
| RUN_WORKER, DISPATCH_WORKERS | Azure true with one thread by default. Compose separates the worker. Use 1 to 4 threads. |
| DB_POOL_SIZE | Default 5 plus 1 overflow per process. Count worker processes too. |
| DISPATCH_RADIUS_KM, OFFER_TTL_SECONDS | Defaults 8 km and 30 s. Offline cutoff is fixed at 60 s in config.py. |
| DISPATCH_RETRY_SECONDS, WORKER_POLL_SECONDS, ETA_SPEED_KMH | Defaults 2, 0.2 and 20. Use positive values. |
| ADMIN_EMAIL, ADMIN_PASSWORD | Optional one-time bootstrap for a new admin email. Register creates customers only. Login returns an actor ID and JWT. |
| GEMINI_API_KEY, AI_PROVIDER, AI_MODEL | Prefer Gemini when its key is present. Explicit gemini with no key stays deterministic. |
| OPENAI_API_KEY, AI_BASE_URL | Legacy provider with AI_PROVIDER=openai and a compatible AI_MODEL. With no explicit provider, OpenAI is selected only when Gemini credentials are absent. |
| BATCH_ROUTES, MAX_DETOUR_KM, MAX_DELAY_MIN | Optional two-order planning, disabled by default, limits 2 km and 8 min. |
| SURGE, SURGE_WINDOW | Optional queue priority, disabled by default, 3 s window capped at 10. |
| RATE_LIMIT | Enabled by default. See architecture for quotas. |

Use a dedicated database with PostGIS installed in public or extensions. The application sets the path to public, extensions and expects both schemas to be trusted. Restrict schema CREATE to trusted owners. The bootstrap role creates tables and the GiST index. For a new hosted project, review and obtain approval before applying migrations/001_backend_private.sql as table owner after initialization. It enables RLS and revokes public, anon and authenticated table access. Verify that the backend role owns the tables or has an appropriate policy. Audit grants with scripts/audit_grants.py and check separately for exposed views and RPCs. See [Supabase SSL instructions](https://supabase.com/docs/guides/platform/ssl-enforcement) for the project CA. No migration runs automatically on the hosted database.

Azure Linux Python 3.13 uses SCM_DO_BUILD_DURING_DEPLOYMENT=true and the existing startup command.

```bash
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

The main push workflow deploys to production. Review branch CI, hosted grants and configuration before authorizing a merge. GET /health checks SQL. GET /ready also checks embedded worker thread liveness. GET /api/admin/metrics requires admin JWT and includes database gauges and process-local counters. Request timing measures time to response headers. Separate workers have separate counters. Check due backlog for a stuck worker even when its thread is alive.

The deployed revision may differ from this branch. See TEST_REPORT.md for limitations, live checks and retry commands.


## AI Usage Log

| Stage | Assistance and verification |
|---|---|
| Requirements and design | ChatGPT helped interpret the competition brief, plan the order lifecycle and dispatch architecture, and prepare explanations for the walkthrough. |
| Implementation | Codex inspected the existing backend, generated and edited application code, tests, scripts and documentation. Work included authorization, payment checks, PostGIS dispatch, tracking, optional routing and quota logic, and the Gemini adapter. |
| Debugging | Codex reproduced failures involving zone boundaries, route reservations after movement and simulator error handling. Regression tests and repeated runs checked the fixes. Earlier unsuccessful runs are recorded in TEST_REPORT.md. |
| Testing | Codex ran automated SQLite and disposable PostGIS tests, local simulations and approved small hosted checks. GitHub Actions ran the contract suite. The hosted 300-order workload was not run. |
| Deployment guidance and human verification | ChatGPT and Codex assisted with settings, Supabase permissions, deployment checks and monitoring guidance. The project owner supplied the brief, reported manual health, docs and OpenAPI checks, managed Azure credentials, confirmed the provider and model, and reported the PR merge. Automated checks are identified separately from human observations. |
| Submission | Codex reviewed Git history, scanned for credentials, compared the supplied contract with the deployed routes, and prepared the documentation PR. |

**Runtime AI.** Gemini is the application's optional intent selector. The operator confirmed `gemini-3.1-flash-lite` in Azure. The provider can request only `get_order_context` with a `where` or `late` intent. Backend code authorizes the order, computes `classify_delay` and renders the answer from database facts. The response's `tool_calls` lists both processing steps. Only the first is a provider function. `deterministic_tool` indicates fallback and `llm_tool_call` indicates successful provider selection. The endpoint does not identify the model used by a particular call.
