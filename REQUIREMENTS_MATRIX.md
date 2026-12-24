# Verification matrix and implementation order

Start from 9f5f43c with the local root redirect and Compose override. Work in dev/competition-hardening. Priorities are P0 isolate tests and close Supabase grants, P1 dispatch safety and access controls, P2 load and diagnostics, P3 optional features and documentation.

## P0 verification

The four contract tests passed with an invalid inherited DATABASE_URL. tests/conftest.py forces temporary SQLite before app import, disables external AI calls and admin seeding, and checks the engine before tests run.

Applied migrations/001_backend_private.sql twice on disposable PostGIS 16 with seven placeholder tables and explicit grants to anon and authenticated. Both runs passed the migration's grant checks. All seven tables had RLS enabled and anon retained SELECT on an unrelated table. The later hosted read-only check confirmed RLS, backend access and no client grants. No hosted migration was necessary.

## Branch evidence

C = tests/test_contract.py. H = tests/test_hardening.py. Local verification used PostgreSQL 16.4 and PostGIS 3.4.3. Final local verification passed 21 PostgreSQL tests and 20 SQLite tests with one PostGIS-only skip. With all bonuses enabled, 300/300 orders delivered with zero API errors and dispatch p95 of 4.35 s. Refer to TEST_REPORT.md for failed attempts, measured values and reproduction commands. Azure verification of this revision remains gated on approval.

| Requirement | Implementation | Verification and result | Remaining work |
|---|---|---|---|
| Contract | app/main.py, schemas.py | C exercises evaluator flows. H test_docs checks required headers, webhook data and SSE content. Live OpenAPI paths present. | Check deployed branch after approval. |
| M1 JWT and roles | auth.py, main.py | C missing token, H test_auth_and_grounding, test_registration_and_admin, test_all_transitions pass for forged/expired JWT, owner, role, rider and stream checks. | Configure stable secrets and disable privileged eval after judging. |
| M1 validation | schemas.py, main.py | H invalid coordinates, negative and overprecision amounts, disabled evaluation pass. | Registration ignores a supplied privileged role and creates a customer. |
| M2 lifecycle | service.change_status, service.emit | H all transitions, payment gate, cancellation, repeated delivery and terminal GPS pass. | Refunds outside simulation. |
| M2 creation | service.create_order, db.Order | C eight parallel creates. H canonical decimal and conflict pass. | Old fingerprints may differ across upgrades. |
| M3 storage | db.py, main.location | H stale then fresh rider. Simulator moves 100 riders. | 1k to 10k rider rates calculated only. |
| M3 query | dispatch.PROBE_SQL, NEAREST_SQL | H test_spatial_plan verifies KNN and radius index use on 10k synthetic rows. C nearest and timeout pass. | Verified TLS and metadata on PostgreSQL 17.12, PostGIS 3.3.7 in extensions. Hosted query plan pending. |
| M4 durable queue | service.change_status, dispatch.process_one | C parallel drain, H test_worker_rollback pass. | Actual process kill and database outage drill pending. |
| M4 assignment | db.Actor, Offer, service.accept_offer | C 16 orders for 10 slots, triple acceptance. H expiry, offline, delivery and cancellation races pass. | No automatic reassignment of accepted orders. |
| M5 stream | main.track, scripts/smoke_tracking.py, azure_smoke.py | Local status, ETA, GPS and replay pass. Existing Azure build delivered initial snapshot, four heartbeats and cancellation. | Hosted movement and bulk fan-out pending. |
| M5 ETA | service.snapshot, planning.py | C pickup, H terminal privacy and batch sequence pass. | Distance model only. |
| M6 webhook | main.payment, process_payment, db.PaymentEvent | C signature, amount and replay. H missing, stale, malformed, byte mutation, unknown order and concurrent duplicates pass. | Judging secret only for mock payments. |
| M7 support | support.py | C assigned reason. H unauthorized, fabricated ID, injection and provider exception fallback pass. | Gemini mock tool, redaction and argument validation passed. Real GEMINI_API_KEY missing. |
| G1 races | scripts/isolated.py, tests | PostgreSQL suite passed with direct counter and offer checks. | Check PR CI for Python 3.13 results. |
| G2 simulator | scripts/simulate.py, isolated.py | 20/20, 200/200 and 300/300 delivered with zero invariant failures. | Local only. Direct HTTP mode lacks server-side expiry totals. |
| A route batching | planning.plan, compatible, service.snapshot | H test_batch, test_combined_nearest_and_expiry and test_reserved_route_survives_pickup_and_ping cover compatible pairs, detour admission, lock-safe expiry and GPS changes. | Disabled by default. Advisory stops, no navigation integration. |
| B surge | planning.due_job | H test_surge_priority_and_age passes on both engines. | Disabled by default. Single-zone workload and separate multi-zone regression. Multi-zone load pending. |
| C quotas | operations.check, main.py | H test_quota_and_diagnostics verifies 429 and retry header. Enabled during final HTTP benchmarks. | Per-process only. |
| Engineering | operations.py, db.py, Dockerfile, compose.yaml, .github/workflows | SQL health, readiness, admin metrics, syntax, dependencies and Compose validation. Baseline GitHub Actions succeeded. | New branch deployment and B1 profiling pending. |
| Hosted privacy | migrations/001_backend_private.sql, scripts/audit_grants.py | Local owner migration and anonymous denial passed. | Verified hosted TLS, RLS and role grants. All 14 client-role zero-row reads were denied. Zero client-readable direct dependent views and zero client-executable public security-definer routines. REST gateway itself untested. |
