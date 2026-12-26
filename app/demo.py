"""Optional, single-instance sandbox. No access to the parent database or signing keys."""
import asyncio
from collections import deque
from contextlib import suppress
import json
import math
import os
from pathlib import Path
import re
import secrets
import sys
import time

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse
from starlette.background import BackgroundTask

# Fixed demo catalog. Never accept client-set prices or kitchen substitutions.
MENU = {
    'Hyderabadi biryani': (0, 349), 'Butter chicken': (0, 329),
    'Steamed idli': (0, 129), 'Paneer masala': (0, 269),
    'Punjabi samosas': (0, 99), 'Chicken & naan': (0, 299),
    'House curry': (0, 219), 'Masala keema': (0, 319), 'Curry duo': (0, 449),
    'Margherita': (1, 399), 'Double cheeseburger': (1, 299), 'Garden farfalle': (1, 279),
    'Harvest bowl': (2, 249), 'House latte': (2, 149), 'Chilli ramen': (2, 339),
}
TTL = 900
MAX_ACTIVE_SESSIONS = 3
MAX_STARTS_PER_CLIENT = 5
START_WINDOW_SECONDS = 600
NO_STORE = {'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff'}


def require(condition, status=403, retry_after=None):
    if not condition:
        headers = {'Retry-After': str(retry_after)} if retry_after is not None else None
        raise HTTPException(status, headers=headers)


def limit(events, capacity, seconds):
    now = time.monotonic()
    while events and events[0] <= now - seconds:
        events.popleft()
    if len(events) >= capacity:
        raise HTTPException(429, headers={'Retry-After': str(math.ceil(seconds - now + events[0]))})
    events.append(now)


def point(value):
    return (isinstance(value, dict) and set(value) == {'lat', 'lng'} and
            all(type(value[k]) in (float, int) and abs(value[k] - v) <= 0.03
                for k, v in [('lat', 17.42), ('lng', 78.44)]))


def checkout(body, kitchens):
    require(set(body) == {'restaurant_id', 'items', 'delivery', 'total'}, 422)
    require(body['restaurant_id'] in kitchens and point(body['delivery']), 422)
    kitchen = kitchens.index(body['restaurant_id'])
    items = body['items']
    require(isinstance(items, list) and 1 <= len(items) <= len(MENU), 422)
    total, seen = 0, set()
    for item in items:
        require(isinstance(item, dict) and set(item) == {'name', 'price', 'quantity'}, 422)
        name, qty = item['name'], item['quantity']
        require(isinstance(name, str) and name in MENU and name not in seen, 422)
        require(type(qty) is int and 1 <= qty <= 5, 422)
        venue, price = MENU[name]
        require(kitchen == venue and price == item['price'], 422)
        seen.add(name)
        total += qty * price
    require(body['total'] == total, 422)
    return dict(body, total=total)


class Session:
    def __init__(self):
        self.handle = secrets.token_urlsafe(32)
        self.deadline = time.monotonic() + TTL
        self.oid = self.purchase = None
        self.lock = asyncio.Lock()
        self.calls, self.questions = deque(), deque()
        self.frames = None
        self.proc = self.reader = self.timer = None
        self.responses = asyncio.Queue(1)

    async def open(self):
        # Explicit allowlist excludes all parent secrets, service URLs and cloud credentials.
        env = {k: os.environ[k] for k in ('SYSTEMROOT', 'WINDIR', 'TEMP', 'TMP', 'LANG')
               if k in os.environ}
        self.proc = await asyncio.create_subprocess_exec(
            sys.executable, '-I', '-B', '-u', str(Path(__file__).with_name('demo_worker.py')),
            env=env, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL)
        kind, self.info = json.loads(await self.proc.stdout.readline())
        require(kind == 'ready', 503)
        self.owner = self.info['customers'][0]['id']
        self.kitchens = [a['id'] for a in self.info['restaurants']]
        self.riders = [a['id'] for a in self.info['riders']]
        self.reader = asyncio.create_task(self.read())

    async def read(self):
        try:
            while line := await self.proc.stdout.readline():
                kind, value = json.loads(line)
                if kind == 'response':
                    self.responses.put_nowait(value)
                elif self.frames is not None:
                    self.frames.put_nowait(value)
        finally:
            self.deadline = 0
            if self.frames is not None and not self.frames.full():
                self.frames.put_nowait(None)
            if self.responses.empty():
                self.responses.put_nowait((503, {}))

    async def close(self):
        self.deadline = 0
        if self.timer and self.timer != asyncio.current_task():
            self.timer.cancel()
        if self.proc:
            if self.proc.stdin:
                self.proc.stdin.close()
            try:
                await asyncio.wait_for(self.proc.wait(), 6)
            except TimeoutError:
                with suppress(ProcessLookupError):
                    self.proc.kill()
                await self.proc.wait()
        if self.reader:
            await asyncio.gather(self.reader, return_exceptions=True)

    async def exchange(self, action, path='', actor='', data=None, key=''):
        # One command in flight. If the outcome is uncertain never reuse the channel.
        require(self.deadline > time.monotonic(), 401)
        try:
            self.proc.stdin.write(json.dumps([action, path, actor, data, key]).encode() + b'\n')
            await self.proc.stdin.drain()
            return await asyncio.wait_for(self.responses.get(), 8)
        except (OSError, TimeoutError, asyncio.CancelledError):
            self.deadline = 0
            raise HTTPException(503)

    async def disconnect(self):
        async with self.lock:
            if self.deadline > time.monotonic():
                await self.exchange('disconnect')
            self.frames = None

    async def execute(self, method, path, actor, data, headers):
        limit(self.calls, 120, 60)
        async with self.lock:
            key = ''
            if method == 'POST' and path == '/api/orders':
                require(actor == self.owner)
                key = headers.get('idempotency-key', '')
                require(re.fullmatch('[a-zA-Z0-9-]{1,64}', key), 422)
                data = checkout(data, self.kitchens)
                require(not self.purchase or self.purchase == (key, data), 409)
                self.purchase = (key, data)
            elif method == 'POST' and path == '/payment':
                require(actor == self.owner and self.oid and data == {})
                method = 'pay'
            elif method == 'POST' and path == '/api/support/ask':
                require(actor == self.owner and self.oid and data.get('order_id') == self.oid)
                require(set(data) == {'order_id', 'question'} and isinstance(data['question'], str)
                        and 1 <= len(data['question']) <= 500, 422)
                limit(self.questions, 8, 60)
            elif actor in self.riders and path.startswith('/api/riders/' + actor + '/'):
                suffix = path.split('/', 4)[4]
                if method == 'POST' and suffix == 'location':
                    require(point(data), 422)
                elif method == 'POST':
                    require(re.fullmatch(r'offers/[0-9a-f-]{36}/accept', suffix) and data == {})
                else:
                    require(suffix == 'offers')
            else:
                require(self.oid and actor in [self.owner, *self.riders, self.purchase[1]['restaurant_id']])
                order = '/api/orders/' + self.oid
                if method == 'GET' and path == order + '/track':
                    require(actor == self.owner)
                    require(self.frames is None, 409)
                    cursor = headers.get('last-event-id', '')
                    require(re.fullmatch('[0-9]{0,18}', cursor), 422)
                    queue = self.frames = asyncio.Queue(32)
                    code, _ = await self.exchange('track', path, actor, None, cursor)
                    if code != 200:
                        self.frames = None
                        raise HTTPException(code)

                    async def events():
                        while self.deadline > time.monotonic():
                            frame = await queue.get()
                            if frame is None:
                                break
                            yield frame

                    return StreamingResponse(events(), media_type='text/event-stream',
                        headers={'Cache-Control': 'no-store, no-transform', 'X-Accel-Buffering': 'no'},
                        background=BackgroundTask(self.disconnect))
                require((method == 'GET' and path == order) or
                        (method == 'POST' and path == order + '/status' and set(data) == {'status'}))
            code, result = await self.exchange(method, path, actor, data, key)
            if path == '/api/orders' and code in (200, 201):
                self.oid = result['id']
            return JSONResponse(result, status_code=code, headers=NO_STORE)


def gateway(origin):
    """Single process, bounded admission. Never point this at an existing service."""
    api = FastAPI(openapi_url=None)
    active = {}
    starts = {}
    admission = asyncio.Lock()
    secure = origin.startswith('https://')
    cookie = '__Host-tomato' if secure else 'tomato-loopback'

    async def drop(session):
        async with admission:
            if active.get(session.handle) is session:
                await session.close()
                active.pop(session.handle, None)

    async def expire(session):
        while session.deadline > time.monotonic():
            await asyncio.sleep(min(2, session.deadline - time.monotonic()))
        await drop(session)

    @api.api_route('/{operation:path}', methods=['GET', 'POST'])
    async def dispatch(operation: str, request: Request):
        headers = request.headers
        require(headers.get('host') == origin.split('://')[1])
        require(headers.get('x-demo') == '1' and headers.get('origin', origin) == origin)
        require(headers.get('sec-fetch-site', 'same-origin') == 'same-origin')
        require(not request.query_params and len(operation) < 160)
        data = None
        if request.method == 'POST':
            require(headers.get('origin') == origin and headers.get('content-type') == 'application/json')
            raw = bytearray()
            async for chunk in request.stream():
                require(len(raw) + len(chunk) <= 8192, 413)
                raw.extend(chunk)
            try:
                data = json.loads(raw)
            except (ValueError, UnicodeError, RecursionError):
                raise HTTPException(422)
            require(isinstance(data, dict), 422)
        session = active.get(request.cookies.get(cookie))
        if operation == 'start' and data == {}:
            require(not admission.locked(), 429, retry_after=1)
            async with admission:
                if session and session.deadline > time.monotonic():
                    return JSONResponse(dict(session.info, order=session.oid), headers=NO_STORE)
                require(len(active) < MAX_ACTIVE_SESSIONS, 429, retry_after=60)
                client = request.client.host if request.client else 'unknown'
                client_starts = starts.setdefault(client, deque())
                limit(client_starts, MAX_STARTS_PER_CLIENT, START_WINDOW_SECONDS)
                session = Session()
                try:
                    await asyncio.wait_for(session.open(), 10)
                except (Exception, asyncio.CancelledError):
                    await session.close()
                    raise HTTPException(503)
                active[session.handle] = session
                session.timer = asyncio.create_task(expire(session))
                response = JSONResponse(session.info, headers=NO_STORE)
                response.set_cookie(cookie, session.handle, max_age=TTL, httponly=True,
                                    secure=secure, samesite='strict', path='/')
                return response
        require(session and session.deadline > time.monotonic(), 401)
        if operation == 'end' and data == {}:
            await drop(session)
            response = JSONResponse({}, headers=NO_STORE)
            response.delete_cookie(cookie, secure=secure, httponly=True, samesite='strict')
            return response
        return await session.execute(request.method, '/' + operation, headers.get('x-actor'),
                                     data, headers)
    return api, active

