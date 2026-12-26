"""Private, short-lived backend for one demo. Communicates only over inherited pipes."""
import asyncio
import hmac
import json
import os
from pathlib import Path
import secrets
import sys
import tempfile
import time

import httpx


async def run(directory):
    db = Path(directory) / 'orders.db'
    secret = secrets.token_hex(32)
    os.environ.update(DATABASE_URL='sqlite:///' + db.as_posix(), RUN_WORKER='true',
                      ENABLE_EVAL='true', JWT_SECRET=secrets.token_hex(32),
                      WEBHOOK_SECRET=secret, RATE_LIMIT='true', ADMIN_EMAIL='', ADMIN_PASSWORD='',
                      GEMINI_API_KEY='', OPENAI_API_KEY='', AI_PROVIDER='')
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from app.main import app
    from app.db import engine
    if Path(engine.url.database).resolve() != db.resolve():
        raise RuntimeError('Unexpected storage')
    try:
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                         base_url='http://sandbox', trust_env=False) as client:
                await serve(app, client, secret)
    finally:
        engine.dispose()


def reply(kind, data):
    print(json.dumps([kind, data], separators=(',', ':')), flush=True)


async def stream(app, path, token, cursor):
    # Invoke the real authenticated ASGI stream, including replay and heartbeats.
    headers = [(b'authorization', ('Bearer ' + token).encode())]
    if cursor:
        headers.append((b'last-event-id', cursor.encode()))
    scope = dict(type='http', asgi={'version': '3.0', 'spec_version': '2.3'},
                 method='GET', path=path, root_path='', http_version='1.1',
                 headers=headers, scheme='http', query_string=b'', client=('127.0.0.1', 0))
    sent = False

    async def receive():
        nonlocal sent
        if not sent:
            sent = True
            return {'type': 'http.request', 'body': b''}
        await asyncio.Future()

    async def send(msg):
        if msg['type'] == 'http.response.start':
            reply('response', [msg['status'], {}])
        elif msg.get('body'):
            reply('frame', msg['body'].decode())

    try:
        await app(scope, receive, send)
    finally:
        reply('frame', None)


async def serve(app, client, secret):
    near = {'lat': 17.42, 'lng': 78.44}
    actors = (await client.post('/api/eval/actors', json={
        'customers': 1, 'restaurants': 3, 'riders': 2, 'near': near
    })).raise_for_status().json()
    credentials = {a['id']: a.pop('token') for group in actors.values() for a in group}
    owner = actors['customers'][0]['id']
    customer = {'Authorization': 'Bearer ' + credentials[owner]}
    reply('ready', dict(actors, near=near))
    task = None
    event_id = secrets.token_hex(24)
    binding = None
    try:
        while line := await asyncio.to_thread(sys.stdin.buffer.readline):
            action, path, actor, data, key = json.loads(line)
            if action == 'stop':
                break
            if action == 'disconnect':
                if task:
                    task.cancel()
                    await asyncio.gather(task, return_exceptions=True)
                    task = None
                reply('response', [200, {}])
                continue
            if action == 'track':
                task = asyncio.create_task(stream(app, path, credentials[owner], key))
                continue
            if action == 'pay':
                if not binding or actor != owner:
                    reply('response', [403, {}])
                    continue
                oid, kitchen, amount = binding
                order = (await client.get('/api/orders/' + oid, headers=customer)).raise_for_status().json()
                if (order['id'], order['customer_id'], order['restaurant_id'], order['total']) != (
                        oid, owner, kitchen, amount):
                    reply('response', [403, {}])
                    continue
                if order['status'] != 'PLACED' or order['paid']:
                    reply('response', [409, {}])
                    continue
                raw = json.dumps({'id': event_id, 'type': 'payment.succeeded',
                                  'data': {'order_id': oid, 'amount': amount}}).encode()
                ts = str(int(time.time()))
                mac = hmac.digest(secret.encode(), ts.encode() + b'.' + raw, 'sha256').hex()
                result = await client.post('/api/payments/webhook', content=raw, headers={
                    'X-Signature': f't={ts},v1={mac}', 'Content-Type': 'application/json'})
            else:
                headers = {'Authorization': 'Bearer ' + credentials[actor]}
                if key:
                    headers['Idempotency-Key'] = key
                result = await client.request(action, path, headers=headers, json=data)
                if path == '/api/orders' and result.is_success:
                    binding = (result.json()['id'], data['restaurant_id'], data['total'])
            reply('response', [result.status_code, result.json() if result.is_success else {}])
    finally:
        if task:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)


if __name__ == '__main__':
    with tempfile.TemporaryDirectory(prefix='tomato-session-') as directory:
        asyncio.run(run(directory))

