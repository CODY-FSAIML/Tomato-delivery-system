"""Minimal evaluation smoke. Leaves one cancelled order and two evaluation actors."""
import asyncio
import json
import time
import uuid
import httpx

BASE='https://tomato-live-drh8f8f8e5bbgxdf.austriaeast-01.azurewebsites.net'


async def main():
    async with httpx.AsyncClient(base_url=BASE,timeout=35) as c:
        response=await c.post('/api/eval/actors',json=dict(riders=0,restaurants=1,customers=1,
                              near=dict(lat=21.2,lng=81.3),rider_capacity=1))
        response.raise_for_status()
        actors=response.json()
        auth={'Authorization':'Bearer '+actors['customers'][0]['token']}
        response=await c.post('/api/orders',headers={**auth,'Idempotency-Key':str(uuid.uuid4())},
                              json=dict(restaurant_id=actors['restaurants'][0]['id'],total=1))
        response.raise_for_status()
        path='/api/orders/'+response.json()['id']
        async def cancel():
            result=await c.post(path+'/status',headers=auth,json=dict(status='CANCELLED'))
            result.raise_for_status()
        cancelled=False
        try:
            start=time.monotonic()
            async with c.stream('GET',path+'/track',headers=auth) as stream:
                stream.raise_for_status()
                beats=0
                async for line in stream.aiter_lines():
                    if line.startswith('data: '):
                        state=json.loads(line[6:])['status']
                        print(state,round(time.monotonic()-start,3),flush=True)
                        if state=='CANCELLED':
                            assert cancelled and beats>=4
                            return
                    if line.startswith(':'):
                        beats+=1
                        if beats==4:
                            start=time.monotonic()
                            await cancel()
                            cancelled=True
            raise AssertionError('Stream ended early')
        finally:
            if not cancelled:
                await cancel()


if __name__=='__main__':
    asyncio.run(asyncio.wait_for(main(),110))
