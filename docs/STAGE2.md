# Stage 2 · infrastructure verification and safe preparation

26 December 2026 · feature/frontend · application revision d4551ccbbf375ee26940a4615700ec35a6b3a1a3

**HOLD at the Stage 3 approval gate.** No merge, dispatch, deployment, remote configuration change, commercial resource creation, production database request or hosted load test. The only request to the live application was a public schema read. Test fixtures are outside the release allowlist. Stage 2 work stays local.

## Cost and capacity

The owner reports a student subscription and free plan. GitHub targets tomato-live and the public hostname indicates Austria East. No Azure management connector, CLI, PowerShell account context or authenticated control-plane access was available. Subscription ID, offer, active plan/SKU, instance count, startup command, exact revision, quotas consumed, CPU/RAM headroom, filesystem space, credit balance, expiration and actual charges are **unverified**. Student status does not identify an App Service SKU.

| If the plan is Free F1 | Published limit | Relevance |
|---|---|---|
| CPU | 3 minutes per 5 minutes, 60 minutes/day | The existing worker, API, asset serving and builds compete for capacity |
| Memory | 1,024 MB per plan, measured over an hour | No actual high-water mark available. Do not add a process per public visitor |
| Storage | 1 GB | Optimized web files alone add 2,737,898 bytes. Build workspace, dependencies, deployments and logs also require space |
| Outbound data | 165 MB/day | Shared traffic budget for this app, including existing API and SSE |
| Staging slots | None on Free | Do not upgrade or create a slot for this plan |

[Microsoft limits](https://learn.microsoft.com/en-us/azure/azure-resource-manager/management/azure-subscription-service-limits) and [quota behavior](https://learn.microsoft.com/en-us/azure/app-service/web-sites-monitor). CPU or bandwidth exhaustion can stop the app with HTTP 403 until reset. With Always On off, [idle unloading](https://learn.microsoft.com/en-us/azure/app-service/configure-common) also matters for an embedded worker.

Chrome on local Uvicorn measured approximately 693,210 bytes of transferSize on an initial cold landing load at both 390×900 and 1440×900. At that size, 165 decimal MB is about 238 cold loads before any existing traffic. Twenty such visits add about 13.9 MB. Neither number is a safe visitor limit. Cache, compression, scrolling, additional routes, bot traffic and Azure metering differ. Budget from remaining quota after existing peak use and reserve a safety margin. A free quota breach can affect all users of the existing backend.

**₹0 extra monthly spend is plausible for a small read-only preview, not verified.** Static hosting needs no separate Node runtime. No spend is authorized for a new service, premium feature, slot or model tier. Keep the existing plan and spending limit. Exclude hosted writes, new logging ingestion, paid upgrades and external paid services. Do not rely on temporary credits for recurring costs. The [standard student offer](https://azure.microsoft.com/en-gb/pricing/offers/ms-azr-0170p) advertises USD 100 over 12 months. It does not establish this account's balance or renewal. See [student credit guidance](https://learn.microsoft.com/en-us/azure/cost-management-billing/manage/azurestudents-subscription-disabled).

## Actual local checks

| Check | Stage 2 |
|---|---|
| Backend SQLite | 20 passed, 1 spatial skip in 9.01 s |
| Disposable PostgreSQL 16.4 / PostGIS 3.4.3 | 21 passed in 21.18 s, anonymous reads denied |
| Regression comparison | Original counts matched on this run, including existing auth/ownership, duplicate orders, signature and replay, concurrent capacity, expiry, stale location, rollback, batch and surge coverage. Existing AnyIO deprecation remains. Stage 1's intermittent failures did not recur |
| OpenAPI | Public /openapi.json returned 200 with all 16 paths and JSON equal to source. Previous artifact, current checkout and staged app matched SHA-256 8d6061796e8b86fd900f8ec1223208bd98162cc6cec252366f5810a1adc295bd for sorted JSON on this host |
| UI | ESLint, TypeScript/Vite production build, 19/19 Vitest and 6/6 Playwright in 59.5 s |
| Lifecycle | Real local order, signed simulated payment, acceptance, ready, worker dispatch, rider acceptance, pickup, GPS, support and delivery at 390 and 1440. Six-width responsive checks, axe checks, payment scope and reconnect tests passed |
| Packaging | Ran the workflow staging commands in a disposable copy. 65 files, 2,791,666 bytes including 52 web files. Runtime and web bytes matched source/build, selected credential markers absent. The release check ran before any server-generated caches. The public preview issued no writes at both widths |
| Streaming | Existing isolated PostGIS SSE smoke passed. Packaged local stream sent text/event-stream, no-cache/no-transform, X-Accel-Buffering no, and heartbeat at 15.22 s. Client timeout 35 s with authenticated cursor replay. Cloud proxy buffering, idle behavior and reconnect remain unverified |

Windows, Python 3.11, installed Chrome and existing frontend dependencies. Isolated browser runner used port 4193 and a test build with that loopback origin. The packaged preview test used the unchanged hosted build. The actual application on 4180 was left running. No real payments. [Linux Python startup](https://learn.microsoft.com/en-us/azure/app-service/configure-language-python) must resolve root requirements.txt, the existing FastAPI import app.main:app and working ASGI startup. Check Python 3.13 compatibility, build automation and current command privately. [App Service timeouts](https://learn.microsoft.com/en-us/troubleshoot/azure/app-service/web-request-times-out-app-service) make a cloud streaming test necessary before a public interactive release.

## Gemini evidence

The owner confirmed AI Studio Free tier with billing disabled. Local provider gemini and model gemini-3.1-flash-lite were selected. Metadata GET returned 200 and supported generateContent. Six real generateContent requests returned 200 with validated tool calls in llm_tool_call mode. Synthetic SQLite order only, 3 × Chicken & naan at ₹299, ₹897 total, PLACED, unpaid, no ETA. The configured filter sent only tracking keywords and the fixed tool schema. No raw order, JWT, price, item name or customer identifier was sent in the prompt.

| Direct support question | Observed Gemini selection | Interpretation |
|---|---|---|
| Where is my order? | where | Grounded PLACED and payment pending |
| Why is delivery late? | late | Included the caveat about no promised delivery time |
| what did i ordered | where | No receipt in backend answer |
| How many portions? | where | No quantity in backend answer |
| What is the total price? | where | No price in backend answer |
| Did I pay? | where | Payment pending from backend state |

Gemini selects an intent. The server writes the answer. This test demonstrates the two-intent boundary. The frontend separately uses authorized order snapshots for receipt, quantity, price, payment and assignment. Browser tests verified ₹897, the three portions, the change from pending to paid and no assigned rider. A different customer received 403 before a provider call. Forced provider timeout and missing key each produced deterministic_tool. The normal disposable runner still disables provider access. Azure provider settings and billing dashboard were not inspected. [Gemini billing](https://ai.google.dev/gemini-api/docs/billing).

## Hosted demo security decision

**Disabled.** frontend/tests/session_lab.py and check_sessions.py are an isolated design experiment. There is no HTTP listener, production route, database migration, frontend connection or general-purpose signer. Each one-use admission gets a fresh process, SQLite file, actor set, JWT domain and signing key. Admission is capped at two concurrent sessions and two starts per ten minutes per controller. Each session permits 20 operations/minute, one order, a fixed server-owned dish, integer quantity 1–5 and default 15-minute expiry. A serialized payment operation accepts no payload, re-reads the bound order using the customer JWT, checks customer, kitchen, order ID, status, price and payment state, and sends a stable signed event only to the in-process existing webhook.

Tests passed for invalid/reused invitations, cap and rate limits, missing or foreign handles, both directions of order isolation, invalid quantities, client price injection, order replay, changed quantity, payment parameter injection, concurrent payment (one 200 and one 409), replay rejection, second order remaining unpaid, revocation, shortened expiry and worker shutdown. Run from the repo root with the development Python environment using `python -B frontend/tests/check_sessions.py`.

These are single-controller tests. They do not establish hosted tenant security. The lab is deliberately limited to order and payment isolation. A hosted gateway still needs a shared atomic quota store, secure session transport and CSRF controls, durable event reconciliation, process/network restrictions, cleanup under failure and tenancy checks through dispatch, tracking and support. The existing public API's evaluation feature depends on its live configuration. The browser lock does not protect direct clients. Have the owner confirm privately that evaluation is disabled or independently gated and production does not use the evaluation fixture secret. No flag or secret changes were made. Do not deploy frontend/local.py, session_lab.py or any test helper.

## GitHub, OIDC and current revision

- Read-only checks found 0 environments, main reported unprotected, repository workflow default permission read, PR #4 open draft with no auto-merge. Only contract and Azure workflows were active. Current feature YAML has no PR trigger and deploy requires manual dispatch AND refs/heads/main. Tests on feature push and PR have no deployment job. This is a YAML guarantee for the reviewed revision, not protection from future workflow edits.
- Existing main still has the earlier main-push and manual trigger. A privileged workflow change or an unprotected main push remains a risk. Never assume a merge is safe. GitHub can create a referenced environment without reviewers. See [environments](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments).
- Latest successful Azure [run 51599984269](https://github.com/CODY-FSAIML/Tomato-delivery-system/actions/runs/51599984269) points to fd0afd837a4018184de2e0f1108c31a63a44fec5. No GitHub deployment records or revision header on public OpenAPI. The live mounted SHA is **unconfirmed** until the owner checks Azure Deployment Center.
- GitHub reports the default immutable subject format. Successful login logged audience `api://AzureADTokenExchange` and subject `repo:CODY-FSAIML@226876223/Tomato-delivery-system@1509922927:ref:refs/heads/main`. The feature workflow references the production environment. Expected subject becomes `repo:CODY-FSAIML@226876223/Tomato-delivery-system@1509922927:environment:production`. Current Entra trust for that subject is unknown. Do not assume the old credential will work. See [GitHub OIDC](https://docs.github.com/en/actions/reference/security/oidc) and [Microsoft Entra federation](https://learn.microsoft.com/en-us/entra/workload-id/workload-identity-federation-create-trust).

## Conditional changes for review only

1. Protect main with PR review, required passing checks, restricted bypass, no force pushes and review of workflow edits. Configure the production environment **before** trusting its subject. Allow main alone, require an independent reviewer, prevent self-review and restrict bypass. If no independent reviewer is available, keep deploy disabled. Never grant deployment rights to PR refs or feature branches.
2. Compare the Entra app's federated credentials with the expected exact environment subject, issuer https://token.actions.githubusercontent.com and audience above. If needed, separately authorize creating that exact trust on the existing least-privilege identity after controls exist. No wildcards. Preserve the known rollback route until reviewed. Review removal of superseded branch trust only after verification. No settings were applied.
3. If separately approved and capacity is verified, package only requirements.txt, app/*.py and web/. Keep existing runtime, startup, worker, environment variables and database unchanged. Do not add a Node service. Keep public writes disabled in the preview. No change to JWTs, HMAC verification, DB grants, API routes or schema is proposed. Interactive hosting requires a separate design approval and zero-cost evidence.

## Rollback rehearsal and runbook

GitHub lists artifact python-app 17773948387 from the successful run as unexpired until 2027-03-24 14:00:18 UTC. Local archive digest matched GitHub SHA-256 b4e7630a4c33a69abc17badeb352cb15e0f1e568efaa44630a990719d16a2783. `python frontend/tests/rehearse_rollback.py frontend/.qastage2/release frontend/.qarelease/rollback.zip` ran two independent TestClient lifespans in isolated interpreters. The staged app created a temporary order. The verified prior Python source then used the same disposable DB and fresh test keys, restored the docs redirect, removed the frontend path, served docs, health and readiness, denied anonymous reads, allowed the valid token and replayed the same order idempotently. All 16 contract paths matched. This is a local code rollback, not a rehearsal of Azure startup, cloud dependency resolution or an actual deployment.

1. Before approval, verify active revision and record its successful deployment ID, dependency/runtime versions, startup and artifact hash. Retain the verified archive securely before expiry. If the active SHA differs, acquire and rehearse that exact artifact instead.
2. On authorized rollout monitor 5xx, authorization, worker readiness, SSE breaks, queue behavior, CPU and traffic headroom. Halt on regression. Do not attempt an automatic re-run of main.
3. Only with explicit rollback authorization, select the exact approved artifact and reverify its digest. Use the existing approved deployment channel targeting tomato-live Production with original startup settings. No migration, DB restore, credential change or slot creation. On F1 assume no slot. Coordinate downtime and worker restart risk.
4. Verify previous redirect, Swagger and schema first. Health, readiness and any order smoke require separate permission for production DB access. Confirm worker and error metrics before reopening access. No rollback action is needed now.

## Evidence still needed from the owner

Use existing portal access only. No secrets, raw logs, tokens or full app settings required. Share redacted screenshots if available.

- Azure Portal → App Services → tomato-live → Overview and App Service plan. Confirm subscription offer, region, exact SKU, worker count and shared apps. Check Quotas, filesystem usage, CPU time, memory working set, data out and 403/5xx over the last 7 and 30 days. Confirm current startup target, Python version and build automation without copying secret arguments.
- [Sponsorships](https://www.microsoftazuresponsorships.com/) or Education Hub → balance, expiry, spending cap and renewal. Check account usage separately from credits.
- Deployment Center → Logs → active successful commit. Entra → App registrations → existing deployment identity → Federated credentials → issuer/subject/audience. Confirm independently who can review production. If delegating, scope read-only access to the app, plan, metrics and relevant identity metadata. Billing access is separate.
- Do not approve release until the active SHA, capacity, trust, reviewer controls and cost ceiling are verified. If free-tier headroom is inadequate, keep the frontend local and the current backend unchanged.
