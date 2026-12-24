# Evaluator walkthrough

## Demonstration

1. Open /docs, show /health and /ready, then run `python scripts/isolated.py sse`. It creates a fresh local database, signs a payment, watches status history, moves a rider, checks ETA and replays the first event after reconnecting.
2. Follow the README actor example in a dedicated evaluation environment. Send the same order twice with one key and then change the amount. Expect 201, 200 and 409. Try ACCEPTED before payment, then send the signed body and repeat it. Expect 409, 200 and 409.
3. Open the customer stream. Mark ACCEPTED and READY, poll offers, accept as the correct rider and repeat acceptance. Move the rider, pick up, and deliver. Check that the terminal snapshot has no location. Attempt tracking with another customer and expect 403.
4. Ask support why the order is late. Show the observed reason, grounded status and absence of an unsupported lateness claim.
5. Show TEST_REPORT.md and run `python scripts/isolated.py` to inspect the actual PostGIS plans and race tests. Use `python scripts/isolated.py 300 100 120` for the longer workload. No cloud credentials are needed.

## Engineering questions

**How do two workers avoid assigning the same order?** A job is claimed with SKIP LOCKED. Order locks serialize acceptance, cancellation and expiration. Partial unique indexes prevent two pending offers or two accepted offers for one order. The rider field and event change in the same commit.

**What if acceptance is late?** The service checks the deadline after locking the rider. A stale pending offer returns 409. The worker releases its reservation and prefers an untried rider. Repeating an already successful acceptance returns the order without incrementing capacity.

**How do pings scale?** One indexed UPSERT per rider every five seconds gives riders divided by five writes per second. At 10,000 riders that is 2,000 writes/s, a calculation requiring further benchmarking. Only the latest row is retained.

**How is capacity enforced?** A worker increments reserved under the rider lock. Acceptance transfers one reserved unit to active. Cancellation or delivery releases only the applicable counter. A database check rejects negative counts or sums above capacity.

**What if the worker crashes?** Uncommitted locks and counter changes roll back. The due job or committed offer deadline survives. A replacement worker resumes polling. The rollback test injects an insert failure before commit.

**Why asynchronous dispatch?** READY commits the status, event and job together. Search and timeout retries happen independently, keeping rider availability off the HTTP critical path.

**How does tracking resume?** Reconnect with a bearer token and Last-Event-ID. The server replays later durable events, then emits a fresh snapshot. A missed GPS sample is replaced by the latest location. The client should tolerate repeats.

**How do you prevent payment replay?** Verify the raw signed bytes and timestamp before parsing. Lock the order and insert a unique provider event in the same transaction as payment and the event log. Duplicate IDs or payments return 409.

**Can AI invent an assignment?** The model selects only an allowed intent. The server owns the order ID, authorization, factual lookup, classification and response template. On provider failure the deterministic path uses the same data.

**How does batching work?** Enumerate legal pickup and drop sequences for two orders. Reject routes exceeding either order's extra distance or delay budget. Choose the shortest remaining route and estimate arrival per drop. The planner is optional and advisory.

**What changes at 50,000 daily orders?** Average demand is about 0.58 orders/s. Size for peak arrival rates and rider count. Monitor pool waits, WAL, spatial index churn, due queue age, hot riders and SSE polling. Add shared stream fan-out, bounded retention and measured worker scaling before claiming production capacity. The benchmark uses one-second simulated journeys.

## Thirteen-step demonstration on an isolated evaluation service

1. Create actors including two riders with capacity two. Create an order and repeat the key to show the same ID.
2. Show unpaid rejection followed by a valid signed payment and rejected replay.
3. Have the owning restaurant accept. Set two different rider distances from the restaurant before READY.
4. Mark READY and show that the request returns without waiting for rider acceptance.
5. Compare both offer lists and show the nearest eligible rider received the offer.
6. Accept as the nearest eligible rider and repeat the call to show idempotence.
7. Open the authorized customer stream and send a rider ping.
8. Pick up, move toward the drop and compare the location and ETA frames.
9. Deliver, show zero ETA and verify location disappears.
10. Ask both support questions. Check mode and compare answers against the order. Only claim Gemini when the configured provider is gemini and mode is llm_tool_call.
11. With BATCH_ROUTES=true create two compatible orders together, accept both and inspect route_stops. Compare with test_batch for a rejected detour.
12. With SURGE=true compare two zones and an aged job using test_surge_priority_and_age. A single-zone workload cannot establish cross-zone priority.
13. With RATE_LIMIT=true show a 429 and Retry-After using test_quota_and_diagnostics. Keep quota tests off shared production actors.

Run `python -m pytest -q -k "batch or surge or quota or combined or reserved_route or gemini"` locally. The Gemini test uses a mock. The real provider check is a separate command in the README.
