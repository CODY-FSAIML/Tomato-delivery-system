"""Run against a fresh evaluation instance: python scripts/simulate.py --orders 200 --riders 100."""
import argparse, asyncio, hashlib, hmac, json, os, random, time, uuid
from collections import Counter
import httpx

def percentiles(samples):
    values=sorted(samples)
    return {f'p{p}':round(values[round((len(values)-1)*p/100)],2) if values else None
            for p in (50,95,99)}


async def main(args):
    random.seed(args.seed)
    requests,dispatch_ms,sse_ms=[],[],[]
    paid,ready=set(),set()
    watches=[]
    api_errors=[]
    started=time.monotonic()
    limit=asyncio.Semaphore(args.concurrency)
    async with httpx.AsyncClient(base_url=args.url,timeout=30,limits=httpx.Limits(max_connections=100,max_keepalive_connections=60,keepalive_expiry=2)) as c:
        async def req(method,path,actor=None,**kwargs):
            headers=kwargs.pop('headers',{}).copy()
            if actor: headers['Authorization']='Bearer '+actor['token']
            async with limit:
                start=time.monotonic()
                try:
                    r=await c.request(method,path,headers=headers,**kwargs)
                    r.raise_for_status()
                    return r.json()
                except httpx.HTTPError as exc:
                    code=type(exc).__name__
                    if isinstance(exc,httpx.HTTPStatusError):
                        code=str(exc.response.status_code)
                        try:
                            code+=' '+exc.response.json()['error']['code']
                        except (KeyError,TypeError,ValueError):
                            pass
                    api_errors.append(code)
                    raise
                finally:
                    requests.append((time.monotonic()-start)*1000)

        async def watch(oid,customer):
            async with c.stream('GET',f'/api/orders/{oid}/track',
                                headers={'Authorization':'Bearer '+customer['token'],'Last-Event-ID':'0'}) as stream:
                stream.raise_for_status()
                async for line in stream.aiter_lines():
                    if line.startswith('data: '):
                        event=json.loads(line[6:])
                        if event['id']!=oid:
                            raise ValueError('Wrong order in stream')
                        if event['status']=='READY' and event.get('event_type')=='order_update':
                            sse_ms.append((time.time()-event['updated_at'])*1000)
                            return
                raise ValueError('Missing SSE event')
        actors=await req('POST','/api/eval/actors',json={'riders':args.riders,'restaurants':5,'customers':min(args.orders,50),'near':{'lat':21.2,'lng':81.3},'rider_capacity':args.capacity})
        stop=asyncio.Event(); orders={}; assignments={}; delivered=set(); errors=[]; active=Counter(); peak=Counter()
        async def rider_loop(rider):
            rid=rider['id']; lat=21.2+random.uniform(-.015,.015); lng=81.3+random.uniform(-.015,.015); last=0
            async def deliver(oid):
                try:
                    await req('POST',f'/api/orders/{oid}/status',rider,json={'status':'PICKED_UP'})
                    await asyncio.sleep(args.delivery_seconds)
                    await req('POST',f'/api/orders/{oid}/status',rider,json={'status':'DELIVERED'}); delivered.add(oid)
                except Exception as e: errors.append(f'delivery {oid}: {e}')
                finally: active[rid]-=1
            deliveries=set()
            try:
                while not stop.is_set():
                    if time.monotonic()-last>=5:
                        lat+=random.uniform(-.0005,.0005); lng+=random.uniform(-.0005,.0005)
                        await req('POST',f'/api/riders/{rid}/location',rider,json={'lat':lat,'lng':lng}); last=time.monotonic()
                    offers=(await req('GET',f'/api/riders/{rid}/offers',rider))['offers']
                    for offer in offers:
                        oid=offer['order_id']
                        if oid in assignments and assignments[oid]==rid: continue
                        try: assigned=await req('POST',f'/api/riders/{rid}/offers/{offer["offer_id"]}/accept',rider)
                        except httpx.HTTPStatusError as e:
                            if e.response.status_code==409: continue
                            raise
                        if oid in assignments and assignments[oid]!=rid: errors.append(f'double assignment {oid}')
                        dispatch_ms.append((assigned['updated_at']-assigned['ready_at'])*1000)
                        assignments[oid]=rid; active[rid]+=1; peak[rid]=max(peak[rid],active[rid])
                        if active[rid]>rider['capacity']: errors.append(f'capacity exceeded {rid}')
                        task=asyncio.create_task(deliver(oid)); deliveries.add(task); task.add_done_callback(deliveries.discard)
                    await asyncio.sleep(.7+random.random()*.3)
            except Exception as e: errors.append(f'rider {rid}: {e}')
            finally: await asyncio.gather(*deliveries,return_exceptions=True)
        workers=[asyncio.create_task(rider_loop(r)) for r in actors['riders']]
        sem=asyncio.Semaphore(min(15,args.concurrency))
        async def make(i):
            if args.spread_seconds: await asyncio.sleep(i*args.spread_seconds/max(1,args.orders-1))
            async with sem:
                customer=actors['customers'][i%len(actors['customers'])]; restaurant=actors['restaurants'][i%5]
                try:
                    order=await req('POST','/api/orders',customer,headers={'Idempotency-Key':str(uuid.uuid4())},json={'restaurant_id':restaurant['id'],'total':150,'delivery':{'lat':21.2+random.uniform(-.02,.02),'lng':81.3+random.uniform(-.02,.02)}})
                    oid=order['id']; orders[oid]=customer
                    if i<3: watches.append(asyncio.create_task(asyncio.wait_for(watch(oid,customer),45)))
                    raw=json.dumps({'id':str(uuid.uuid4()),'type':'payment.succeeded','data':{'order_id':oid,'amount':150}},separators=(',',':')); t=str(int(time.time())); sig=hmac.new(args.secret.encode(),(t+'.'+raw).encode(),hashlib.sha256).hexdigest()
                    await req('POST','/api/payments/webhook',content=raw,headers={'Content-Type':'application/json','X-Signature':f't={t},v1={sig}'})
                    paid.add(oid)
                    for status in ['ACCEPTED','READY']: await req('POST',f'/api/orders/{oid}/status',restaurant,json={'status':status})
                    ready.add(oid)
                except Exception as e: errors.append(f'order {i}: {e}')
        await asyncio.gather(*(make(i) for i in range(args.orders)))
        deadline=time.monotonic()+args.drain_seconds
        while not ready.issubset(delivered) and time.monotonic()<deadline: await asyncio.sleep(.5)
        stop.set(); await asyncio.gather(*workers)
        for outcome in await asyncio.gather(*watches,return_exceptions=True):
            if isinstance(outcome,BaseException): errors.append('SSE '+type(outcome).__name__)
        states=Counter()
        for oid,customer in orders.items():
            try: states[(await req('GET',f'/api/orders/{oid}',customer))['status']]+=1
            except Exception as e: errors.append(f'check {oid}: {e}')
        result={'created':len(orders),'assigned':len(assignments),'delivered':len(delivered),'statuses':dict(states),'max_observed_rider_load':max(peak.values(),default=0),'elapsed_seconds':round(time.monotonic()-started,2),'errors':errors}
        result.update(paid=len(paid),ready=len(ready),unassigned=len(set(orders)-assignments.keys()),
                      duplicate_assignments=sum(e.startswith('double') for e in errors),
                      capacity_violations=sum(e.startswith('capacity') for e in errors),
                      api_errors=len(api_errors),error_counts=dict(Counter(api_errors)),dispatch_ms=percentiles(dispatch_ms),
                      request_ms=percentiles(requests),sse_ready_ms=percentiles(sse_ms),
                      sse_samples=len(sse_ms),request_count=len(requests),seed=args.seed,
                      delivery_seconds=args.delivery_seconds,spread_seconds=args.spread_seconds,
                      offer_timeouts=None)
        print(json.dumps(result,indent=2)); return 0 if len(delivered)==args.orders and not errors and not api_errors and states['DELIVERED']==args.orders else 1

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--url',default='http://localhost:8000'); p.add_argument('--orders',type=int,default=200); p.add_argument('--riders',type=int,default=100); p.add_argument('--spread-seconds',type=float,default=0); p.add_argument('--delivery-seconds',type=float,default=1); p.add_argument('--drain-seconds',type=float,default=90); p.add_argument('--secret',default=os.getenv('WEBHOOK_SECRET','whsec_aiopen_r2_test')); p.add_argument('--capacity',type=int,default=2)
    p.add_argument('--seed',type=int,default=42)
    p.add_argument('--concurrency',type=int,default=24)
    args=p.parse_args(); assert args.concurrency>0 and args.orders>0 and args.riders>0; raise SystemExit(asyncio.run(main(args)))
