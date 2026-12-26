# Architecture and baseline audit

Remote main at branch creation was fd0afd837a4018184de2e0f1108c31a63a44fec5. The clean docs/final-compliance checkout had the same tree. Local main stayed at f57b572163792348fa0ab8ea3203871247e5a90f. The GitHub push workflow reports a successful Azure deployment at the remote SHA. The running revision has no independent attestation. Azure's public OpenAPI matched the local schema.

```mermaid
flowchart LR
  Landing -->|lazy import| Workspace
  Workspace -->|typed fetch| FastAPI
  Workspace -->|start and simulated checkout| LoopbackFixture
  LoopbackFixture -->|in-process HTTP| FastAPI
  FastAPI -->|order and job transaction| DB
  Worker -->|reserve, expire, retry| DB
  DB -->|snapshot and events| FastAPI
  FastAPI -->|authenticated stream| Workspace
```

React owns the active role, one order and its associated actors in memory. TanStack Query polls pending offers for two riders only while unassigned and READY, and probes health in Engineering. Motion respects reduced motion. Leaflet and Recharts load on demand. Workspace shares one customer-authorized stream across the role tabs of a single evaluator. The tabs are views in a trusted local session. Each mutation uses the actor required by the service.

FastAPI verifies JWT issuer, expiry, actor and ownership. SQLAlchemy writes orders and jobs atomically. PostGIS selects nearby eligible riders. Row locks, partial unique indexes and capacity checks protect assignments. The local browser harness uses the existing SQLite path. Separate PostGIS tests exercise production engine semantics. Service snapshots and persisted events differ, so only snapshots update current GPS and ETA.

No public catalog, order history query, exact offer deadline, rider load query, admin dashboard or guaranteed Gemini availability. The sample catalog maps three fictional kitchens to evaluation identities. No production identity provisioning, multi-user hardening or real checkout is included. See the security and deployment reviews before release.
