# Verification report

## Scope and environment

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

The following runs used seed 42, capacity two, five restaurants, up to 50 customers, 24 concurrent HTTP requests and a one-second compressed delivery interval. Rider loops target five-second pings and poll for offers. Scheduling and server-side randomness still vary. Percentiles in each cell are p50 / p95 / p99 in milliseconds. Request timing excludes the client semaphore wait. Dispatch spans database READY to acceptance. SSE measures READY timestamp to local receipt of the durable frame, with three sampled streams per run. Clocks shared the same machine.

| Orders / riders / spread | Seconds | Requests | Dispatch ms | Request ms | SSE ms |
|---|---:|---:|---|---|---|
|20 / 10 / burst|5.03|208|864.71 / 1363.86 / 1386.42|94 / 312 / 406|850.05 / 885.76 / 885.76|
|200 / 100 / burst|57.59|5122|2613.87 / 4381.13 / 4910.02|187 / 609 / 906|190.46 / 337.74 / 337.74|
|300 / 100 / 120 s|136.12|11872|1947.12 / 3741.32 / 4304.50|188 / 656 / 1000|689.22 / 935.30 / 935.30|

All three runs created, paid, marked READY, assigned and delivered every requested order. Peak observed load was two in each run. Each recorded zero unassigned orders, duplicate assignments, capacity violations, API errors and expired offers. SQL checks found no remaining rider loads and no order missing a matching accepted offer or final DELIVERED state. These runs used default dispatch with quotas enabled and route and surge flags disabled. The preliminary 300-order run before the indexed probe and diagnostics also passed in 135.73 seconds. Run-to-run variation prevents attributing differences to any single change.

## Live checks

On the existing Azure deployment, GET /health, /docs and /openapi.json returned 200. The documented evaluation paths were present. GET /api/orders/verification/track without credentials returned 401. The approved azure_smoke.py check received PLACED after 0.485 s, observed four idle heartbeat frames, then received CANCELLED 2.469 s after initiating cancellation. This includes the HTTP write and polling interval. No payment, movement or dispatch occurred in Azure. One cancelled order and two test actors remain.

GitHub push runs for main 9f5f43c showed success for Contract tests and the Azure deployment. The development commits are local and have no hosted CI or deployment evidence. No changes were pushed, merged or applied to Azure settings.

## Security and remaining checks

A pattern scan of local Git history identified local CI/Compose examples and parameterized URLs. No actual provider credential was identified. The local .env was absent from tracked history. This is a limited pattern review. The previous test setup could reuse a configured database and change rider records. The current harness supplies its own credentials and checks the engine. The branch removes admin impersonation of riders, enforces restaurant and rider transitions, ends tracking at token expiry, and stops terminal GPS disclosure.

The read-only Supabase grant audit failed certificate verification. No application rows were read. Obtain the database CA through [Supabase SSL settings](https://supabase.com/docs/guides/platform/ssl-enforcement) and use the following PowerShell commands from the activated environment. The audit checks table metadata only. Inspect any application views or security-definer RPCs separately. Verify the actual server version and role permissions before approving the migration.

```powershell
$env:SUPABASE_CA_FILE = "$HOME\Downloads\prod-ca-2021.crt"
python scripts/audit_grants.py
```

Additional commands for approved environments only.

```powershell
# Two potentially billable calls with synthetic test data. Set OPENAI_API_KEY securely first.
python scripts/check_model.py
# Leaves one cancelled order and two actors on the existing Azure evaluation service.
python scripts/azure_smoke.py
# Requires an isolated empty Azure staging instance with judging enabled.
python scripts/smoke_tracking.py --url $env:AZURE_STAGING_URL
# After an approved main deployment, with GitHub CLI authenticated.
gh run list --repo CODY-FSAIML/Tomato-delivery-system --branch main --limit 5
gh run view $env:RUN_ID --repo CODY-FSAIML/Tomato-delivery-system
```

Unverified areas include hosted Data API exposure, staging rider movement, long-duration connection soak, actual provider calls, physical worker termination, sustained database disconnection, Python 3.13 execution of this branch, 1,000+ riders, and production sizing. No score or free-tier throughput guarantee follows from the tests.
