# Deployment proposal only

**Hold release.** The Azure workflow runs on main pushes and manual dispatch. Merging this branch would trigger deployment. Tests run for pushes and PRs. No workflow edits are part of this branch. The existing action installs Python 3.13 dependencies, uploads the tree excluding antenv and deploys to Production. It does not build Vite. The Dockerfile copies app only. Repository notes describe Oryx and an existing startup command. The exact Azure command, plan SKU, instance count, memory, CPU, disk and headroom are unverified. Azure CLI was unavailable. Check these read-only in the portal before approving a hosting plan.

## Smallest approved future change

1. In .github/workflows/main_tomato-live.yml add setup-node using the tested Node version, npm ci, lint, test and build in frontend. Stage only frontend/dist alongside the Python artifact, excluding frontend source, node_modules, local.py, test data, docs screenshots, environment files and caches. Keep Python startup and worker configuration unchanged.
2. In app/main.py replace only the schema-hidden root redirect when a build exists. Serve index.html for GET /, /demo, /customer, /restaurant, /rider and /engineering only. Mount /assets and /images from the resolved build directory and serve NOTICE.txt. Preserve the old root when absent. Never add a wildcard SPA handler. Return genuine API errors. Keep existing favicon, /docs, /redoc, /openapi.json, /health and /ready handlers intact. The local wrapper exercises the explicit routing approach with the real application.
3. Cache immutable hashed assets for a year, revalidate HTML and unversioned images. Compress static text at the edge only. Preserve SSE headers, disable buffering or transformation on track, and test timeout and replay. Verify all client routes, unknown API 404s, readiness, byte sizes and worker resources in isolation. Review static-only messaging before publishing. Never include the local payment helper.
4. If capacity is tight, host the static preview separately on Azure Static Web Apps or Vercel and keep public writes locked. A hosted interactive evaluation needs a separately approved security design. See [review](FRONTEND_SECURITY_REVIEW.md).

## Rollback

Before release retain the previous artifact, SHA and startup configuration. For an authorized rollback restore that artifact via the approved deployment process, verify public read-only health, readiness, OpenAPI and the root docs redirect. No schema rollback. For this draft simply close the PR and stop the local runner. No production rollback is currently required.
