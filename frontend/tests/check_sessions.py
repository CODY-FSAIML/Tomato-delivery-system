"""No listener, credentials or external infrastructure required."""
from concurrent.futures import ThreadPoolExecutor
import secrets
import time
from session_lab import SessionLab


def test_isolation():
    invitations = [secrets.token_urlsafe(32) for _ in range(3)]
    lab = SessionLab(invitations)
    try:
        assert lab.start("invalid")[0] == 403
        code, alice = lab.start(invitations[0])
        assert code == 201
        assert lab.start(invitations[0])[0] == 403
        code, bob = lab.start(invitations[1])
        assert code == 201
        assert lab.start(invitations[2])[0] == 429
        assert lab.request("unknown", "create", 1)[0] == 403
        assert lab.request(alice, "actors")[0] == 404
        assert lab.request(alice, "pay")[0] == 404
        for bad in (0, -1, 6, True, {"price": 1}):
            assert lab.request(alice, "create", bad)[0] == 422
        code, order = lab.request(alice, "create", 3)
        assert code == 201 and set(order) == {"id"}
        assert lab.request(alice, "create", 3) == (200, order)
        assert lab.request(alice, "create", 2)[0] == 409
        code, other = lab.request(bob, "create", 1)
        assert code == 201 and order != other
        assert lab.request(alice, "read", other["id"])[0] == 403
        assert lab.request(bob, "read", order["id"])[0] == 403
        assert lab.request(bob, "pay", {"order_id": order["id"], "amount": 1})[0] == 422
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(lambda _: lab.request(alice, "pay"), range(2)))
        assert sorted(results) == [(200, {"paid": True}), (409, {})]
        assert lab.request(alice, "pay")[0] == 409
        code, snapshot = lab.request(alice, "read", order["id"])
        assert code == 200 and snapshot == {**order, "total": 897, "paid": True, "status": "PLACED"}
        assert lab.request(bob, "read", other["id"])[1]["paid"] is False
        for _ in range(20):
            status, _ = lab.request(bob, "read", other["id"])
        assert status == 429
        lab.close(alice)
        assert lab.request(alice, "read", order["id"])[0] == 403
        assert lab.start(invitations[2])[0] == 429
    finally:
        lab.shutdown()
    assert not lab.sessions


def test_expiry():
    invite = secrets.token_urlsafe(32)
    lab = SessionLab([invite], ttl=1)
    try:
        code, handle = lab.start(invite)
        assert code == 201
        process = lab.sessions[handle][0]
        time.sleep(1.2)
        assert lab.request(handle, "create", 1)[0] == 403
        assert not process.is_alive() and not lab.sessions
    finally:
        lab.shutdown()


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions required")
    test_isolation()
    print("PASS admission, quotas, isolation, ownership, idempotency, concurrent payment and replay")
    test_expiry()
    print("PASS session expiry and worker shutdown")
