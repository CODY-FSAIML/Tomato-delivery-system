# Tomato Live

Tomato Live is a FastAPI backend for food delivery. A restaurant marks a paid order ready, and a durable PostgreSQL queue offers it to the nearest eligible rider. PostGIS handles proximity searches. Row locks, reservation counters and unique constraints protect rider capacity and prevent duplicate assignment. Customers follow movement and estimated arrival over SSE. Gemini can select a support tool, while the backend supplies the authorized order facts. Optional two-order routing, zone-based dispatch priority and rate limiting are enabled on the hosted service as observed in the small verification run.

## Three-line submission summary

Tomato Live validates signed payments and dispatches ready orders asynchronously to nearby eligible riders.<br>
PostgreSQL locks and reservations protect capacity while SSE streams rider movement and updated arrival estimates.<br>
Gemini-assisted order support, route batching, surge priority and rate limits were exercised in small hosted checks.

## Links

- [Source repository](https://github.com/CODY-FSAIML/Tomato-delivery-system)
- [Deployed backend](https://tomato-live-drh8f8f8e5bbgxdf.austriaeast-01.azurewebsites.net)
- [Interactive API documentation](https://tomato-live-drh8f8f8e5bbgxdf.austriaeast-01.azurewebsites.net/docs)
- [OpenAPI schema](https://tomato-live-drh8f8f8e5bbgxdf.austriaeast-01.azurewebsites.net/openapi.json)
- [Test evidence](TEST_REPORT.md) and [verification matrix](REQUIREMENTS_MATRIX.md)

**Measured scope.** Four synthetic orders completed on Azure. A separate local PostgreSQL run delivered 300/300 with all bonuses enabled and 4.35 s p95 from READY to acceptance. The local run used one-second simulated deliveries. Hosted throughput at that scale is unknown.

## Five-minute technical demonstration

Open Swagger, the hosted observations in TEST_REPORT.md and the dispatch diagram in ARCHITECTURE.md beforehand. Use the recorded evidence for the walkthrough. No new production writes or model calls are needed.

| Time | Show and explain |
|---|---|
| 0:00–0:30 | Open /health, /ready and Swagger. Introduce the customer, restaurant, rider and payment provider. |
| 0:30–1:15 | Show the order request and Idempotency-Key. Explain the same-ID replay, changed-body 409, unpaid rejection, signed payment and replay protection. |
| 1:15–2:05 | Trace ACCEPTED and READY. The job commits with READY. Show the two unassigned responses, two offers to the nearest rider and zero to the farther rider. Explain the 30-second deadline and the conversion of a reservation into an active assignment. |
| 2:05–2:55 | Show the customer SSE evidence. Follow pickup, movement, ETA from 13 to 12 to 1 minute, delivery at zero and removal of live coordinates. Explain that ETA uses distance and speed. |
| 2:55–3:35 | Compare the unpaid and assigned support answers. Point to llm_tool_call, the authorization check, keyword-only provider input and deterministic fallback. Azure settings are operator-confirmed. The response omits the model ID. |
| 3:35–4:25 | Show the two pickups and two drops, the 461 ms earlier offer in the higher-pressure zone and the 429 with Retry-After on request 31. Explain that these are separate functional checks. |
| 4:25–5:00 | Close with the SQL reconciliation, 21 PostgreSQL tests and 300-order local result. Separate these from the four hosted orders. Mention the outstanding keyed REST and cloud load checks. |

For an authorized repeat of the small checks, see [verification and monitoring](VERIFICATION.md).
