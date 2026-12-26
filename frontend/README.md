# Tomato Live

[Demo guide](../docs/RECRUITER_DEMO.md) · [Security](../docs/FRONTEND_SECURITY_REVIEW.md) · [Test results](../docs/FRONTEND_TEST_REPORT.md) · [Proposed hosting](../docs/FRONTEND_DEPLOYMENT.md)

The [Stage 1 integration report](../docs/STAGE1.md) supersedes the original test snapshot. The hosted preview keeps session creation and checkout disabled. [Customer support example](../docs/screens/support-390.png).

![Desktop](../docs/screens/home-1440.jpg)

Use a fresh Python environment with the repository's requirements-dev.txt, Node 26 and npm 11 (versions tested). From the repository root in PowerShell, with Python activated:

```powershell
python -m pip install -r requirements-dev.txt
Set-Location frontend
npm ci
npm run build
python local.py
```

Open http://127.0.0.1:4180/ exactly. Stop with Ctrl+C. Each launch creates a disposable database, keys and worker. Rebuild after editing. No Docker, dotenv, external AI provider or billing account required. Keep the server private to your computer. Use one active demo tab. Session state resets on reload. Restarting the runner clears previous sessions.

In another shell inside frontend run `npm run lint`, `npm test` and `npm run e2e`. The last command needs the runner and installed Chrome. Screenshots overwrite the review images. Never point this suite at a hosted backend.

`npm run dev` serves a standalone Vite design preview with live mutations locked. VITE_SITE_LABEL changes the illustrative city label and defaults to Hyderabad. Leave all secrets out of Vite. Only the same-origin local runner implements the simulation fixtures.

[Design](../docs/DESIGN_SYSTEM.md) · [Architecture](../docs/FRONTEND_ARCHITECTURE.md) · [API](../docs/FRONTEND_API_MAPPING.md) · [Assets](../docs/ASSET_MANIFEST.md) · [Visual review](../docs/VISUAL_QA_REPORT.md) · [Backend](../docs/BACKEND_REGRESSION_REPORT.md)
