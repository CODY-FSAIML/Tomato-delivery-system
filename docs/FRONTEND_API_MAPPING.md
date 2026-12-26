# Contract map

The public /openapi.json and app.main.app.openapi() compared equal as JSON (16 paths). Response models are sparse in OpenAPI. The client checks the subset consumed from main.py, service.py and support.py with Zod.

| Operation | Caller and data | Result used |
|---|---|---|
| POST /api/eval/actors | Local fixture only, near, customers 1, restaurants 3, riders 2 | Per-role id, token, optional capacity |
| POST /api/orders | Customer bearer, Idempotency-Key, restaurant_id, items with name/price/quantity, delivery, total | 201 or replay 200, order id, paid, status, pickup, delivery, items, total, restaurant_id, rider_id |
| GET /api/orders/{id} | Owning customer | Snapshot including rider_location, rider_online, eta_minutes and optional route_stops |
| POST /api/orders/{id}/status | Restaurant ACCEPTED after payment then READY. Assigned rider PICKED_UP then DELIVERED. Customer cancels PLACED or ACCEPTED, restaurant through READY | Updated order or conflict |
| POST /api/payments/webhook | Local Python process only, X-Signature over timestamp and raw payment.succeeded event | paid, replay or amount error |
| POST /api/riders/{id}/location | Matching rider bearer, lat and lng | timestamp, online, coordinates |
| GET /api/riders/{id}/offers | Matching rider bearer | offers containing offer_id and order_id only |
| POST /api/riders/{id}/offers/{offerId}/accept | Matching rider bearer | Order or server conflict |
| GET /api/orders/{id}/track | Customer fetch bearer with Last-Event-ID on reconnect | SSE id, data, comment heartbeats. Historical order_update frames precede snapshots that may reuse the same ID |
| POST /api/support/ask | Customer, order_id and question | answer and mode |
| GET /health and /ready | Public | status |

The remaining four paths cover register, login, admin actor provisioning and admin metrics. The frontend never calls them. POST /_local/start and POST /_local/{order UUID} exist solely in frontend/local.py. They are absent from the deployed API. Vite does not supply them.

## Stage 1 support routing

The browser answers receipt, total, assignment and payment questions using a fresh authorized GET for the active order. It checks the returned order ID. Delivery and delay questions use POST /api/support/ask, verifying order_id, answer and mode. Engineering shows order_snapshot, deterministic_tool or llm_tool_call. Neither raw chat text nor JWTs are copied into that source list. Chat history stays in memory for the tab and is limited to 25 turns. Each question stands alone. No model configuration changes.
