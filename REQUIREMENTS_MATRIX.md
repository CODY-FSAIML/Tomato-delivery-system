# Verification matrix and implementation order

Start from 9f5f43c with the local root redirect and Compose override. Work in dev/competition-hardening. Priorities are P0 isolate tests and close Supabase grants, P1 dispatch safety and access controls, P2 load and diagnostics, P3 optional features and documentation.

## P0 verification

The four contract tests passed with an invalid inherited DATABASE_URL. tests/conftest.py forces temporary SQLite before app import, disables external AI calls and admin seeding, and checks the engine before tests run.

Applied migrations/001_backend_private.sql twice on disposable PostGIS 16 with seven placeholder tables and explicit grants to anon and authenticated. Both runs passed the migration's grant checks. All seven tables had RLS enabled and anon retained SELECT on an unrelated table. Hosted grants and backend access remain unverified. Apply as the table owner after initialization and verify the backend role can still read and write before rollout.

|Requirement|Baseline location and status|Gap and verification plan|
|---|---|---|
|Contract|main.py routes, schemas.py aliases, test_contract|Verify headers, webhook schema, SSE and Azure paths|
|M1|auth.py JWT, scrypt, owner checks|Add bad token, privileged access and stream denial cases|
|M2|service.py NEXT, db.py unique key, test_contract|Restrict admin bypass, canonical decimals, test transition matrix|
|M3|main.location, dispatch.candidates, db.init_db|Check KNN, EXPLAIN, SSL, grants, reconnect and stale locations|
|M4|dispatch.process_one, service.accept_offer, test_contract|Exercise rollback, expiry, cancellation and delivery races on PostGIS|
|M5|main.track, service.snapshot, smoke_tracking|Prevent terminal location disclosure, replay and measure SSE|
|M6|main.payment, test_contract|Strict syntax, stale signature and duplicate races|
|M7|support.ask, test_contract|Verify fallback, dispatch facts and injection resistance|
|G1|tests/test_contract.py partial|Isolate destructive tests and assert database invariants|
|G2|scripts/simulate.py partial|Add percentiles, SSE, seed and run three workloads|
|A|Capacity only|Test bounded route planner and ETA|
|B|No scoring|Test bounded queue priority|
|C|No limiter|Verify quota and retry headers|
|Engineering|Dockerfile, compose.yaml, .github/workflows|Verify database privileges, pool bounds, metrics, readiness and CI configuration|
