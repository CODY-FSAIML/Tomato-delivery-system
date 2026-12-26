# Stage 1 unified hosting review

**Hold release.** The integration exists only on the feature branch. No merge, deployment, Azure changes or public sessions are authorized. See [Stage 1 evidence](STAGE1.md) for the verified scope and rollback checklist.

## Branch behavior

- Without a packaged web/index.html, FastAPI retains its existing redirect to /docs. With a package, only the six exact page paths serve HTML. /assets and /images serve static files. /NOTICE.txt publishes licensing notices. There is no SPA catch-all. Static HTML revalidates and hashed files use Starlette validators. No streaming middleware was added.
- The frontend on a hosted origin offers sample browsing only. The private loopback runner supplies separate simulated checkout routes. Never include local.py or deploy an evaluation fixture. The existing evaluation API and webhook retain their original protections and configuration. Public demo approval is still required.
- The proposed branch workflow builds on main pushes and workflow_dispatch. Only a manual dispatch on refs/heads/main can enter the Azure job, after the build passes. It references the production GitHub environment. A reference alone does not guarantee approval controls. Existing main is still on its original workflow. Do not merge or dispatch.
- Before any future release, verify required reviewers, prevention of self-approval, main branch restriction, and OIDC subject compatibility. An environment can change the Azure federation subject. Confirm exact startup command, runtime, Oryx installation from requirements.txt, plan headroom, slot behavior and worker/database isolation. Do not copy production settings to a rehearsal environment. Initializing the app may start workers and database operations.
- For local package verification use a clean checkout and the workflow build steps through staging only. Run python -B frontend/tests/check_release.py release from the repository root. The disposable check never calls Azure. Keep local staging output outside commits. The deployment artifact should contain app/*.py, requirements.txt and web/ only.

## Approval boundaries

Stage 2 is pending separate authorization. It covers hosting constraints, model/provider evidence, isolated public demo design, controls and cost. Stage 3 requires separate release and rollback authorization. No live infrastructure tests have been run as part of Stage 1.
