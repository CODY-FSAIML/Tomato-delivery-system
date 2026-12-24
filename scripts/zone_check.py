"""Creates persistent synthetic actors and two orders on an approved evaluation target."""
import asyncio, httpx, time, hmac, hashlib, json, uuid
from datetime import datetime, timezone

def uid():
    return str(uuid.uuid4())

async def main(base, secret):
    print(datetime.now(timezone.utc).isoformat())
    async with httpx.AsyncClient(base_url=base, timeout=30) as c:

        async def call(path, a=None, body=None, h=None, raw=None, method='POST'):
            headers = h or {}
            if a:
                headers['Authorization'] = 'Bearer ' + a['token']
            r = await c.request(method, '/api/' + path, headers=headers, json=body, content=raw)
            r.raise_for_status()
            return r.json()

        async def prepare(lat, n):
            a = await call('eval/actors', body=dict(riders=n, customers=1, restaurants=1, rider_capacity=1, near=dict(lat=lat, lng=73.651)))
            rest = a['restaurants'][0]
            o = await call('orders', a['customers'][0], dict(restaurant_id=rest['id'], total=100, delivery=dict(lat=lat + 0.002, lng=73.652)), {'Idempotency-Key': uid()})
            oid = o['id']
            raw = json.dumps(dict(id=uid(), type='payment.succeeded', data=dict(order_id=oid, amount=100))).encode()
            t = str(int(time.time()))
            sig = hmac.new(secret, t.encode() + b'.' + raw, hashlib.sha256).hexdigest()
            await call('payments/webhook', h={'Content-Type': 'application/json', 'X-Signature': f't={t},v1={sig}'}, raw=raw)
            await call('orders/' + oid + '/status', rest, {'status': 'ACCEPTED'})
            return (oid, rest, a['riders'])
        low, high = await asyncio.gather(prepare(25.111, 2), prepare(25.311, 1))

        async def ready(x):
            return await call('orders/' + x[0] + '/status', x[1], {'status': 'READY'})
        l, h = await asyncio.gather(ready(low), ready(high))
        print('high minus low ready in ms', round(1000 * (h['ready_at'] - l['ready_at']), 2))

        async def finish(x):
            oid, rest, riders = x
            for _ in range(12):
                for r in riders:
                    path = 'riders/' + r['id'] + '/offers'
                    offers = (await call(path, r, method='GET'))['offers']
                    for f in offers:
                        if f['order_id'] == oid:
                            await call(path + '/' + f['offer_id'] + '/accept', r)
                            for state in ['PICKED_UP', 'DELIVERED']:
                                o = await call('orders/' + oid + '/status', r, {'status': state})
                            return o['status']
                await asyncio.sleep(0.5)
            await call('orders/' + oid + '/status', rest, {'status': 'CANCELLED'})
            return 'no offer'
        states = await asyncio.gather(finish(low), finish(high))
        print(states)
        assert states == ['DELIVERED', 'DELIVERED']

if __name__ == "__main__":
    import argparse
    import os
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True)
    parser.add_argument("--confirm-eval-writes", action="store_true", required=True)
    args = parser.parse_args()
    target = httpx.URL(args.url)
    if target.scheme != "https" and not (target.scheme == "http" and target.host in {"localhost","127.0.0.1"}):
        parser.error("Use an HTTPS evaluation host or local development server")
    if target.userinfo or target.query or target.fragment or target.path != "/":
        parser.error("Supply a base URL without credentials, path, query or fragment")
    if not __debug__:
        parser.error("Run without Python optimization to retain checks")
    secret = os.getenv("WEBHOOK_SECRET")
    if not secret:
        parser.error("Set WEBHOOK_SECRET to the evaluation secret")
    asyncio.run(main(str(target), secret.encode()))
