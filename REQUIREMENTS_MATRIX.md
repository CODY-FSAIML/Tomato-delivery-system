# Submission readiness after merge da88904

**2026-12-24.** Four synthetic orders completed on Azure. All three bonuses were observed live. See [hosted evidence](TEST_REPORT.md#hosted-verification-on-2026-12-24) for timing, provider attribution and remaining checks. No cloud scale result is claimed.

[Project submission and five-minute demo](SUBMISSION.md) | [Verification scripts and monitoring](VERIFICATION.md)

## P0 verification

The four contract tests passed with an invalid inherited DATABASE_URL. tests/conftest.py forces temporary SQLite before app import, disables external AI calls and admin seeding, and checks the engine before tests run.

Applied migrations/001_backend_private.sql twice on disposable PostGIS 16 with seven placeholder tables and explicit grants to anon and authenticated. Both runs passed the migration's grant checks. All seven tables had RLS enabled and anon retained SELECT on an unrelated table. The later hosted read-only check confirmed RLS, backend access and no client grants. No hosted migration was necessary.

## Branch evidence

C = tests/test_contract.py. H = tests/test_hardening.py. Local verification used PostgreSQL 16.4 and PostGIS 3.4.3. Final local verification passed 21 PostgreSQL tests and 20 SQLite tests with one PostGIS-only skip. With all bonuses enabled, 300/300 orders delivered with zero API errors and dispatch p95 of 4.35 s. Refer to TEST_REPORT.md for failed attempts, measured values and reproduction commands. The hosted 300-order workload still requires explicit approval.

| Requirement | Implementation | Verification and result | Remaining work |
|---|---|---|---|
| Contract | app/main.py, schemas.py | C exercises evaluator flows. H test_docs checks required headers, webhook data and SSE content. Live OpenAPI paths present. | Azure health, readiness, docs and schema passed. |
| M1 JWT and roles | auth.py, main.py | C missing token, H test_auth_and_grounding, test_registration_and_admin, test_all_transitions pass for forged/expired JWT, owner, role, rider and stream checks. | Hosted login, wrong password, unauthenticated order, cross-customer stream and support checks passed. Disable eval after judging. |
| M1 validation | schemas.py, main.py | H invalid coordinates, negative and overprecision amounts, disabled evaluation pass. | Registration ignores a supplied privileged role and creates a customer. |
| M2 lifecycle | service.change_status, service.emit | H all transitions, payment gate, cancellation, repeated delivery and terminal GPS pass. | Four hosted deliveries passed. Refunds outside simulation. |
| M2 creation | service.create_order, db.Order | C eight parallel creates. H canonical decimal and conflict pass. | Azure replay returned 200 and changed payload 409. |
| M3 storage | db.py, main.location | H stale then fresh rider. Simulator moves 100 riders. | Hosted GPS movement passed. Larger rates calculated only. |
| M3 query | dispatch.PROBE_SQL, NEAREST_SQL | H test_spatial_plan verifies KNN and radius index use on 10k synthetic rows. C nearest and timeout pass. | Verified TLS and metadata on PostgreSQL 17.12, PostGIS 3.3.7 in extensions. Hosted query plan pending. |
| M4 durable queue | service.change_status, dispatch.process_one | C parallel drain, H test_worker_rollback pass. | Both hosted READY responses were unassigned before offers. Outage drill pending. |
| M4 assignment | db.Actor, Offer, service.accept_offer | C 16 orders for 10 slots, triple acceptance. H expiry, offline, delivery and cancellation races pass. | Azure nearest rider got both offers and duplicate acceptance passed. No automatic reassignment after acceptance. |
| M5 stream | main.track, scripts/smoke_tracking.py, azure_smoke.py | Local status, ETA, GPS and replay pass. Existing Azure build delivered initial snapshot, four heartbeats and cancellation. | Azure movement passed. Bulk fan-out pending. |
| M5 ETA | service.snapshot, planning.py | C pickup, H terminal privacy and batch sequence pass. | Hosted ETA changed 13 to 12 to 1 to 0 minutes. Distance estimate. |
| M6 webhook | main.payment, process_payment, db.PaymentEvent | C signature, amount and replay. H missing, stale, malformed, byte mutation, unknown order and concurrent duplicates pass. | Azure modified body 401, valid 200, replay 409, unpaid acceptance 409. |
| M7 support | support.py | C assigned reason. H unauthorized, fabricated ID, injection and provider exception fallback pass. | Azure llm_tool_call twice. Direct Gemini 3.5 Flash-Lite passed both intents. Local 2.5 generation failed. Operator confirmed AI_PROVIDER=gemini and AI_MODEL=gemini-3.1-flash-lite. Per-call model ID is not returned. |
| G1 races | scripts/isolated.py, tests | PostgreSQL suite passed with direct counter and offer checks. | Merge CI passed. Hosted parallel acceptance passed. |
| G2 simulator | scripts/simulate.py, isolated.py | 20/20, 200/200 and 300/300 delivered with zero invariant failures. | Hosted workload pending separate approval. [Monitoring plan](VERIFICATION.md) includes SQL expiry checks. |
| A route batching | planning.plan, compatible, service.snapshot | H test_batch, test_combined_nearest_and_expiry and test_reserved_route_survives_pickup_and_ping cover compatible pairs, detour admission, lock-safe expiry and GPS changes. | Azure showed two pickups and two drops for one rider. Advisory stops. |
| B surge | planning.due_job | H test_surge_priority_and_age passes on both engines. | Azure higher-pressure job received its offer 461 ms earlier. Both zone aggregates executed twice. |
| C quotas | operations.check, main.py | H test_quota_and_diagnostics verifies 429 and retry header. Enabled during final HTTP benchmarks. | Azure request 31 returned 429 with Retry-After 42. Per-process only. |
| Engineering | operations.py, db.py, Dockerfile, compose.yaml, .github/workflows | SQL health, readiness, admin metrics, syntax, dependencies and Compose validation. Baseline GitHub Actions succeeded. | Merge deployment and contract workflows passed. B1 profiling pending. |
| Hosted privacy | migrations/001_backend_private.sql, scripts/audit_grants.py | Local owner migration and anonymous denial passed. | Verified hosted TLS, RLS and role grants. All 14 client-role zero-row reads were denied. Zero client-readable direct dependent views and zero client-executable public security-definer routines. Seven unauthenticated REST checks returned 401. Keyed REST with publishable key and Supabase Auth end-user session remains unverified. |
