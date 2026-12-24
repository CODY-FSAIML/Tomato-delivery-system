# Tomato Live architecture

The API, worker and tracking gateway share one database. In Azure one Uvicorn process starts a worker thread. Compose runs a separate worker against the same database. The README contains the component diagram.

## Persistence and transitions

| Table | Purpose and constraints |
|---|---|
| actors | Role, credentials, optional coordinates, capacity and counters. A check requires nonnegative counts and active + reserved <= capacity. |
| rider_locations | One row per rider. Timestamp-guarded UPSERT and geography GiST index. |
| orders | Numeric(14,2) amount, immutable pickup and drop-off, customer and restaurant, nullable rider. Unique customer and idempotency key. |
| dispatch_jobs | One row per order, indexed due time. |
| offers | History with creation and expiry times. Separate partial unique indexes for PENDING and ACCEPTED per order. |
| payment_events | Provider event ID primary key. |
| order_events | Monotonic integer ID, order ID and historical JSON. No movement history. |

Customer creation locks the customer and compares a SHA-256 digest over validated fields with sorted JSON keys and fixed two-decimal monetary strings. The original unique constraint remains the final guard. New fingerprints can differ from pre-upgrade digests for equivalent monetary representations. Replaying a key returns the current representation of the original order.

PLACED requires a verified payment before the owning restaurant can move it to ACCEPTED, then READY. Only the assigned rider may mark PICKED_UP, then DELIVERED. The owner customer can cancel before READY. Restaurant or admin can cancel through READY. Terminal orders cannot transition. Cancellation releases either the reservation or active assignment. Delivery releases one active assignment. Historical rider identity remains on the record but terminal snapshots omit location.

## Dispatch and recovery

```mermaid
sequenceDiagram
    participant R as Restaurant
    participant A as API
    participant D as PostgreSQL
    participant W as Worker
    participant B as Rider
    R->>A: READY
    A->>D: Commit state, event and due job
    A-->>R: Order response
    W->>D: Claim due job, lock order and available rider
    W->>D: Commit reservation, pending offer and deadline
    B->>A: Poll offers and accept
    A->>D: Lock order, refresh offer, lock rider
    A->>D: Check deadline, convert reservation, emit event
    A-->>B: Assigned order
    W->>D: Remove completed job at next due time
```

The commit makes work visible. Worker scheduling can overlap transmission of the response. No dispatch call runs in the request.

1. Workers use FOR UPDATE SKIP LOCKED on due jobs, then lock the order. HTTP writers start at the order and never lock an existing job. READY inserts a new job. Acceptance initially reads the offer only to locate the order and refreshes it under the order lock.
2. All reservation and assignment changes acquire rider locks after the order. A worker expiring an offer may already hold the old rider lock. Candidate acquisition skips locked riders, avoiding cyclic waits for the next rider. The worker checks capacity, freshness and distance again. A nearby locked rider may be skipped. Location writes use a separate row, so eligibility reflects the last observed sample.
3. Untried riders have priority, then previous riders after one offer TTL of cooldown. Pending reservations expire in the worker transaction. Acceptance rechecks expiry after waiting. A repeat of the winning acceptance returns the order without mutating counters. Cancellation and delivery serialize on that order and reject repeated transitions.
4. A crash before commit rolls back all changes. After commit, the deadline survives. Empty searches retry after 2 seconds by default, increasing every 30 seconds to 8 seconds. Workers retry failed transactions after 500 ms. PostgreSQL lock and statement timeouts limit waits. A repeatedly malformed job still needs operator investigation. Inspect due backlog and worker failures.
5. The 60-second online threshold applies to offers and acceptance. An offline pending rider cannot accept until fresh again and before expiry. Accepted orders remain assigned even before pickup. Safe automatic revocation would require fencing the previous rider's pickup authorization. A restaurant can cancel before pickup. Never automatically send another rider after pickup.

## Throughput and tracking

The first PostgreSQL lookup uses geography KNN for a fresh rider. The fallback uses ST_DWithin and distance order with available capacity. SQLite uses a bounding box and Haversine. Both require a final radius check under the rider lock.

| Riders | Calculated writes/s at 5 s intervals |
|---:|---:|
|100|20|
|1,000|200|
|5,000|1,000|
|10,000|2,000|

These are offered rates. Index maintenance, WAL volume, pool waits and network latency need measurement at each size. Keep only the latest heartbeat and monitor vacuum. At 50,000 orders/day the average is 0.58 orders/s. Meal peaks, rider polling and SSE reads can dominate. Scale worker consumers against the same locks, keep total process pool limits within the database allocation, and benchmark write and read contention separately. Replace per-stream polling with shared notifications and durable replay at higher fan-out. Archive terminal events and offers under a defined retention policy.

Tracking authorizes the initial snapshot, reads later changes in short transactions and sleeps outside the pool. Durable events replay in pages of 100 by Last-Event-ID, followed by a current snapshot. GPS is latest-value only. Heartbeats occur after 15 idle seconds. Token expiry ends the stream. Reconnect with refreshed credentials. ETA is estimated kilometers times 1.25 divided by configured km/h, rounded to minutes. It includes the pickup leg until collection. Stale locations suppress ETA. No traffic or promised arrival time is inferred.

## Support and optional features

The authorized get_order_context tool reads status, GPS, ETA and the last unassigned offer. classify_delay maps observed facts to reason codes. An optional model can select where or late only. Server code renders the response. Authorization precedes the provider call. Provider failure falls back to the retrieved facts. Gemini receives only a deduplicated list of allowed intent keywords. No raw question, order ID, token, GPS or customer fields are included. The Gemini REST request forces one get_order_context function. The server rejects extra arguments, reauthorizes the original order and ignores provider prose. OPENAI_API_KEY remains supported for legacy deployments.

- BATCH_ROUTES enumerates at most 24 permutations for two orders, forbids drop before pickup, skips completed pickups and picks the shortest feasible path. Each drop's extra distance versus solo travel must satisfy both MAX_DETOUR_KM and MAX_DELAY_MIN. Pending offers count during planning. Each order's ETA uses its own arrival distance. Stop types are advisory, with no other customer's coordinates exposed. Detour and delay thresholds apply at reservation time. Live movement can later exceed these estimates. An issued offer remains valid until expiry if the rider remains eligible. ETA recomputes the shortest remaining legal route even after a deviation.
- SURGE examines the first 16 due jobs in 0.02-degree cells. Score is unassigned READY demand divided by demand + fresh free slots + 1. Subtract up to SURGE_WINDOW seconds from due time for ranking. Once the oldest job has waited that window, normal due order wins. The rider search and price are unchanged. A single-zone window keeps ordinary due order without extra scoring queries. Zone aggregates add queries and require benchmarking before enabling at scale.
- RATE_LIMIT uses a guarded 20,000-entry per-process minute cache. Auth and evaluation use client address, protected operations use actor identity. Default per-minute quotas are 30 registrations, 60 logins, 30 evaluation calls, 120 creations, 120 pings, 300 offer polls and 30 support calls. A 429 includes Retry-After. Restarts, eviction and multiple processes weaken global enforcement. Configure trusted proxy addresses carefully.
