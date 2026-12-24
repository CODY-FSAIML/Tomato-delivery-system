# Verification and monitoring runbook

These are operator commands. No script in this guide changes Azure configuration. Use the project virtual environment and run from the repository root. Keep credentials in the process environment or a private secret store. Never attach raw environment dumps, authorization headers, tokens or customer records to a submission.

## Reproduce the small checks

The two HTTP checks below **create persistent evaluation data**. Run only against an approved, isolated evaluation service. Set EVAL_URL to its HTTPS base URL, or use a local loopback service. Supply its mock WEBHOOK_SECRET through the process environment. Enable the worker, evaluation hooks and three bonus flags. Use a single API process for the quota test. Avoid other test traffic and wait for earlier riders to go offline before repeating.

```powershell
python scripts/live_check.py --url $env:EVAL_URL --confirm-eval-writes
python scripts/zone_check.py --url $env:EVAL_URL --confirm-eval-writes
```

The first creates a login, synthetic actors and two mock-paid orders, calls support twice and checks assignment, SSE movement, batching, delivery and quota responses. A configured provider may bill these two support calls. The quota probe stops at the first 429 or after 61 missing-order requests to allow for one server window rollover. These requests stop before provider selection. The second creates two orders across separate zones. Compare scripts/pressure.sql before and immediately after the zone check. It uses a five-minute window and requires pg_stat_statements already enabled. A cross-zone comparison needs both jobs due together. Delivery alone does not demonstrate surge priority.

- `python scripts/provider_probe.py --confirm-provider-call` makes one potentially billable Google request using GEMINI_API_KEY and AI_MODEL in the process. It prints an intent or error class and HTTP status only. The separate scripts/check_model.py checks both intents on synthetic orders. Neither script identifies the model used by a historical Azure request.
- `python scripts/rest_probe.py --project-ref $env:SUPABASE_PROJECT_REF` requests zero rows from each table with no API key and expects 401. It does not test authenticated REST.
- `python scripts/audit_grants.py` uses the Supabase session pooler in DATABASE_URL and a trusted CA specified by SUPABASE_CA_FILE. It inspects metadata and attempts zero-row reads using both client database roles in a read-only transaction.

For a complete REST check, use an approved Supabase publishable key and a dedicated nonprivileged Supabase Auth user. Confirm the user session first. Repeat the zero-row table requests with the publishable key alone, then with the key and that user's access token. Check for permission denial on every table. A 401 for a missing or invalid key proves only gateway rejection. An empty successful response alone cannot prove access denial. Never substitute a FastAPI JWT, admin credential or service-role key.

## Hosted workload awaiting separate approval

**Do not run until the owner explicitly approves the target, time window and 300-order workload.** Use a dedicated database or a deployment isolated from other riders and orders. New actors alone cannot isolate dispatch. Do not reuse a production payment provider. Confirm readiness, the small checks, monitoring access, available connection headroom and the mock webhook secret before starting. Avoid competing tests.

Set APPROVED_HOSTED_URL in the shell only after approval. The command below creates 300 orders with 100 riders, five restaurants, 50 customers, capacity two and a 120-second arrival window. The simulator uses a one-second simulated delivery interval. Setup, draining and final reads add time.

```powershell
if (-not $env:APPROVED_HOSTED_URL -or -not $env:WEBHOOK_SECRET) { throw 'Missing approved target or evaluation secret' }
$start = (Get-Date).ToUniversalTime()
python scripts/simulate.py --url $env:APPROVED_HOSTED_URL --orders 300 --riders 100 --spread-seconds 120 --capacity 2 --concurrency 24 --delivery-seconds 1 --drain-seconds 90 --seed 42
$exitCode = $LASTEXITCODE
$end = (Get-Date).ToUniversalTime()
$start.ToString('o')
$end.ToString('o')
if ($exitCode -ne 0) { throw 'Simulator failed. Preserve the report and inspect the cause before retrying.' }
```

## Monitoring checklist

Use existing read-only portal charts and SQL access. Do not provision monitoring resources or change tiers. Set a common UTC window from five minutes before launch through five minutes after drain. Capture a baseline, test window and recovery. The monitoring plan is prepared here. No Azure charts, alerts or dashboards were changed.

| Scope | Capture |
|---|---|
| Azure portal → App Service plan → Monitoring → Metrics | One-minute average CPU Percentage and Memory Percentage. These cover the whole plan, including other apps. |
| Azure portal → App Service → Monitoring → Metrics | One-minute totals for Requests, HTTP 5xx and CPU Time. Record average Memory Working Set and Response Time. Keep separate charts for different units. |
| Supabase → database and pooler reports | Track database connections, pooler client and server connections, and utilization against the actual project limits. The application defaults to five pooled connections plus one overflow per process. |
| Supabase SQL editor | Run [db_evidence.sql](scripts/db_evidence.sql) against the isolated database before and after the run. During the run sample the first connection and queue queries every 15 seconds. SQL client counts exclude the monitoring session and do not measure pooler clients. Compare baseline and final totals. |
| API and simulator | With existing admin access, sample GET /api/admin/metrics for due jobs, free capacity, workers and database failures. Save simulator request and READY-to-acceptance p50/p95/p99 separately from Azure averages. SSE percentiles cover only three sampled streams. HTTP-only runs require SQL for expiry counts. |

Stop the generator if real traffic is affected, the target is wrong, database connections approach exhaustion, errors persist or assignment invariants fail. Existing jobs may still drain. Preserve records and review sanitized evidence before considering another run. Never reset shared data. Report dropped or incomplete orders, API errors, peak observed rider load, duplicate assignments, expired offers and the final SQL reconciliation. Include the measurement window and deployment revision.

Metric references are [Microsoft.Web/serverfarms](https://learn.microsoft.com/en-us/azure/azure-monitor/reference/supported-metrics/microsoft-web-serverfarms-metrics) and [Microsoft.Web/sites](https://learn.microsoft.com/en-us/azure/azure-monitor/reference/supported-metrics/microsoft-web-sites-metrics).
