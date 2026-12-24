# Tomato Live pre-submission audit

Audited on 24 December 2026 against the participant-supplied round-two backend statement and before-submission checklist. [Public competition rules](https://acciojob.com/aiopen/rules) provide the build window and submission instructions. The project-specific text supplied by the participant defines the contract below.

**One checklist item is unmet.** The repository is public and was created after unlock. Its existing commits span one day rather than five. The audit did not rewrite history.

## Checklist

| Item | Finding |
|---|---|
| Public, fresh repository | GitHub reported [public visibility](https://github.com/CODY-FSAIML/Tomato-delivery-system) and creation on 24 December at 15:20:18 IST, after the 21 December unlock. |
| Five days of commits | **Unmet.** All 16 pre-audit commits have author and committer dates of 24 December 2026 IST. See the history below. |
| No secrets | Gitleaks 8.30.1 reported no leaks in all 16 pre-audit commits. Scanning reduces risk but cannot prove absence of every credential. |
| Incognito link | A new headless Chrome incognito profile opened the [root](https://tomato-live-drh8f8f8e5bbgxdf.austriaeast-01.azurewebsites.net/) and rendered Swagger with 16 operations. Anonymous HTTP checks returned 307 to /docs and 200 for /docs, /openapi.json, /health and /ready. |
| Setup, example config, identities, status, AI disclosure | [README](README.md) and [.env.example](.env.example). The public hook creates new actors without publishing credentials. |
| Diagram, data and trade-offs | [ARCHITECTURE.md](ARCHITECTURE.md) documents the components, constraints, transaction boundaries, failure recovery and trade-offs. |
| Endpoints and tools | The named paths and methods are present. No literal function names are specified in the supplied M7 paragraph. See the distinction below. |

## Contract comparison

The live OpenAPI document was compared with [routes](app/main.py), [request schemas](app/schemas.py), [order serialization](app/service.py) and [support](app/support.py). The table uses the brief's colon notation. FastAPI renders the same path variables with braces. **Order** means a JSON object containing at least `id`, `status` and `total`. For endpoints where the brief only names the method and path, the additional fields below describe the implementation. The supplied text does not prescribe every success body, status code or error field.

| Required method and path | Request in this implementation | Response and comparison |
|---|---|---|
| POST /api/orders | Customer JWT, required Idempotency-Key, restaurant_id, total or priced items. Optional pickup and delivery points, with actor defaults when available. | Order. 201 on create, 200 on matching replay, 409 for changed payload. Required header and order fields present. |
| POST /api/orders/:id/status | Authorized actor JWT and status. | Updated order. State, payment, ownership and cancellation rules apply. |
| POST /api/riders/:id/location | Rider JWT and lat, lng. | rider_id, lat, lng, timestamp, online. Latest point replaces the prior location. |
| POST /api/riders/:id/offers/:offerId/accept | Rider JWT, both path IDs, no body required. | Assigned order. An already accepted offer replays without another capacity increment. |
| GET /api/orders/:id | Authorized JWT and path ID. | Order plus location, rider_location, rider_online, eta_minutes, eta_seconds, eta and eta_method. Batched routes can include route_stops. |
| GET /api/orders/:id/track | Authorized JWT, optional Last-Event-ID. | SSE text/event-stream. ID and JSON data frames include order fields. Snapshots include the latest movement and ETA. Durable historical events carry event_type. |
| GET /docs | Public browser request. | Swagger UI, with /openapi.json providing the schema. |
| POST /api/eval/actors | riders, restaurants, customers, near with lat and lng, rider_capacity. ENABLE_EVAL=true enables the hook. | Exact keys. riders array entries contain id, token, capacity. restaurants and customers entries contain id and token. |
| GET /api/riders/:id/offers | Rider JWT for that ID. | offers array with offer_id and order_id only for that rider's pending, unexpired offers. |
| POST /api/payments/webhook | id, type equal to payment.succeeded, data with order_id and amount. X-Signature has t and v1. Sign the ASCII Unix timestamp, period and exact raw bytes with HMAC-SHA256 and hex encode. | received, order_id, paid. Invalid signatures fail. A replay returns 409 without repeating the payment. The official judging fixture matches .env.example. |
| POST /api/support/ask | Authorized JWT, order_id and question. | answer, order_id, status, rider_location, delay_reason, eta_minutes, tool_calls and mode. The supplied M7 text requires grounded answers and operational delay classification. |

All required routes are present. The evaluator hook, offers and payment fields match the supplied explicit schemas. Additional fields on an order include customer_id, restaurant_id, rider_id, paid, payment_status, pickup, delivery, created_at, updated_at, ready_at and items. Response models are not exhaustive in generated OpenAPI. The audit also used serializers and tests rather than relying on Swagger alone.

### M7 tool names

The general checklist asks to retain required tool names. The supplied M7 statement specifies two questions, database-grounded tool use and a delay classification for operations. It does **not** supply a list of provider function names or require two provider calls.

- The provider sees one function, `get_order_context`, with an `intent` argument restricted to `where` or `late`. The server supplies the actor and order ID, checks ownership before the provider call and refreshes the authorized snapshot after a valid selection.
- The backend runs `classify_delay` on that snapshot and returns `delay_reason`. Both names appear in the response's `tool_calls` trace, which describes backend processing. It is not a raw provider transcript.
- `llm_tool_call` indicates model selection. `deterministic_tool` runs the grounded fallback. Both question forms passed a local fallback check. Earlier hosted tests observed model selection for both intents.

This satisfies the wording provided. An unpublished evaluator that requires a second provider declaration or different names would be an additional constraint. No tool was renamed.

## History and scan scope

The pre-audit clone was non-shallow. The remote advertised three branches and no tags. All three heads were fetched before scanning. Git recorded these milestones, in IST on 24 December 2026.

| Time | Commit | Recorded change |
|---|---|---|
| 15:42:15 | f57b572 | Initial backend |
| 17:29:56 | 9f5f43c | Azure workflow |
| 17:56:06–18:28:24 | a212c53 through c5c3c19 | Ten development commits on isolation, hardening, dispatch, provider support, tests and documentation |
| 18:35:12 | da88904 | Merge PR #1 |
| 18:49:33 and 18:58:10 | 723df78 and 703ef69 | Hosted verification and submission preparation |
| 19:02:00 | 73844a7 | Merge PR #2 |

The final audit commit follows this snapshot. Reproduce the historical listing and scan from a full clone with all remote branches fetched.

```bash
git fetch --all --tags
git log --all --reverse --format="%h %aI %cI %s"
gitleaks git --log-opts="--all --full-history -m" --redact=100 .
```

The scan covers reachable Git history. It cannot attest to deleted remote references, previously copied credentials or private platform settings. The public evaluation webhook value is a mock fixture. JWT signing and database password examples are placeholders. Never use these examples as production credentials.

## Test evidence and remaining scope

- The audit reran the SQLite suite with 20 passes and one spatial skip, then all 21 tests on disposable PostgreSQL 16.4 / PostGIS 3.4.3. Both emitted one Starlette/AnyIO deprecation warning.
- A separate check using temporary SQLite and disposable credentials verified the exact actor and offer entry fields, required order fields on acceptance, pickup, delivery and retrieval, and the two literal M7 questions. No hosted orders or external AI calls were made for this audit.
- Earlier [hosted results](TEST_REPORT.md) cover four synthetic orders. The 300-order run was local. Hosted scale, cloud resource use and keyed Supabase REST access remain unverified.
- The [organizer's public rules](https://acciojob.com/aiopen/rules) say to submit the repository, live link and three-line description by 26 December at 11:59 PM IST and keep the service available through 31 January. The [five-minute demo](SUBMISSION.md) is a rehearsal outline for the longer official walkthrough.
