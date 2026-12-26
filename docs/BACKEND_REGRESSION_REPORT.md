# Backend regression evidence · 26 December 2026

| Existing suite | Before | After |
|---|---|---|
| python -m pytest -q, disposable SQLite | 20 pass, 1 skip, 6.84s | 20 pass, 1 skip, 7.96s |
| python scripts/isolated.py, Postgres 16.4 + PostGIS 3.4.3 | 21 pass, 10.62s | 21 pass, 20.00s |
| Anonymous read of actors after fixture migration | Denied | Denied |

The SQLite skip is the spatial plan. Both engines reported the existing Starlette AnyIO portal deprecation. Test timing includes machine contention and carries no throughput claim. No existing tests, application, migrations or workflows changed. The local OpenAPI exactly matched the remote public JSON at baseline. No hosted functional tests ran.

Docker Desktop was started for scripts/isolated.py. Docker also started the pre-existing compose API and worker via unless-stopped. Inspection identified a Compose DB target and a stopped Compose database. Neither existing service was used for tests. The script creates a separate random-password loopback container and stops it afterward. The browser runner overrides DATABASE_URL before application import. No project .env was loaded by the new runner. No production state changes were requested or directly audited.
