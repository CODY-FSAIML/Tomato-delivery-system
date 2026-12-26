# Stage 1 integration results · 26 December 2026

**Review only. Stop before Stage 2.** Draft PR #4, feature/frontend. Prior feature tip a113aa59e9705d77e9e19f6832c3ff045b21551c. Remote main fd0afd837a4018184de2e0f1108c31a63a44fec5 at verification. No production database calls, Azure operations, environment changes, migrations or paid model requests in this stage.

## Scope reviewed

- app/main.py is the sole backend change. Added static file imports and a conditional block in place of the schema-hidden root handler. Only GET/HEAD for /, /demo, /customer, /restaurant, /rider and /engineering serve the UI. A separate notice and two static mounts use disjoint paths. No middleware, wildcard, API or startup changes. When the bundle is absent the original docs redirect remains.
- .github/workflows/main_tomato-live.yml is the sole workflow change. Python 3.13 tests, Node 26 npm ci, lint, Vitest, strict production build, allowlisted staging and the new frontend/tests/check_release.py guard precede artifact upload. No Python virtualenv, frontend sources, local fixture, tests, dependency tree or docs in release. Azure login stays inside deploy. The existing contract workflow is unchanged.
- Before editing, checked the proposed YAML against the main push filter and manual dispatch trigger. Rechecked actual YAML. The deploy job requires both workflow_dispatch and refs/heads/main. No PR event can satisfy the condition. Build has read-only contents permissions. Only deploy requests OIDC. Confirmed PR draft, no auto-merge, branch names and two active workflows before push. Main still uses its existing workflow. Never use a merge to test this change.
- frontend/src/environment.ts centralizes the exact loopback check. main.tsx, Shop.tsx and Workspace.tsx distinguish hosted preview from local actions. api.ts validates the support response. Support.tsx, support.css and Engineering.tsx add in-memory conversations, receipt lookup, retry, suggestions and a separate source display. No provider key, payment signing or admin logic in the UI. Updated browser and unit coverage plus customer and engineering screenshots.
- The browser guard does not control direct API clients. No hosted provisioning or payment gateway was added. Existing /api/eval/actors is unchanged and still depends on the service configuration. Verify evaluation flags, isolation, cleanup, limits and signing domain before a public pilot. Do not treat the runner as a hosting option.

## Test evidence

| Check | Result |
|---|---|
| Original baseline | SQLite 20 passed, one spatial skip. PostGIS 21 passed |
| Stage 1 SQLite | 20 passed, same skip in 5.20 s |
| Stage 1 PostGIS | First run 19 passed, 2 failed. Next two independent runs 21/21 in 9.94 and 13.49 s. Anonymous table read denied both times |
| Streaming | Existing isolated PostGIS SSE smoke passed. Packaged FastAPI on temporary SQLite also passed the authenticated smoke with status history, GPS and ETA |
| Frontend | Clean offline npm ci, ESLint, 19/19 Vitest, strict tsc and Vite production build passed. npm audit reported no known vulnerabilities |
| Browser | 6/6 Playwright tests. Complete desktop and mobile local journeys, six widths, configured axe checks, unauthorized access, duplicate order, payment scope and replay, disconnect/reconnect, receipt and support retry |
| Unmodified packaged preview | Chrome at 390 and 1440 visited all six pages. Disabled checkout, no browser writes, no external requests, no page errors and no horizontal overflow in this check |
| Staging | Executed the workflow staging shell commands locally with Git Bash. 65 files, 2,833,959 bytes, including 52 optimized web files. Compared staged bytes to build output and runtime sources. No selected key or credential markers in web files. Staged smoke passed |
| Contract | OpenAPI JSON generated from verified rollback source, working source and packaged source matched across all 16 paths. Sorted JSON SHA-256 on this host 8d6061796e8b86fd900f8ec1223208bd98162cc6cec252366f5810a1adc295bd. No production comparison request needed |

The first PostGIS failures were test_nearest_timeout_offline_and_retry and test_parallel_dispatch_capacity_and_accept during concurrent dependency installation. The former sets a 150 ms offer TTL. Only failure summaries were retained for that run. Timing sensitivity is plausible, cause unconfirmed. No backend test, timing or dispatch code was changed. The clean repeat runs matched the baseline. Investigate any recurrence before release. Existing Starlette/AnyIO deprecation remains.

Tests ran on Windows with Python 3.11 and Chrome. A clean local copy used port 4193 instead of 4180 to protect the running app. The interactive suite rebuilt with the test port, kept the disposable runner's local session and signing helpers, and used the new FastAPI static routes instead of the runner's duplicate page handlers. Separate preview checks used the unchanged package without any local helper. The UI lifecycle exercised simulated payment only. Gemini is disabled in the disposable runner. Existing mocked provider and fallback tests passed. No live Gemini, Linux/Oryx package deployment or Azure behavior is inferred.

## Rollback

1. Before merge leave the draft unmerged. If requested, revert the Stage 1 commit on the feature branch via a reviewed commit. No production rollback or schema operation is needed. Reverting the workflow also restores the previous main-push deployment policy, so review it separately before any future merge.
2. Prior successful run [51599984269](https://github.com/CODY-FSAIML/Tomato-delivery-system/actions/runs/51599984269), python-app artifact 17773948387, recorded expiration 2027-03-24 UTC. Reverified local copy SHA-256 b4e7630a4c33a69abc17badeb352cb15e0f1e568efaa44630a990719d16a2783. Confirm active Azure revision, runtime and retained archive before release. A successful historical run cannot attest current Azure state. Rehearse with disposable settings and isolated workers before production approval.
3. For a separately authorized release incident, stop rollout on auth errors, readiness failures, dispatch stalls, SSE failures or resource saturation. Restore the verified prior artifact with its original startup configuration through the approved process. Do not dispatch a branch-tip build as rollback. Verify root redirect, docs and OpenAPI, then authorized database-backed health and operational checks. No schema reversal.

## Remaining gates

Confirm Linux CI and staged artifact on the final reviewed revision, GitHub production reviewers and OIDC trust. Plan, headroom, costs, worker isolation, live Gemini access and hosted session and payment design require separate review. No approval to deploy, merge or enable public writes is implied.
