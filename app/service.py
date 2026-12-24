import math, hashlib, json
from decimal import Decimal
from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError
from .db import Actor, Location, Order, Offer, Job, OrderEvent, tx, lock, now
from .auth import order_access, role
from .errors import require, ApiError
from . import config, planning, operations

TERMINAL={'DELIVERED','CANCELLED'}
NEXT={'PLACED':'ACCEPTED','ACCEPTED':'READY','READY':'PICKED_UP','PICKED_UP':'DELIVERED'}

def distance(lat1,lng1,lat2,lng2):
    a,b=math.radians(lat1),math.radians(lat2)
    dlat=b-a; dlng=math.radians(lng2-lng1)
    h=math.sin(dlat/2)**2+math.cos(a)*math.cos(b)*math.sin(dlng/2)**2
    return 6371*2*math.asin(math.sqrt(min(1,max(0,h))))

def serialize(o):
    return {'id':o.id,'status':o.status,'total':float(o.total),'customer_id':o.customer_id,'restaurant_id':o.restaurant_id,'rider_id':o.rider_id,'paid':o.paid,'payment_status':'PAID' if o.paid else 'PENDING','pickup':{'lat':o.pickup_lat,'lng':o.pickup_lng},'delivery':{'lat':o.delivery_lat,'lng':o.delivery_lng},'created_at':o.created_at,'updated_at':o.updated_at,'ready_at':o.ready_at,'items':o.items}

def emit(s,o):
    s.flush(); s.add(OrderEvent(order_id=o.id,payload=serialize(o)))

def snapshot(s,o):
    data=serialize(o); loc=s.get(Location,o.rider_id) if o.rider_id and o.status not in TERMINAL else None
    online=bool(loc and now()-loc.seen_at<config.OFFLINE_SECONDS)
    point={'lat':loc.lat,'lng':loc.lng,'timestamp':loc.seen_at} if loc else None
    eta=None
    if o.status=='DELIVERED': eta=0
    elif online and o.status not in TERMINAL:
        km=distance(loc.lat,loc.lng,o.delivery_lat,o.delivery_lng) if o.status=='PICKED_UP' else distance(loc.lat,loc.lng,o.pickup_lat,o.pickup_lng)+distance(o.pickup_lat,o.pickup_lng,o.delivery_lat,o.delivery_lng)
        if config.BATCH_ROUTES:
            others=planning.companions(s,o.rider_id,o.id)
            if len(others)==1:
                route=planning.plan(loc,[o,others[0]])
                if route:
                    km=route[1][o.id]
                    data['route_stops']=[action for _,action,_ in route[2]]
        eta=max(0,round(km*1.25/config.ETA_SPEED_KMH*60))
    data.update({'location':point,'rider_location':point,'rider_online':online,'eta_minutes':eta,'eta_seconds':eta*60 if eta is not None else None,'eta':eta,'eta_method':'distance_estimate' if eta is not None else None})
    return data

def create_order(a,body,key):
    role(a,'customer'); require(key and len(key)<=200,400,'IDEMPOTENCY_KEY_REQUIRED','Idempotency-Key (1–200 characters) required')
    canonical = body.model_dump(mode='json')
    if body.total is not None:
        canonical['total'] = format(body.total, '.2f')
    for item, encoded in zip(body.items, canonical['items']):
        if item.price is not None:
            encoded['price'] = format(item.price, '.2f')
    fingerprint=hashlib.sha256(json.dumps(canonical,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    # Lock the customer to serialize duplicate creates (unique constraint is the second barrier).
    with tx(True) as s:
        customer=lock(s,Actor,a.id)
        old=s.scalar(select(Order).where(Order.customer_id==a.id,Order.idem_key==key))
        if old:
            require(old.request_hash==fingerprint,409,'IDEMPOTENCY_CONFLICT','Key already used for a different request'); return serialize(old),False
        r=s.get(Actor,body.restaurant_id); require(r and r.role=='restaurant',404,'RESTAURANT_NOT_FOUND','Restaurant not found')
        if r.lat is not None: p=(r.lat,r.lng)
        elif body.pickup: p=(body.pickup.lat,body.pickup.lng)
        else: raise ApiError(422,'PICKUP_REQUIRED','Restaurant pickup coordinates required')
        if body.delivery: d=(body.delivery.lat,body.delivery.lng)
        elif customer.lat is not None: d=(customer.lat,customer.lng)
        else: raise ApiError(422,'DELIVERY_REQUIRED','Delivery coordinates required')
        calculated=sum((i.price*i.quantity for i in body.items if i.price is not None),Decimal(0))
        if body.items and all(i.price is not None for i in body.items):
            total=calculated; require(body.total is None or body.total==total,422,'TOTAL_MISMATCH','Item total differs from total')
        else: total=body.total
        require(total is not None and total>0 and total<Decimal('1000000000000'),422,'TOTAL_REQUIRED','Positive total or priced items required')
        o=Order(customer_id=a.id,restaurant_id=r.id,total=total,items=[i.model_dump(mode='json') for i in body.items],pickup_lat=p[0],pickup_lng=p[1],delivery_lat=d[0],delivery_lng=d[1],idem_key=key,request_hash=fingerprint)
        s.add(o); emit(s,o); return serialize(o),True

def pending(s,oid): return s.scalar(select(Offer).where(Offer.order_id==oid,Offer.status=='PENDING'))

def release_offer(s,offer,why):
    rider=lock(s,Actor,offer.rider_id); rider.reserved-=1; offer.status=why
    s.flush()

def change_status(a,oid,target):
    with tx(True) as s:
        o=lock(s,Order,oid); order_access(a,o)
        allowed={'ACCEPTED':('restaurant',),'READY':('restaurant',),'PICKED_UP':('rider',),'DELIVERED':('rider',),'CANCELLED':('customer','restaurant','admin')}
        require(target in allowed,409,'ILLEGAL_TRANSITION','Cannot transition back to PLACED')
        role(a,*allowed[target])
        if target=='CANCELLED':
            permitted={'PLACED','ACCEPTED'} if a.role=='customer' else {'PLACED','ACCEPTED','READY'}
            require(o.status in permitted,409,'ILLEGAL_TRANSITION','Order cannot be cancelled at this stage')
            offer=pending(s,oid)
            if offer: release_offer(s,offer,'CANCELLED')
            if o.rider_id: lock(s,Actor,o.rider_id).active-=1
        else:
            require(NEXT.get(o.status)==target,409,'ILLEGAL_TRANSITION',f'Cannot transition {o.status} to {target}')
            if target=='ACCEPTED': require(o.paid,409,'PAYMENT_REQUIRED','Payment has not succeeded')
            if target=='PICKED_UP': require(o.rider_id is not None,409,'RIDER_REQUIRED','Order has no assigned rider')
            if target=='DELIVERED': lock(s,Actor,o.rider_id).active-=1
        o.status=target; o.updated_at=now()
        if target=='READY':
            o.ready_at=now(); s.add(Job(order_id=o.id,due_at=now()))
        emit(s,o); return serialize(o)

def accept_offer(rid,offerid):
    with tx(True) as s:
        offer=s.get(Offer,offerid); require(offer and offer.rider_id==rid,404,'OFFER_NOT_FOUND','Offer not found')
        o=lock(s,Order,offer.order_id)
        s.refresh(offer)
        if offer.status=='ACCEPTED' and o.rider_id==rid: return serialize(o)
        require(offer.status=='PENDING' and offer.expires_at>now(),409,'OFFER_EXPIRED','Offer is no longer available')
        require(o.status=='READY' and o.rider_id is None,409,'ORDER_UNAVAILABLE','Order already assigned or unavailable')
        rider=lock(s,Actor,rid); loc=s.get(Location,rid)
        require(offer.expires_at>now(),409,'OFFER_EXPIRED','Offer expired while accepting')
        require(loc and now()-loc.seen_at<config.OFFLINE_SECONDS,409,'RIDER_OFFLINE','Rider is offline')
        require(rider.reserved>0 and rider.active<rider.capacity,409,'CAPACITY','Rider capacity unavailable')
        if config.BATCH_ROUTES and rider.active+rider.reserved>1:
            require(planning.compatible(s,rider,loc,o),409,'DETOUR','Route no longer compatible')
            require(offer.expires_at>now(),409,'OFFER_EXPIRED','Offer expired during planning')
        rider.reserved-=1; rider.active+=1; offer.status='ACCEPTED'; o.rider_id=rid; o.updated_at=now(); emit(s,o)
        result=serialize(o)
    operations.count('assignments')
    operations.count('assignment_ms_total',round(1000*(result['updated_at']-result['ready_at']),2))
    return result
