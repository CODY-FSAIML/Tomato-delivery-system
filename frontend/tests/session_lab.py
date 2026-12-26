"""Stage 2 test-only admission and checkout lab. No web routes or public listener."""
from collections import deque
import hmac
import json
import multiprocessing
import os
from pathlib import Path
import secrets
import sys
import tempfile
import threading
import time


def _worker(pipe, ttl):
    # Spawn a clean backend for each admission. No sharing of DB, worker or keys.
    with tempfile.TemporaryDirectory() as directory:
        db = Path(directory) / "sandbox.db"
        key = secrets.token_hex(32)
        os.environ.update(DATABASE_URL="sqlite:///" + db.as_posix(),
                          JWT_SECRET=secrets.token_hex(32), WEBHOOK_SECRET=key,
                          GEMINI_API_KEY="", OPENAI_API_KEY="", ADMIN_EMAIL="", ADMIN_PASSWORD="",
                          ENABLE_EVAL="true", RATE_LIMIT="true", RUN_WORKER="true")
        sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
        from fastapi.testclient import TestClient
        from app.main import app
        from app.db import engine
        try:
            if Path(engine.url.database).resolve() != db.resolve():
                raise RuntimeError("Sandbox required")
            with TestClient(app) as client:
                actors = client.post("/api/eval/actors", json={
                    "customers": 1, "restaurants": 1, "riders": 1,
                    "near": {"lat": 17.42, "lng": 78.44}
                }).raise_for_status().json()
                customer = actors["customers"][0]
                restaurant = actors["restaurants"][0]["id"]
                headers = {"Authorization": "Bearer " + customer["token"]}
                request_key = secrets.token_hex(24)
                event_id = secrets.token_hex(24)
                bound = None
                quantity = None
                deadline = time.monotonic() + ttl
                pipe.send("ready")
                while pipe.poll(max(0, deadline - time.monotonic())):
                    message = pipe.recv()
                    if message is None or time.monotonic() >= deadline:
                        break
                    op, value = message
                    if op == "create":
                        if type(value) is not int or not 1 <= value <= 5:
                            pipe.send((422, {}))
                            continue
                        if quantity is not None and quantity != value:
                            pipe.send((409, {}))
                            continue
                        quantity = value
                        response = client.post("/api/orders", headers={**headers, "Idempotency-Key": request_key},
                                               json={"restaurant_id": restaurant, "items": [
                                                   {"name": "Chicken & naan", "price": 299, "quantity": value}]})
                        if response.status_code not in (200, 201):
                            pipe.send((response.status_code, {}))
                            continue
                        bound = response.json()["id"]
                        pipe.send((response.status_code, {"id": bound}))
                        continue
                    if not bound or op not in ("read", "pay"):
                        pipe.send((404, {}))
                        continue
                    if op == "read" and value != bound:
                        pipe.send((403, {}))
                        continue
                    if op == "pay" and value is not None:
                        pipe.send((422, {}))
                        continue
                    order = client.get("/api/orders/" + bound, headers=headers).raise_for_status().json()
                    if (order["id"], order["customer_id"], order["restaurant_id"], order["total"]) != (
                            bound, customer["id"], restaurant, 299 * quantity):
                        pipe.send((403, {}))
                        continue
                    if op == "read":
                        pipe.send((200, {k: order[k] for k in ("id", "total", "status", "paid")}))
                        continue
                    if order["status"] != "PLACED" or order["paid"]:
                        pipe.send((409, {}))
                        continue
                    # A fixed event derived from this session only, sent in-process.
                    raw = json.dumps({"id": event_id, "type": "payment.succeeded",
                                      "data": {"order_id": bound, "amount": order["total"]}}).encode()
                    stamp = str(int(time.time()))
                    mac = hmac.digest(key.encode(), stamp.encode() + b"." + raw, "sha256").hex()
                    result = client.post("/api/payments/webhook", content=raw, headers={
                        "Content-Type": "application/json", "X-Signature": f"t={stamp},v1={mac}"})
                    if result.status_code == 200 and result.json()["paid"] is True:
                        pipe.send((200, {"paid": True}))
                    else:
                        pipe.send((409, {}))
        finally:
            engine.dispose()
            pipe.close()


class SessionLab:
    """Private test controller. Admission capacity is process-wide for this instance."""

    def __init__(self, invitations, ttl=900):
        self.invitations = set(invitations)
        self.ttl = ttl
        self.lock = threading.Lock()
        self.starts = deque()
        self.sessions = {}

    def _close(self, handle):
        process, pipe, *_ = self.sessions.pop(handle)
        try:
            if process.is_alive():
                pipe.send(None)
        except (EOFError, BrokenPipeError, OSError):
            pass
        pipe.close()
        process.join(5)
        if process.is_alive():
            process.terminate()
            process.join(5)

    def _expire(self):
        for handle, (process, _, deadline, _) in list(self.sessions.items()):
            if not process.is_alive() or time.monotonic() >= deadline:
                self._close(handle)

    def start(self, invitation):
        with self.lock:
            self._expire()
            if invitation not in self.invitations:
                return 403, None
            now = time.monotonic()
            while self.starts and self.starts[0] <= now - 600:
                self.starts.popleft()
            if len(self.sessions) >= 2 or len(self.starts) >= 2:
                return 429, None
            self.starts.append(now)
            self.invitations.remove(invitation)
            ctx = multiprocessing.get_context("spawn")
            parent, child = ctx.Pipe()
            worker = ctx.Process(target=_worker, args=(child, self.ttl), daemon=True)
            worker.start()
            child.close()
            handle = secrets.token_urlsafe(32)
            try:
                if not parent.poll(30) or parent.recv() != "ready":
                    raise TimeoutError
            except (EOFError, TimeoutError, OSError):
                parent.close()
                worker.terminate()
                worker.join(5)
                return 503, None
            self.sessions[handle] = (worker, parent, time.monotonic() + self.ttl, deque())
            return 201, handle

    def request(self, handle, action, value=None):
        with self.lock:
            self._expire()
            if handle not in self.sessions:
                return 403, {}
            _, pipe, _, calls = self.sessions[handle]
            now = time.monotonic()
            while calls and calls[0] <= now - 60:
                calls.popleft()
            if len(calls) >= 20:
                return 429, {}
            calls.append(now)
            if action not in ("create", "pay", "read"):
                return 404, {}
            if action == "pay" and value is not None:
                return 422, {}
            if action == "create" and (type(value) is not int or not 1 <= value <= 5):
                return 422, {}
            if action == "read" and (type(value) is not str or len(value) != 36):
                return 422, {}
            try:
                pipe.send((action, value))
                if not pipe.poll(10):
                    raise TimeoutError
                return pipe.recv()
            except (TimeoutError, EOFError, OSError):
                self._close(handle)
                return 503, {}

    def close(self, handle):
        with self.lock:
            if handle in self.sessions:
                self._close(handle)

    def shutdown(self):
        with self.lock:
            for handle in list(self.sessions):
                self._close(handle)
