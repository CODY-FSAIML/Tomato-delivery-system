"""Verify actual SSE frames on an empty running evaluation instance."""
import argparse, asyncio, json, time, hmac, hashlib, uuid, os
import httpx

async def main(url):
    async with httpx.AsyncClient(base_url=url,timeout=15) as c:
        async def post(path,body=None,actor=None,headers=None,raw=None):
            headers=dict(headers or {})
            if actor: headers['Authorization']='Bearer '+actor['token']
            r=await c.post(path,json=body,content=raw,headers=headers); r.raise_for_status(); return r.json()
        a=await post('/api/eval/actors',{'riders':1,'restaurants':1,'customers':1,'near':{'lat':21.2,'lng':81.3},'rider_capacity':2}); rider=a['riders'][0]; restaurant=a['restaurants'][0]; customer=a['customers'][0]
        oid=(await post('/api/orders',{'restaurant_id':restaurant['id'],'total':100,'delivery':{'lat':21.22,'lng':81.32}},customer,{'Idempotency-Key':str(uuid.uuid4())}))['id']
        raw=json.dumps({'id':str(uuid.uuid4()),'type':'payment.succeeded','data':{'order_id':oid,'amount':100}}); t=str(int(time.time())); sig=hmac.new(os.getenv('WEBHOOK_SECRET','whsec_aiopen_r2_test').encode(),(t+'.'+raw).encode(),hashlib.sha256).hexdigest()
        await post('/api/payments/webhook',headers={'X-Signature':f't={t},v1={sig}','Content-Type':'application/json'},raw=raw)
        async def action():
            await asyncio.sleep(.3)
            for status in ['ACCEPTED','READY']: await post(f'/api/orders/{oid}/status',{'status':status},restaurant)
            for _ in range(30):
                result=await c.get(f'/api/riders/{rider["id"]}/offers',headers={'Authorization':'Bearer '+rider['token']}); result.raise_for_status(); offers=result.json()['offers']
                if offers: break
                await asyncio.sleep(.2)
            else: raise RuntimeError('No offer')
            await post(f'/api/riders/{rider["id"]}/offers/{offers[0]["offer_id"]}/accept',actor=rider)
            await post(f'/api/orders/{oid}/status',{'status':'PICKED_UP'},rider)
            await post(f'/api/riders/{rider["id"]}/location',{'lat':21.21,'lng':81.31},rider)
        task=asyncio.create_task(action()); statuses=set()
        async with c.stream('GET',f'/api/orders/{oid}/track',headers={'Authorization':'Bearer '+customer['token']}) as stream:
            stream.raise_for_status()
            async for line in stream.aiter_lines():
                if not line.startswith('data: '): continue
                data=json.loads(line[6:]); statuses.add(data['status'])
                if data['status']=='PICKED_UP' and data.get('location',{} ) and data['location']['lat']==21.21:
                    assert data['eta_minutes'] is not None; break
        await task
        async with c.stream('GET', f'/api/orders/{oid}/track',headers={'Authorization':'Bearer '+customer['token'],'Last-Event-ID':'0'}) as replay:
            replay.raise_for_status()
            async for line in replay.aiter_lines():
                if line.startswith('data: '):
                    assert json.loads(line[6:])['status']=='PLACED'
                    break
            else:
                raise AssertionError('Replay missing')
        await post(f'/api/orders/{oid}/status',{'status':'DELIVERED'},rider)
        assert {'PLACED','ACCEPTED','READY','PICKED_UP'}<=statuses; print('SSE smoke passed: status history, updated rider coordinates and ETA.')
if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--url',default='http://localhost:8000'); asyncio.run(main(p.parse_args().url))
