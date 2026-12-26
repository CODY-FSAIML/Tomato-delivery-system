For the latest integration checks see [Stage 1](STAGE1.md). The original measurements below predate the support and packaging changes.

# Local verification · 26 December 2026

- Node 26.15.0, npm 11.21.3, Windows, installed Chrome, Python 3.11. Strict TypeScript and Vite 8 production build passed. ESLint passed.
- Vitest 10/10. Filtered React markup, error messages for authorization, conflicts, throttling and unavailability, nonlocal request lock, logging allowlist, no automatic mutation retry and fragmented SSE parsing.
- Playwright 5/5 in 49 seconds. Two complete local journeys at 1440 and 390 including dispatch, signed payment, movement, support and delivery. Responsive landing and four role/developer views at six widths. Local fixture origin and ownership, duplicate creation, payment replay denial, invalid token and routing checks. Forced SSE close using a test-only first frame from a real snapshot, observed Last-Event-ID, then cancellation.
- Existing backend tests cover invalid transitions, payment tampering and replay, capacity races, expiry, offline detection, rollback, batch and surge, Gemini tool boundary and quotas. See [regressions](BACKEND_REGRESSION_REPORT.md).
- Lighthouse 13.9.1, Chrome headless, simulated mobile, production bundle served on loopback. First completed measurement 70 performance, 100 accessibility, 100 best practices, 100 SEO, LCP 5.5 s. After responsive assets and preload, 97 / 100 / 100 / 100, LCP 2.2 s, CLS 0.001. Single samples subject to host load. Initial CLI failed to find the debug socket, so the Node API used a Playwright-launched Chrome instance.
- Final gzip estimates in decimal kB are 74 kB entry JS, 6.5 kB base CSS, 89 kB workspace, 44 kB map JS, 115 kB engineering chunk. Separate lazy chunks have additional dependencies.

No live model, public demo, provider tile availability, production performance, real devices, browser matrix, multi-user load or full screen-reader audit verified. Error responses from an actual hosted outage and token expiry over 24 hours were not exercised.
