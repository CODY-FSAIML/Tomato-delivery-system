import os, tempfile, time, json, hashlib, hmac, uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
os.environ.setdefault('DATABASE_URL','sqlite:///'+str(Path(tempfile.mkdtemp())/'test.db'))
os.environ['ENABLE_EVAL']='true'; os.environ['RUN_WORKER']='false'
from fastapi.testclient import TestClient
from app.main import app
from app import dispatch, config
from app.db import tx, Actor, Offer, Job, Location, Order, now
from sqlalchemy import select
import pytest

@pytest.fixture(scope='module')
def client():
    with TestClient(app) as c: yield c

def headers(a): return {'Authorization':'Bearer '+a['token']}
def actors(c,riders=2,capacity=1,customers=1):
    r=c.post('/api/eval/actors',json={'riders':riders,'restaurants':1,'customers':customers,'near':{'lat':21.2,'lng':81.3},'rider_capacity':capacity}); assert r.status_code==200,r.text; return r.json()
def order(c,a,key=None,customer=0):
    r=c.post('/api/orders',headers={**headers(a['customers'][customer]),'Idempotency-Key':key or str(uuid.uuid4())},json={'restaurant_id':a['restaurants'][0]['id'],'total':100,'delivery':{'lat':21.21,'lng':81.31}}); assert r.status_code in (200,201),r.text; return r.json()['id']
def pay(c,oid,event=None,amount=100,secret=None):
    body=json.dumps({'id':event or str(uuid.uuid4()),'type':'payment.succeeded','data':{'order_id':oid,'amount':amount}},separators=(',',':')); t=str(int(time.time())); sig=hmac.new((secret or config.WEBHOOK_SECRET).encode(),(t+'.'+body).encode(),hashlib.sha256).hexdigest(); return c.post('/api/payments/webhook',content=body,headers={'X-Signature':f't={t},v1={sig}','Content-Type':'application/json'})
def status(c,a,oid,target): return c.post(f'/api/orders/{oid}/status',headers=headers(a),json={'status':target})
def ready(c,a,oid):
    assert pay(c,oid).status_code==200
    for x in ['ACCEPTED','READY']: assert status(c,a['restaurants'][0],oid,x).status_code==200

def offers(c,r): return c.get(f'/api/riders/{r["id"]}/offers',headers=headers(r)).json()['offers']
def accept(c,r,offer): return c.post(f'/api/riders/{r["id"]}/offers/{offer}/accept',headers=headers(r))
def drain(n=100):
    for _ in range(n):
        if not dispatch.process_one(): break

def isolate_riders():
    with tx(True) as s:
        for l in s.scalars(select(Location)): l.seen_at=0

def test_idempotency_and_payment(client):
    a=actors(client,0); key=str(uuid.uuid4())
    with ThreadPoolExecutor(8) as ex: ids=list(ex.map(lambda _:order(client,a,key),range(8)))
    assert len(set(ids))==1; oid=ids[0]
    assert status(client,a['restaurants'][0],oid,'ACCEPTED').status_code==409
    assert status(client,a['restaurants'][0],oid,'READY').status_code==409
    assert pay(client,oid,secret='forged').status_code==401
    assert pay(client,oid,amount=99).status_code==422
    event=str(uuid.uuid4()); assert pay(client,oid,event).status_code==200; assert pay(client,oid,event).status_code==409
    assert status(client,a['restaurants'][0],oid,'ACCEPTED').status_code==200
    assert client.get(f'/api/orders/{oid}').status_code==401
    b=actors(client,0); assert client.get(f'/api/orders/{oid}',headers=headers(b['customers'][0])).status_code==403

def test_nearest_timeout_offline_and_retry(client,monkeypatch):
    isolate_riders(); monkeypatch.setattr(config,'OFFER_TTL',.15)
    a=actors(client,3); r1,r2,r3=a['riders']
    for r,lat in [(r1,21.2001),(r2,21.202),(r3,21.2)]: assert client.post(f'/api/riders/{r["id"]}/location',headers=headers(r),json={'lat':lat,'lng':81.3}).status_code==200
    with tx(True) as s: s.get(Location,r3['id']).seen_at=now()-61
    oid=order(client,a); ready(client,a,oid); drain()
    first=offers(client,r1)[0]; assert first['order_id']==oid and not offers(client,r2) and not offers(client,r3)
    time.sleep(.18); assert accept(client,r1,first['offer_id']).status_code==409
    drain(); second=offers(client,r2)[0]; assert second['order_id']==oid
    assert accept(client,r2,second['offer_id']).status_code==200
    assert accept(client,r1,first['offer_id']).status_code==409
    assert status(client,r2,oid,'PICKED_UP').status_code==200
    data=client.get(f'/api/orders/{oid}',headers=headers(a['customers'][0])).json(); assert data['eta_minutes'] is not None
    assert status(client,r2,oid,'DELIVERED').status_code==200
    with tx() as s: assert s.get(Actor,r2['id']).active==0 and s.get(Actor,r1['id']).reserved==0

def test_parallel_dispatch_capacity_and_accept(client):
    isolate_riders(); a=actors(client,5,2); ids=[order(client,a) for _ in range(16)]
    for oid in ids: ready(client,a,oid)
    with ThreadPoolExecutor(8) as ex: list(ex.map(lambda _:drain(8),range(8)))
    pending=[(r,o) for r in a['riders'] for o in offers(client,r)]
    assert len(pending)==10 and len({o['order_id'] for _,o in pending})==10
    with ThreadPoolExecutor(12) as ex: results=list(ex.map(lambda pair:accept(client,pair[0],pair[1]['offer_id']).status_code,pending*3))
    assert all(x==200 for x in results)
    with tx() as s:
        for r in a['riders']:
            actor=s.get(Actor,r['id']); assert actor.active==2 and actor.reserved==0
        assigned=list(s.scalars(select(Order).where(Order.id.in_(ids),Order.rider_id.is_not(None)))); assert len(assigned)==10
        accepted=list(s.scalars(select(Offer).where(Offer.order_id.in_(ids),Offer.status=='ACCEPTED'))); assert len(accepted)==10
    r,o=pending[0]; response=client.post('/api/support/ask',headers=headers(a['customers'][0]),json={'order_id':o['order_id'],'question':'why is it late?'}); assert response.status_code==200; assert response.json()['status']=='READY'; assert response.json()['delay_reason']=='AWAITING_PICKUP'
    for r,o in pending:
        assert status(client,r,o['order_id'],'PICKED_UP').status_code==200; assert status(client,r,o['order_id'],'DELIVERED').status_code==200

def test_cancel_releases_reservation(client):
    isolate_riders(); a=actors(client,1); oid=order(client,a); ready(client,a,oid)
    # Clear old unassigned jobs from other isolated scenarios before dispatching.
    with tx(True) as s:
        for j in s.scalars(select(Job).where(Job.order_id!=oid)): s.delete(j)
    drain(); r=a['riders'][0]; offer=offers(client,r)[0]
    assert status(client,a['restaurants'][0],oid,'CANCELLED').status_code==200
    assert accept(client,r,offer['offer_id']).status_code==409
    with tx() as s: assert s.get(Actor,r['id']).reserved==0
