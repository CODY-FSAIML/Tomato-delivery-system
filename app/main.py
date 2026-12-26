import time, re, asyncio, hashlib, hmac, json, os, threading, random, logging
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi.openapi.utils import get_openapi
from fastapi import FastAPI, Depends, Header, Request, Response
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException
from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.dialects.postgresql import insert as pg_insert
from pydantic import ValidationError
from . import operations, config, schemas, dispatch, support
from .db import Actor, Location, Order, Offer, PaymentEvent, OrderEvent, tx, lock, now, init_db, SQLITE
from .auth import current, token, role, order_access, rider_access, hash_password, verify_password
from .service import create_order, change_status, accept_offer, snapshot, emit, serialize
from .errors import ApiError, require

@asynccontextmanager
async def lifespan(app):
    init_db()
    if os.getenv('ADMIN_EMAIL') and os.getenv('ADMIN_PASSWORD'):
        with tx(True) as s:
            email=os.environ['ADMIN_EMAIL'].lower()
            if not s.scalar(select(Actor).where(Actor.email==email)):
                s.add(Actor(role='admin',email=email,password_hash=hash_password(os.environ['ADMIN_PASSWORD'])))
    stop=threading.Event(); workers=[]
    if config.RUN_WORKER:
        for _ in range(max(1,min(4,int(os.getenv('DISPATCH_WORKERS','1'))))):
            worker=threading.Thread(target=dispatch.run,args=(stop,),daemon=True); worker.start(); workers.append(worker)
    app.state.workers=workers
    try:
        yield
    finally:
        for sandbox in list(_sessions.values()):
            await sandbox.close()
        _sessions.clear()
        stop.set()
        for worker in workers: worker.join(timeout=5)

app=FastAPI(title='Tomato Live',version='1.0.0',description='Durable asynchronous dispatch, signed payments, and live SSE tracking.',lifespan=lifespan)

def contract():
    if app.openapi_schema is None:
        schema=get_openapi(title=app.title, version=app.version,
                           description=app.description, routes=app.routes)
        for path, header in [('/api/orders','Idempotency-Key'),('/api/payments/webhook','X-Signature')]:
            for param in schema['paths'][path]['post']['parameters']:
                if param['name']==header:
                    param.update(required=True,schema={'type':'string'})
        app.openapi_schema=schema
    return app.openapi_schema


app.openapi=contract

def error(status,code,message,details=None):
    data={'code':code,'message':message}
    if details is not None: data['details']=details
    return JSONResponse(status_code=status,content={'error':data})
@app.exception_handler(ApiError)
async def api_error(r,e):
    response=error(e.status,e.code,e.message)
    if e.status==429:
        response.headers['Retry-After']=str(60-int(time.monotonic())%60)
    return response

@app.exception_handler(SQLAlchemyError)
async def db_error(r,e):
    operations.count('db_failures')
    return error(503,'DATABASE_UNAVAILABLE','Database temporarily unavailable')

@app.middleware('http')
async def measure(request,call_next):
    start=time.perf_counter()
    try:
        response=await call_next(request)
    except Exception as exc:
        operations.log.error('Request failed %s',type(exc).__name__)
        return error(500,'INTERNAL_ERROR','Unexpected server error')
    elapsed=round(1000*(time.perf_counter()-start),2)
    operations.count('requests')
    operations.count('request_ms_total',elapsed)
    if elapsed>1000:
        operations.log.warning(json.dumps(dict(event='slow_request',ms=elapsed,status=response.status_code)))
    return response

@app.get('/ready')
def readiness():
    require(not config.RUN_WORKER or any(w.is_alive() for w in app.state.workers),
            503,'WORKER_UNAVAILABLE','No running dispatch thread')
    return health()

@app.get('/api/admin/metrics')
def metrics(a=Depends(current)):
    role(a,'admin')
    return dict(operations.diagnostics(),worker_threads=sum(w.is_alive() for w in app.state.workers))

@app.exception_handler(RequestValidationError)
async def validation_error(r,e): return error(422,'VALIDATION_ERROR','Invalid request',[{'field':'.'.join(map(str,x['loc'])),'message':x['msg']} for x in e.errors()])
@app.exception_handler(HTTPException)
async def http_error(r,e):
    response=error(e.status_code,'HTTP_ERROR',str(e.detail))
    if e.headers:
        for name,value in e.headers.items():
            if name.lower() in {'retry-after','allow','www-authenticate'}:
                response.headers[name]=value
    return response
@app.exception_handler(IntegrityError)
async def integrity_error(r,e): return error(409,'CONFLICT','Request conflicts with existing data')
@app.exception_handler(Exception)
async def unexpected_error(r,e):
    logging.getLogger(__name__).error('Unexpected API error %s', type(e).__name__); return error(500,'INTERNAL_ERROR','Unexpected server error')

# Only the release package contains web/. Never register a catch-all SPA route.
_web = Path(__file__).resolve().parents[1] / "web"
_sessions = {}
if (_web / "index.html").is_file():
    # The demo runs only on an explicitly bound origin, never alongside public evaluation.
    _origin = os.getenv("TOMATO_DEMO_ORIGIN", "")
    _demo = bool(not config.ENABLE_EVAL and config.RATE_LIMIT and re.fullmatch(
        r"https://[a-zA-Z0-9.-]+|http://127\.0\.0\.1:[0-9]{4,5}", _origin))
    if _demo:
        from .demo import gateway
        _gateway, _sessions = gateway(_origin)
        app.mount("/demo-api", _gateway)

    _html_headers = {
        "Cache-Control": "no-cache",
        "Content-Security-Policy": "default-src 'self'; img-src 'self' data: https://tile.openstreetmap.org; "
                                   "script-src 'self'; style-src 'self' 'unsafe-inline'; font-src 'self' data:; frame-ancestors 'none'; "
                                   "object-src 'none'; base-uri 'none'; form-action 'self'",
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "strict-origin-when-cross-origin",
        "X-Frame-Options": "DENY",
    }
    _page = (_web / "index.html").read_bytes()
    if _demo:
        _page = _page.replace(b"</head>", b'<meta name="tomato-demo" content="enabled"></head>')

    def frontend_page():
        return Response(_page, media_type="text/html", headers=_html_headers)

    for _route in ("/", "/demo", "/customer", "/restaurant", "/rider", "/engineering"):
        app.add_api_route(_route, frontend_page, methods=["GET", "HEAD"], include_in_schema=False)

    @app.get("/NOTICE.txt", include_in_schema=False)
    def notice():
        return FileResponse(_web / "NOTICE.txt", media_type="text/plain")

    app.mount("/assets", StaticFiles(directory=_web / "assets"), name="ui-assets")
    app.mount("/images", StaticFiles(directory=_web / "images"), name="ui-images")
else:
    @app.get('/', include_in_schema=False)
    def root():
        return RedirectResponse(url='/docs')

@app.get('/favicon.ico', include_in_schema=False)
def favicon():
    return Response(status_code=204)

@app.get('/health')
def health():
    with tx() as s: s.execute(select(1))
    return {'status':'ok'}

def actor_json(a):
    d={'id':a.id,'token':token(a)}
    if a.role=='rider': d['capacity']=a.capacity
    return d

def add_actor(s,actor_role,capacity=0,point=None,email=None,password=None):
    a=Actor(role=actor_role,capacity=capacity if actor_role=='rider' else 0,lat=point.lat if point else None,lng=point.lng if point else None,email=email,password_hash=hash_password(password) if password else None)
    s.add(a); s.flush()
    if actor_role=='rider' and point: s.add(Location(rider_id=a.id,lat=point.lat,lng=point.lng,seen_at=now()))
    return a

@app.post('/api/auth/register',status_code=201)
def register(request:Request,body:schemas.Credentials):
    operations.check('register',request.client.host if request.client else 'local',30)
    with tx(True) as s: return actor_json(add_actor(s,'customer',email=body.email.lower(),password=body.password))
@app.post('/api/auth/login')
def login(request:Request,body:schemas.Credentials):
    operations.check('login',request.client.host if request.client else 'local',60)
    with tx() as s:
        a=s.scalar(select(Actor).where(Actor.email==body.email.lower())); require(a and verify_password(body.password,a.password_hash),401,'UNAUTHORIZED','Invalid credentials'); return actor_json(a)
@app.post('/api/admin/actors',status_code=201)
def provision(body:schemas.Provision,a=Depends(current)):
    role(a,'admin')
    with tx(True) as s: return actor_json(add_actor(s,body.role,body.capacity,body.location,body.email.lower(),body.password))

@app.post('/api/eval/actors')
def eval_actors(request:Request,body:schemas.EvalActors):
    operations.check('eval_actors',request.client.host if request.client else 'local',30)
    require(config.ENABLE_EVAL,404,'NOT_FOUND','Not found')
    with tx(True) as s:
        result={'riders':[],'restaurants':[],'customers':[]}
        for name,count in [('rider',body.riders),('restaurant',body.restaurants),('customer',body.customers)]:
            for _ in range(count):
                p=body.near
                if name=='rider': p=schemas.Point(lat=max(-90,min(90,p.lat+random.uniform(-.002,.002))),lng=max(-180,min(180,p.lng+random.uniform(-.002,.002))))
                result[name+'s'].append(actor_json(add_actor(s,name,body.rider_capacity,p)))
        return result

@app.post('/api/orders',status_code=201)
def post_order(body:schemas.OrderCreate,response:Response,a=Depends(current),key:str|None=Header(None,alias='Idempotency-Key')):
    operations.check('orders',a.id,120)
    result,created=create_order(a,body,key); response.status_code=201 if created else 200; return result
@app.post('/api/orders/{id}/status')
def post_status(id:str,body:schemas.StatusChange,a=Depends(current)): return change_status(a,id,body.status)
@app.get('/api/orders/{id}')
def get_order(id:str,a=Depends(current)):
    with tx() as s:
        o=s.get(Order,id); order_access(a,o); return snapshot(s,o)

@app.post('/api/riders/{id}/location')
def location(id:str,body:schemas.Point,a=Depends(current)):
    operations.check('location',a.id,120)
    rider_access(a,id)
    with tx(True) as s:
        rider=s.get(Actor,id); require(rider and rider.role=='rider',404,'NOT_FOUND','Rider not found')
        t=now(); ins=(sqlite_insert if SQLITE else pg_insert)(Location).values(rider_id=id,lat=body.lat,lng=body.lng,seen_at=t)
        s.execute(ins.on_conflict_do_update(index_elements=['rider_id'],set_={'lat':ins.excluded.lat,'lng':ins.excluded.lng,'seen_at':ins.excluded.seen_at},where=Location.seen_at<=ins.excluded.seen_at))
        return {'rider_id':id,'lat':body.lat,'lng':body.lng,'timestamp':t,'online':True}
@app.get('/api/riders/{id}/offers')
def get_offers(id:str,a=Depends(current)):
    operations.check('offers',a.id,300)
    rider_access(a,id)
    with tx() as s:
        return {'offers':[{'offer_id':o.id,'order_id':o.order_id} for o in s.scalars(select(Offer).where(Offer.rider_id==id,Offer.status=='PENDING',Offer.expires_at>now()).order_by(Offer.created_at))]}
@app.post('/api/riders/{id}/offers/{offerId}/accept')
def post_accept(id:str,offerId:str,a=Depends(current)):
    rider_access(a,id); return accept_offer(id,offerId)

def payment_schema():
    schema=schemas.Payment.model_json_schema()
    schema['properties']['data']=schema.pop('$defs')['PaymentData']
    return schema

@app.post('/api/payments/webhook',openapi_extra={'requestBody':{'required':True,'content':{'application/json':{'schema':payment_schema()}}}})
async def payment(request:Request,signature:str|None=Header(None,alias='X-Signature')):
    require(config.WEBHOOK_SECRET,503,'UNCONFIGURED','Payments disabled')
    raw=bytearray()
    async for chunk in request.stream():
        require(len(raw)+len(chunk)<=65536,413,'BODY_TOO_LARGE','Webhook body too large')
        raw.extend(chunk)
    try:
        match=re.fullmatch(r't=([1-9][0-9]{0,11}), *v1=([a-fA-F0-9]{64})',signature or '')
        require(match and len(request.headers.getlist('X-Signature'))==1,401,'INVALID_SIGNATURE','Malformed signature')
        ts=int(match[1]); sig=match[2].lower()
        expected=hmac.new(config.WEBHOOK_SECRET.encode(),str(ts).encode()+b'.'+raw,hashlib.sha256).hexdigest()
        valid=abs(now()-ts)<=300 and hmac.compare_digest(expected,sig)
    except (AttributeError,ValueError,KeyError,TypeError): valid=False
    require(valid,401,'INVALID_SIGNATURE','Invalid or expired webhook signature')
    try: body=schemas.Payment.model_validate_json(raw)
    except ValidationError: raise ApiError(422,'VALIDATION_ERROR','Invalid payment event')
    return await asyncio.to_thread(process_payment,body)

def process_payment(body):
    with tx(True) as s:
        o=lock(s,Order,body.data.order_id); require(o,404,'NOT_FOUND','Order not found')
        require(not s.get(PaymentEvent,body.id),409,'PAYMENT_REPLAY','Payment event already processed')
        require(o.total==body.data.amount,422,'AMOUNT_MISMATCH','Payment amount differs from order total')
        require(o.status!='CANCELLED',409,'ORDER_CANCELLED','Order is cancelled')
        require(not o.paid,409,'ALREADY_PAID','Order already paid')
        s.add(PaymentEvent(id=body.id,order_id=o.id)); o.paid=True; o.updated_at=now(); emit(s,o)
        return {'received':True,'order_id':o.id,'paid':True}

@app.get('/api/orders/{id}/track',response_class=StreamingResponse,responses={200:{'content':{'text/event-stream':{}}}})
async def track(id:str,request:Request,a=Depends(current),last_event_id:str|None=Header(None,alias='Last-Event-ID')):
    def initial():
        with tx() as s:
            cursor=s.scalar(select(func.max(OrderEvent.id)).where(OrderEvent.order_id==id)) or 0
            o=s.get(Order,id); order_access(a,o)
            return snapshot(s,o),cursor
    first,cursor=await asyncio.to_thread(initial)
    if last_event_id:
        try: cursor=max(0,min(cursor,int(last_event_id)))
        except ValueError: raise ApiError(400,'INVALID_CURSOR','Last-Event-ID must be an integer')
    def updates(cursor):
        with tx() as s:
            o=s.get(Order,id); order_access(a,o); data=snapshot(s,o)
            events=list(s.scalars(select(OrderEvent).where(OrderEvent.order_id==id,OrderEvent.id>cursor).order_by(OrderEvent.id).limit(100)))
            return data,[(e.id,e.payload) for e in events]
    def frame(data,cursor): return f'id: {cursor}\ndata: {json.dumps(data,separators=(",",":"))}\n\n'
    async def stream():
        nonlocal cursor
        previous=first; last=now()
        if not last_event_id: yield frame(first,cursor)
        while now()<a.token_expiry and not await request.is_disconnected():
            data,events=await asyncio.to_thread(updates,cursor)
            for event_id,payload in events:
                cursor=event_id
                # Historical state is retained; location and ETA are current only on snapshots.
                event={**payload,'event_type':'order_update'}; yield frame(event,cursor); last=now()
            if len(events)==100: continue
            if data!=previous or events or last_event_id and previous is first:
                yield frame(data,cursor); previous=data; last=now()
            elif now()-last>15: yield ': heartbeat\n\n'; last=now()
            await asyncio.sleep(1)
    return StreamingResponse(stream(),media_type='text/event-stream',headers={'Cache-Control':'no-cache, no-transform','X-Accel-Buffering':'no'})

@app.post('/api/support/ask')
def support_ask(body:schemas.SupportAsk,a=Depends(current)):
    operations.check('support',a.id,30)
    return support.ask(a,body.order_id,body.question)
