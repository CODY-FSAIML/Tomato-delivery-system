"""Creates persistent synthetic actors and two orders on an approved evaluation target."""
import asyncio, httpx, uuid, secrets, json, time, hmac, hashlib
from datetime import datetime, timezone

def uid():
    return str(uuid.uuid4())

def auth(a):
    return {'Authorization': 'Bearer ' + a['token']} if a else {}

async def main(base, secret):
    print(datetime.now(timezone.utc).isoformat())
    async with httpx.AsyncClient(base_url=base, timeout=40) as c:

        async def req(method, path, a=None, code=200, **kw):
            r = await c.request(method, path, headers={**auth(a), **kw.pop('headers', {})}, **kw)
            if r.status_code != code:
                print('unexpected HTTP', method, r.status_code, code)
                raise RuntimeError('HTTP')
            return r.json()

        def post(path, a=None, **kw):
            return req('POST', '/api/' + path, a, **kw)

        def get(path, a=None, **kw):
            return req('GET', '/api/' + path, a, **kw)
        paths = (await req('GET', '/openapi.json'))['paths']
        for p in ['/api/orders', '/api/payments/webhook']:
            print('required header', paths[p]['post']['parameters'][0]['name'], paths[p]['post']['parameters'][0]['required'])
        print('SSE type', list(paths['/api/orders/{id}/track']['get']['responses']['200']['content']))
        creds = dict(email=uid() + '@example.invalid', password=secrets.token_hex(16))
        acct = await post('auth/register', code=201, json=creds)
        other = await post('auth/login', json=creds)
        assert acct['id'] == other['id']
        await post('auth/login', json=dict(creds, password='incorrect-password'), code=401)
        print('register/login/wrong password OK')
        near = dict(lat=24.4351, lng=74.6142)
        a = await post('eval/actors', json=dict(riders=2, restaurants=1, customers=1, near=near, rider_capacity=2))
        assert set(a) == {'riders', 'restaurants', 'customers'}
        rider, far = a['riders']
        rest = a['restaurants'][0]
        owner = a['customers'][0]
        assert rider['capacity'] == 2

        async def ping(r, lat, lng):
            return await post('riders/' + r['id'] + '/location', r, json=dict(lat=lat, lng=lng))

        async def status(oid, actor, target, code=200):
            return await post('orders/' + oid + '/status', actor, code=code, json={'status': target})

        async def support(oid, q):
            d = await post('support/ask', owner, json=dict(question=q, order_id=oid))
            print('support', d['mode'], d['status'], d['delay_reason'], d['eta_minutes'])
        ids = []
        for i in range(2):
            body = dict(restaurant_id=rest['id'], total=150, delivery=dict(lat=24.459 + i * 0.001, lng=74.634))
            key = {'Idempotency-Key': uid()}
            result = await post('orders', owner, headers=key, json=body, code=201)
            assert result['total'] == 150 and result['status'] == 'PLACED'
            oid = result['id']
            ids.append(oid)
            if not i:
                assert (await post('orders', owner, headers=key, json=body))['id'] == oid
                await post('orders', owner, headers=key, json=dict(body, total=149), code=409)
                await get('orders/' + oid, code=401)
                await get('orders/' + oid + '/track', other, code=403)
                await post('support/ask', other, json=dict(order_id=oid, question='Where?'), code=403)
                await status(oid, rest, 'ACCEPTED', 409)
                print('idempotency, auth, ownership, unpaid gate OK')
                await support(oid, 'Why is my order late?')
            raw = json.dumps(dict(id=uid(), type='payment.succeeded', data=dict(order_id=oid, amount=150))).encode()

            def pay(b, code):
                t = str(int(time.time()))
                sig = hmac.new(secret, t.encode() + b'.' + raw, hashlib.sha256).hexdigest()
                return post('payments/webhook', headers={'Content-Type': 'application/json', 'X-Signature': f't={t},v1={sig}'}, content=b, code=code)
            if not i:
                await pay(raw + b' ', 401)
            await pay(raw, 200)
            if not i:
                await pay(raw, 409)
            await status(oid, rest, 'ACCEPTED')
        print('raw signature, payment, replay and restaurant acceptance OK')
        await ping(far, 24.483, 74.6142)
        await ping(rider, 24.4352, 74.6142)

        async def watch():
            async with c.stream('GET', '/api/orders/' + ids[0] + '/track', headers=auth(owner)) as stream:
                stream.raise_for_status()
                async for line in stream.aiter_lines():
                    if line.startswith('data: '):
                        d = json.loads(line[6:])
                        assert d['id'] == ids[0]
                        loc = d.get('location')
                        print('SSE', d['status'], d.get('eta_minutes'), bool(loc))
                        if loc and loc['lat'] == 24.457:
                            moved.set()
                        if d['status'] == 'DELIVERED' and 'location' in d:
                            assert loc is None and d['eta_minutes'] == 0
                            return
        moved = asyncio.Event()
        task = asyncio.create_task(watch())
        await asyncio.sleep(1)
        results = await asyncio.gather(*(status(x, rest, 'READY') for x in ids))
        print('READY unassigned', [x['rider_id'] is None for x in results])

        async def offers(r):
            return (await get('riders/' + r['id'] + '/offers', r))['offers']
        for trial in range(15):
            pending = await offers(rider)
            if len(pending) == 2:
                break
            await asyncio.sleep(0.3)
        print('nearest offers', len(pending), 'far', len(await offers(far)))
        assert {x['order_id'] for x in pending} == set(ids)
        assert all((set(x) == {'order_id', 'offer_id'} for x in pending))

        async def accept(o):
            return await post('riders/' + rider['id'] + '/offers/' + o['offer_id'] + '/accept', rider)
        accepted = await asyncio.gather(*(accept(o) for o in pending))
        print('ready to acceptance', [round(o['updated_at'] - o['ready_at'], 2) for o in accepted])
        assert (await accept(pending[0]))['rider_id'] == rider['id']

        async def read(oid):
            return await get('orders/' + oid, owner)
        before = await read(ids[0])
        print('batch route', before.get('route_stops'), 'initial ETA', before['eta_minutes'])
        await support(ids[0], 'Where is my order?')
        for x in ids:
            await status(x, rider, 'PICKED_UP')
        await ping(rider, 24.457, 74.633)
        after = await read(ids[0])
        print('new ETA', after['eta_minutes'])
        try:
            await asyncio.wait_for(moved.wait(), 8)
        except asyncio.TimeoutError:
            pass
        for x in ids:
            await status(x, rider, 'DELIVERED')
        await asyncio.wait_for(task, 12)
        for x in ids:
            d = await read(x)
            assert d['status'] == 'DELIVERED' and d['rider_id'] == rider['id'] and (d['location'] is None)
        print('both delivered, terminal privacy OK')
        # The server uses monotonic minute windows. The client's wall clock
        # cannot predict their boundary. Cover a possible rollover once.
        codes = []
        started = time.monotonic()
        for _ in range(61):
            res = await c.post('/api/support/ask', headers=auth(other),
                               json=dict(order_id=uid(), question='Where?'))
            codes.append(res.status_code)
            if res.status_code == 429:
                break
            assert res.status_code == 404
            if time.monotonic() - started >= 60:
                raise TimeoutError('Quota evidence inconclusive across multiple windows')
        print('quota', {code: codes.count(code) for code in set(codes)}, 'retry', res.headers.get('retry-after'))
        assert moved.is_set() and after['eta_minutes'] != before['eta_minutes']
        assert before.get('route_stops') and all((x['rider_id'] is None for x in results))
        assert codes[-1] == 429 and int(res.headers['retry-after']) > 0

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
