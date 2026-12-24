# Verification report

## Hosted verification on 2026-12-24

**Verdict: the small Azure functional check passed.** [Azure service](https://tomato-live-drh8f8f8e5bbgxdf.austriaeast-01.azurewebsites.net/docs), merge da889040423ba61251558de1ff2015507782ea04. GitHub confirmed successful [contract tests](https://github.com/CODY-FSAIML/Tomato-delivery-system/actions/runs/51591006810) and [Azure deployment](https://github.com/CODY-FSAIML/Tomato-delivery-system/actions/runs/51591006809). The service has no revision endpoint, so the SHA is attributed from deployment history.

### Hosted observations

Four synthetic evaluation orders were created and delivered across two small scenarios starting at 13:16 and 13:18 UTC. Test actors and orders remain. No records were deleted, no database migration ran and no Azure setting changed. No hosted load test ran.

| Check | Observed result |
|---|---|
| Health and API | /health, /ready, /docs and /openapi.json returned 200. All 16 documented API paths present. Required Idempotency-Key and X-Signature headers and text/event-stream response declared. |
| Auth | Synthetic customer registration 201, login 200, wrong password 401. Missing order credentials 401. Another customer received 403 for both tracking and support. |
| Creation and payment | Same key and payload returned the original ID with 200. Changed total returned 409. Unpaid acceptance returned 409. A modified signed body returned 401. Valid payment returned 200 and replay returned 409. |
| Async dispatch | Two concurrent READY responses had no rider. The closer rider received both offers and the farther rider received zero. Parallel acceptance succeeded, repeat acceptance was idempotent. Server timestamps showed 3.05 and 2.49 seconds from READY to acceptance, including polling. |
| Lifecycle and SSE | PLACED through DELIVERED completed. The stream opened at ACCEPTED, then showed READY, assignment, PICKED_UP, GPS movement and DELIVERED. Snapshot ETA changed from 13 to 12 to 1 to 0 minutes. Both terminal reads omitted live coordinates. |
| A batching | The shared rider's route showed pickup, pickup, drop, drop. SQL confirmed two payments, two matching accepted offers, one rider, two deliveries and zero remaining active or reserved units. |
| B surge | One order per zone with one versus two fresh rider slots. The higher-pressure order became READY 3.67 ms later but received its offer 460.92 ms earlier. Database demand and supply query counts each rose from zero to two. Both orders were delivered with zero remaining loads. This is one controlled comparison. |
| C rate limit | A dedicated customer's first 30 missing-order support requests returned 404 without a model call. Request 31 returned 429 with Retry-After of 42 seconds. |

### Gemini evidence

Azure returned **llm_tool_call** for both support questions. The unpaid order returned PLACED and PAYMENT_PENDING without ETA. The assigned order returned READY and AWAITING_PICKUP with a 13-minute ETA. Neither response used deterministic_tool. The deployment's response schema does not expose provider or model identity. The operator confirmed the current Azure App Service settings as `AI_PROVIDER=gemini` and `AI_MODEL=gemini-3.1-flash-lite`. This confirmation came from the operator, not an independent Azure management query. The response mode proves tool use but cannot identify the model used by each historical request. No runtime configuration was changed.

A separate direct Google check used the locally authorized key and synthetic data. The earlier local gemini-2.5-flash returned metadata but generation failed with HTTP 404 indicating access was unavailable for new users. The fallback was detected. A process-only override to gemini-3.5-flash-lite passed the model check and both actual function calls in scripts/check_model.py. No local or hosted secrets or settings were changed.

### Supabase

Verified TLS session to PostgreSQL 17.12 with PostGIS 3.3.7 in extensions. The seven protected tables had RLS enabled, owner access, no client grants or policies, and no client-readable direct dependent views. All 14 zero-row queries under anon and authenticated were denied. All seven unauthenticated REST requests with limit=0 returned HTTP 401 requiring an API key. No publishable key or Supabase end-user JWT was available to test keyed REST directly. Read-only SQL checks were scoped to synthetic orders and aggregate counters.

The following sections describe earlier local or pre-merge evidence. The hosted results above take precedence for current status.

## Baseline at 71a6ec3 and environment

Windows PowerShell, Python 3.11.9 project virtual environment, Docker PostgreSQL 16.4 with PostGIS 3.4.3. HTTP runs used local Uvicorn with two embedded dispatch threads. The target Azure environment uses Python 3.13 and a different database. The local numbers do not establish B1 capacity.

Executed from the repository with the virtual environment selected.

```powershell
python -m pip install --no-index -q -r requirements-dev.txt
python -m pip check
python -m compileall -q app scripts tests
python -m pytest -q --tb=short
docker compose config --quiet
python scripts/isolated.py
python scripts/isolated.py sse
python scripts/isolated.py 20 10 0
python scripts/isolated.py 200 100 0
python scripts/isolated.py 300 100 120
```

The pre-existing isolated environment satisfied all dependencies. Compilation, imports and pip checks passed. Compose validation returned no syntax errors with a sandbox warning about Docker client config permissions. No production containers were rebuilt.

- SQLite passed 17 tests with one PostGIS-only skip. PostgreSQL passed all 18 in 9.84 s. Both emitted a Starlette/AnyIO deprecation warning.
- Eight concurrent creations returned one ID. Eight deliveries produced one success and seven conflicts. Eight duplicate payment events produced one success, seven conflicts and one payment row. Sixteen ready orders competed for ten slots with eight worker tasks. Ten distinct offers were accepted three times each, producing ten assignments and zero extra loads. Cancellation versus acceptance, expired acceptance versus worker, offline recovery and simulated precommit failure passed.
- The first zone test exposed floating-point boundary drift in SQLite. PostgreSQL then exposed rounding of integer casts. Explicit floor with a small shared tolerance passed on both. The initial dense distance-order plan sorted thousands of rows. The final separate KNN probe used Index Scan using ix_rider_geog in 0.108 ms. The 8 km fallback used Bitmap Index Scan on that index and sorted 45 qualifying rows in a 5.955 ms query. Both used 10,000 synthetic locations. These are individual EXPLAIN ANALYZE observations.
- The disposable migration passed twice on placeholder tables with direct client grants and preserved access to an unrelated table. A later run on the actual application schema denied an anonymous SELECT. The migration was not applied to the hosted database.
- HTTP SSE smoke verified status history, pickup coordinates, non-null ETA and replay from cursor zero. Local model failure and prompt injection cases used a deterministic fallback.

## Simulator evidence

The following baseline runs used seed 42, capacity two, five restaurants, up to 50 customers, 24 concurrent HTTP requests and a one-second compressed delivery interval. Rider loops target five-second pings and poll for offers. Scheduling and server-side randomness still vary. Percentiles in each cell are p50 / p95 / p99 in milliseconds. Request timing excludes the client semaphore wait. Dispatch spans database READY to acceptance. SSE measures READY timestamp to local receipt of the durable frame, with three sampled streams per run. Clocks shared the same machine.

| Orders / riders / spread | Seconds | Requests | Dispatch ms | Request ms | SSE ms |
|---|---:|---:|---|---|---|
|20 / 10 / burst|5.03|208|864.71 / 1363.86 / 1386.42|94 / 312 / 406|850.05 / 885.76 / 885.76|
|200 / 100 / burst|57.59|5122|2613.87 / 4381.13 / 4910.02|187 / 609 / 906|190.46 / 337.74 / 337.74|
|300 / 100 / 120 s|136.12|11872|1947.12 / 3741.32 / 4304.50|188 / 656 / 1000|689.22 / 935.30 / 935.30|

All three runs created, paid, marked READY, assigned and delivered every requested order. Peak observed load was two in each run. Each recorded zero unassigned orders, duplicate assignments, capacity violations, API errors and expired offers. SQL checks found no remaining rider loads and no order missing a matching accepted offer or final DELIVERED state. These runs used default dispatch with quotas enabled and route and surge flags disabled. The preliminary 300-order run before the indexed probe and diagnostics also passed in 135.73 seconds. Run-to-run variation prevents attributing differences to any single change.

## Historical pre-merge live checks

On the existing Azure deployment, GET /health, /docs and /openapi.json returned 200. The documented evaluation paths were present. GET /api/orders/verification/track without credentials returned 401. The approved azure_smoke.py check received PLACED after 0.485 s, observed four idle heartbeat frames, then received CANCELLED 2.469 s after initiating cancellation. This includes the HTTP write and polling interval. No payment, movement or dispatch occurred in Azure. One cancelled order and two test actors remain.

GitHub push runs for main 9f5f43c showed success for Contract tests and the Azure deployment. This is evidence for the existing main revision only. The subsequent merge is covered above.

## Security and remaining checks

A pattern scan of local Git history identified local CI/Compose examples and parameterized URLs. No actual provider credential was identified. The local .env was absent from tracked history. This is a limited pattern review. The previous test setup could reuse a configured database and change rider records. The current harness supplies its own credentials and checks the engine. The branch removes admin impersonation of riders, enforces restaurant and rider transitions, ends tracking at token expiry, and stops terminal GPS disclosure.

The initial CA failure was resolved. The full-verification audit used the 2021 and 2025 CA templates from the [official Supabase CLI repository](https://github.com/supabase/cli/tree/b42c8917509717ebfa434c47cdb520ad511d306b/apps/cli/src/command-internal/supabase-ca-templates). The bundle is local under .venv/supabase-public-ca.pem. The read-only audit found PostgreSQL 17.12, PostGIS 3.3.7 in extensions, and all seven tables with RLS enabled, no forced RLS, no policies and no client table or column DML grants. The backend has owner membership and DML privileges. No client-readable public views directly dependent on these tables or client-executable public security-definer functions were found. Both Data API database roles denied SELECT with LIMIT 0 on each protected table, 14 of 14 checks. No application records were returned or changed. Applying the pending migration would lock these tables briefly, enable RLS and revoke PUBLIC, anon and authenticated access. The protections are already present. No hosted migration was run.

To repeat on another machine, obtain the database CA through [Supabase SSL settings](https://supabase.com/docs/guides/platform/ssl-enforcement) and use the following PowerShell commands from the activated environment. The audit checks table metadata only. Inspect any application views or security-definer RPCs separately. Verify the actual server version and role permissions before approving the migration.

```powershell
$env:SUPABASE_CA_FILE = "$HOME\Downloads\prod-ca-2021.crt"
python scripts/audit_grants.py
```

Additional commands for approved environments only.

```powershell
# Two potentially billable calls with synthetic test data. Set GEMINI_API_KEY securely first.
python scripts/check_model.py
# Leaves one cancelled order and two actors on the existing Azure evaluation service.
python scripts/azure_smoke.py
# Requires an isolated empty Azure staging instance with judging enabled.
python scripts/smoke_tracking.py --url $env:AZURE_STAGING_URL
# After an approved main deployment, with GitHub CLI authenticated.
gh run list --repo CODY-FSAIML/Tomato-delivery-system --branch main --limit 5
gh run view $env:RUN_ID --repo CODY-FSAIML/Tomato-delivery-system
```

Remaining checks include keyed REST, long-duration soak, physical worker termination, sustained database disconnection, 1,000+ riders and production sizing. No score or free-tier throughput guarantee follows from the tests.

## Final deployment review

Reviewed the five baseline commits from a212c53 to 71a6ec3, the subsequent support, grant audit and dispatch changes, and the diff against main 9f5f43c. The pattern scan found fixture credentials and variable references only. Both .env and the local public CA bundle are ignored. Compile checks, dependency checks and Compose validation passed. No new runtime package is required. The Azure workflow still targets production on main pushes or manual dispatch. The startup command remains compatible with the FastAPI object. This review did not inspect or alter the live App Service settings.

The default pool allows five connections plus one overflow **per process**, including any standalone worker process. Embedded workers share the API pool. Allow headroom for other services. Hosted pool quotas and peak utilization were not measured. The audit used verify-full with trusted certificates. The application defaults to required encryption for remote hosts and respects verify-full when provided in DATABASE_URL. The audit alone does not certify the runtime configuration.

Google lists gemini-3.1-flash-lite as stable. A mock exercised both tool intents, blocked unauthorized lookup before the provider call, checked outbound keyword redaction and rejected an injected alternate order ID. Running scripts/check_model.py stopped at its missing GEMINI_API_KEY guard. The later provider verification supersedes this initial result.

### Combined bonus run, local only

```powershell
$env:BATCH_ROUTES='true'
$env:SURGE='true'
$env:RATE_LIMIT='true'
python scripts/isolated.py 300 100 120
python scripts/isolated.py
```

The first combined run delivered 300/300 with no assignment or load inconsistencies but failed its zero-error criterion with seven retried HTTP conflicts. The original simulator did not retain error codes. A regression reproduced a 409 when a location change after pickup invalidated a previously reserved route. Detour eligibility is now assessed at offer issuance. Expiry, ownership, freshness and capacity remain mandatory when accepting. Error counts now include codes. Scoring skips redundant aggregates when all candidate jobs share one zone.

The simulator uses a single restaurant zone. The separate surge priority and aging test exercises multiple zones. The combined test checks the closest rider fills both slots first, a third order reaches the next rider and an expired offer cannot be accepted. The quota test exercises a 429 directly.

The second run recorded a transport ReadError while preparing an order. Of 300 paid orders, 299 reached READY and 295 were delivered. The simulator previously stopped draining all orders on any error. It now waits for the remaining READY orders and keeps the nonzero failure exit. The client idle connection expiry was shortened to two seconds. This does not establish a cause for the transport error.

### Final local results with all three bonuses enabled

The final isolated run exited successfully. All 300 orders were created, paid, marked READY, assigned and delivered over 136.03 s with 100 riders and a 120 s creation window. The simulator recorded 11,332 requests, maximum load two, zero API errors, zero duplicates, zero unassigned orders and zero capacity violations. SQL checks found zero timeouts, nonzero loads or inconsistent orders. Delivery time was simulated at one second.

| Metric in ms | p50 | p95 | p99 |
|---|---:|---:|---:|
| READY to acceptance | 2215.42 | 4352.66 | 4739.30 |
| HTTP request | 203 | 688 | 1062 |
| SSE READY frame (three samples) | 328.82 | 516.85 | 516.85 |

Dispatch p95 exceeded the earlier default run by about 0.61 s. The runs are separate observations without a specified pass threshold. No hosted latency can be inferred. The final local suite passed 20 SQLite tests with one PostGIS skip and 21 PostgreSQL tests in 10.39 s with one AnyIO deprecation warning. The final nearest probe used the GiST index in 0.097 ms. Compile, pip, Compose and OpenAPI import checks passed.

## Submission preparation checks

The six verification helpers formerly stored inside the local virtual environment were adapted into four Python checks and two read-only SQL files in scripts/. See [verification instructions](VERIFICATION.md). No runtime application code changed. A path and credential-pattern scan of the staged files and available Git history found no tracked virtual environment, private key, JWT or live credential. Matches were sample values and connection templates. The staged files also contained no exact matches for the local database URL or Gemini key. This limited scan cannot rule out every possible secret format.

- SQLite passed 20 tests with one PostGIS-only skip. The moved Python checks compiled and their help commands ran. The REST and Gemini probes passed mocked checks only during this preparation. No new provider call was made.
- A disposable PostgreSQL 16.4 / PostGIS 3.4.3 run exercised live_check.py, zone_check.py, db_evidence.sql and pressure.sql. External AI calls were disabled. Four orders were paid and delivered, with zero duplicate assignments, mismatches, expired offers, capacity violations or remaining loads. Four future cleanup jobs and zero due jobs were visible at sampling time.
- The first local quota probe saw 31 missing-order responses without a 429. The helper now covers a possible server window rollover with at most 61 requests. The repeat returned 429 with Retry-After. The earlier authorization check on the same synthetic account can also consume one quota slot.
- Local demand and supply counters were zero in this repeat. The two jobs did not demonstrate simultaneous zone scoring. The earlier hosted measurement and separate controlled regression remain the evidence for surge priority.
- No hosted load was executed. CPU, memory, database connections and hosted latency under load remain unmeasured. See the [approval-gated command and monitoring plan](VERIFICATION.md#hosted-workload-awaiting-separate-approval).
