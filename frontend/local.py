"""Single-user development harness. Run from a fresh Python process only."""
import hmac
import json
import os
from pathlib import Path
import secrets
import sys
import tempfile
import time

import httpx
import uvicorn
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
from uuid import UUID

HERE = Path(__file__).resolve().parent
ORIGIN = 'http://127.0.0.1:4180'


def run(directory):
    sys.path.insert(0, str(HERE.parent))
    key = secrets.token_hex(32)
    os.environ.update(DATABASE_URL='sqlite:///' + Path(directory, 'demo.db').as_posix(),
                      ENABLE_EVAL='true', JWT_SECRET=secrets.token_hex(32),
                      WEBHOOK_SECRET=key, ADMIN_EMAIL='', ADMIN_PASSWORD='',
                      GEMINI_API_KEY='', OPENAI_API_KEY='', AI_PROVIDER='',
                      RUN_WORKER='true', RATE_LIMIT='true', OFFER_TTL_SECONDS='30',
                      BATCH_ROUTES='true', SURGE='false', DISPATCH_RADIUS_KM='8')
    if 'app.config' in sys.modules:
        raise RuntimeError('Start in a clean interpreter')
    from app.main import app
    from app.db import engine
    assert Path(engine.url.database).resolve() == Path(directory, 'demo.db').resolve()
    outer = FastAPI(openapi_url=None, lifespan=app.router.lifespan_context)
    outer.state = app.state
    outer.add_middleware(TrustedHostMiddleware, allowed_hosts=['127.0.0.1'])
    dist = HERE / 'dist'
    for path in ['/', '/customer', '/restaurant', '/rider', '/demo', '/engineering']:
        @outer.get(path)
        def page():
            return FileResponse(dist / 'index.html', headers={'Cache-Control':'no-cache'})

    for folder in ['assets', 'images']:
        outer.mount('/'+folder, StaticFiles(directory=dist / folder))

    customers = set()

    @outer.post('/_local/{action}')
    async def fixture(action: str, request: Request):
        if request.headers.get('origin') != ORIGIN or request.headers.get('x-demo') != '1':
            raise HTTPException(403)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=ORIGIN) as client:
            if action == 'start':
                if len(customers) >= 32:
                    raise HTTPException(429)
                # Separate successive sessions by more than the dispatch radius.
                lat = 17.42 + len(customers) * .2
                near = dict(lat=lat, lng=78.44)
                result = await client.post('/api/eval/actors', json=dict(
                    customers=1, restaurants=3, riders=2, near=near))
                if result.is_success:
                    actors = result.json()
                    customers.add(actors['customers'][0]['id'])
                    return dict(**actors, near=near)
            else:
                try:
                    oid = str(UUID(action))
                except ValueError:
                    raise HTTPException(404)
                auth = {'Authorization': request.headers.get('authorization', '')}
                result = await client.get('/api/orders/'+oid, headers=auth)
                if not result.is_success:
                    raise HTTPException(result.status_code)
                order = result.json()
                from app.auth import current
                from fastapi.security import HTTPAuthorizationCredentials
                actor = current(HTTPAuthorizationCredentials(scheme='Bearer', credentials=auth['Authorization'].split()[-1]))
                if actor.id not in customers or actor.id != order['customer_id'] or actor.role != 'customer':
                    raise HTTPException(403)
                if order['status'] != 'PLACED' or order['paid']:
                    raise HTTPException(409)
                raw = json.dumps(dict(id='demo-'+oid, type='payment.succeeded',
                                      data=dict(order_id=oid, amount=order['total']))).encode()
                stamp = str(int(time.time()))
                mac = hmac.digest(key.encode(), stamp.encode()+b'.'+raw, 'sha256').hex()
                result = await client.post('/api/payments/webhook', content=raw, headers={
                    'Content-Type':'application/json','X-Signature':f't={stamp},v1={mac}'})
            return Response(result.content, status_code=result.status_code, media_type='application/json')

    outer.mount('/', app)
    uvicorn.run(outer, host='127.0.0.1', port=4180, access_log=False)


if __name__ == '__main__':
    with tempfile.TemporaryDirectory(prefix='tomato-local-') as temp:
        run(temp)
