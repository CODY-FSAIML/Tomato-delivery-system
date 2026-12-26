"""Offline, disposable release-to-prior-artifact rehearsal. No Azure operations."""
import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import zipfile

PREVIOUS = "b4e7630a4c33a69abc17badeb352cb15e0f1e568efaa44630a990719d16a2783"


def probe(directory, phase):
    from fastapi.testclient import TestClient

    sys.path.insert(0, str(directory))
    from app import main
    from app.db import engine

    base = directory.parent
    assert Path(main.__file__).resolve() == directory / "app/main.py"
    assert Path(engine.url.database).resolve() == base / "rehearsal.db"
    try:
        with TestClient(main.app, follow_redirects=False) as client:
            for path in ("/health", "/ready", "/docs", "/redoc"):
                assert client.get(path).status_code == 200
            contract = client.get("/openapi.json").json()
            root = client.get("/")
            state_file = base / "state.json"
            if phase == "candidate":
                assert root.status_code == 200 and root.content == (directory / "web/index.html").read_bytes()
                actors = client.post("/api/eval/actors", json={
                    "customers": 1, "restaurants": 1, "riders": 0, "near": {"lat": 17, "lng": 78}
                }).raise_for_status().json()
                headers = {"Authorization": "Bearer " + actors["customers"][0]["token"],
                           "Idempotency-Key": secrets.token_hex(16)}
                payload = {"restaurant_id": actors["restaurants"][0]["id"],
                           "items": [{"name": "Chicken & naan", "quantity": 3, "price": 299}]}
                original = client.post("/api/orders", json=payload, headers=headers)
                assert original.status_code == 201
                state_file.write_text(json.dumps([contract, headers, payload, original.json()["id"]]))
            else:
                assert root.status_code == 307 and root.headers["location"] == "/docs"
                assert client.get("/demo").status_code == 404
                schema, headers, payload, oid = json.loads(state_file.read_text())
                assert schema == contract
                path = "/api/orders/" + oid
                assert client.get(path).status_code == 401
                order = client.get(path, headers=headers).raise_for_status().json()
                assert order["id"] == oid and order["total"] == 897 and not order["paid"]
                replay = client.post("/api/orders", json=payload, headers=headers)
                assert replay.status_code == 200 and replay.json()["id"] == oid
            print(phase, "passed", len(contract["paths"]), "API paths")
    finally:
        engine.dispose()


def run(candidate, previous):
    if hashlib.sha256(previous.read_bytes()).hexdigest() != PREVIOUS:
        raise ValueError("Unexpected prior artifact digest")
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        # Copy only the reviewed runtime files. Never execute archive scripts.
        import shutil
        for folder in ("app", "web"):
            shutil.copytree(candidate / folder, base / "candidate" / folder)
        with zipfile.ZipFile(previous) as archive:
            for name in archive.namelist():
                if Path(name).parent == Path("app") and name.endswith(".py"):
                    archive.extract(name, base / "previous")
        env = dict(os.environ, DATABASE_URL="sqlite:///" + (base / "rehearsal.db").as_posix(),
                   JWT_SECRET=secrets.token_hex(32), WEBHOOK_SECRET=secrets.token_hex(32),
                   GEMINI_API_KEY="", OPENAI_API_KEY="", ADMIN_EMAIL="", ADMIN_PASSWORD="",
                   RUN_WORKER="true", ENABLE_EVAL="true")
        for phase in ("candidate", "previous"):
            subprocess.run([sys.executable, "-I", "-B", str(Path(__file__).resolve()), "--probe", phase],
                           cwd=base / phase, env=env, check=True, timeout=45)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions required")
    if sys.argv[1] == "--probe":
        probe(Path.cwd(), sys.argv[2])
    else:
        run(Path(sys.argv[1]), Path(sys.argv[2]))
