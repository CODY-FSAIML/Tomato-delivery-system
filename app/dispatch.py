import logging, math, threading
from sqlalchemy import select, text, or_, and_
from .db import Actor, Location, Order, Offer, Job, tx, lock, now, SQLITE
from .service import distance, pending, release_offer
from . import config, operations, planning
log=logging.getLogger(__name__)

NEAREST_SQL = '''SELECT l.rider_id FROM rider_locations l JOIN actors a ON a.id=l.rider_id
          WHERE l.seen_at > :fresh AND a.role='rider' AND a.active+a.reserved<a.capacity
          AND ST_DWithin(ST_SetSRID(ST_MakePoint(l.lng,l.lat),4326)::geography, ST_SetSRID(ST_MakePoint(:lng,:lat),4326)::geography,:meters,false)
          ORDER BY ST_SetSRID(ST_MakePoint(l.lng,l.lat),4326)::geography <-> ST_SetSRID(ST_MakePoint(:lng,:lat),4326)::geography'''

# First probe the nearest fresh location with a GiST KNN scan. A full
# eligible search remains necessary when the nearest is full or locked.
PROBE_SQL = '''SELECT rider_id FROM rider_locations
    WHERE seen_at > :fresh
    ORDER BY ST_SetSRID(ST_MakePoint(lng,lat),4326)::geography
         <-> ST_SetSRID(ST_MakePoint(:lng,:lat),4326)::geography
    LIMIT 1'''


def ranked_candidates(s,o,tried):
    probe=None
    if not SQLITE and not tried:
        probe=s.scalar(text(PROBE_SQL),dict(fresh=now()-config.OFFLINE_SECONDS,
                       lat=o.pickup_lat,lng=o.pickup_lng))
        if probe:
            yield probe
    ids=candidates(s,o,now())
    yield from (r for r in ids if r!=probe and r not in tried)
    yield from (r for r in ids if r in tried and tried[r]+config.OFFER_TTL<=now())


def candidates(s,o,t):
    # Exact indexed PostGIS range + distance in production, bounding box + Haversine in SQLite.
    if not SQLITE:
        rows=s.execute(text(NEAREST_SQL),{'fresh':t-config.OFFLINE_SECONDS,'lat':o.pickup_lat,'lng':o.pickup_lng,'meters':config.RADIUS_KM*1000})
        return [r[0] for r in rows]
    delta=config.RADIUS_KM/110; lngdelta=min(180,delta/max(0.001,abs(math.cos(math.radians(o.pickup_lat)))))
    q=select(Location).join(Actor,Actor.id==Location.rider_id).where(Location.seen_at>t-config.OFFLINE_SECONDS,Actor.role=='rider',Actor.active+Actor.reserved<Actor.capacity,Location.lat.between(o.pickup_lat-delta,o.pickup_lat+delta))
    lo,hi=o.pickup_lng-lngdelta,o.pickup_lng+lngdelta
    if lo< -180: q=q.where(or_(Location.lng>=lo+360,Location.lng<=hi))
    elif hi>180: q=q.where(or_(Location.lng>=lo,Location.lng<=hi-360))
    else: q=q.where(Location.lng.between(lo,hi))
    ranked=[(distance(o.pickup_lat,o.pickup_lng,l.lat,l.lng),l.rider_id) for l in s.scalars(q)]
    return [rid for km,rid in sorted(ranked) if km<=config.RADIUS_KM]

def process_one():
    with tx(True) as s:
        t=now(); job=planning.due_job(s,t)
        if job is None: return False
        o=lock(s,Order,job.order_id)
        if o.status!='READY' or o.rider_id is not None:
            s.delete(job); return True
        offer=pending(s,o.id)
        if offer:
            if offer.expires_at>now(): job.due_at=offer.expires_at; return True
            release_offer(s,offer,'EXPIRED')
        # Prioritize never-tried riders, then only retry past riders after a cooldown.
        tried={}
        for previous in s.scalars(select(Offer).where(Offer.order_id==o.id)):
            tried[previous.rider_id]=max(tried.get(previous.rider_id,0),previous.expires_at)
        for rid in ranked_candidates(s,o,tried):
            rider=s.scalar(select(Actor).where(Actor.id==rid).with_for_update(skip_locked=True).execution_options(populate_existing=True))
            if not rider or rider.role!='rider' or rider.active+rider.reserved>=rider.capacity: continue
            loc=s.get(Location,rid,populate_existing=True)
            if not loc or now()-loc.seen_at>=config.OFFLINE_SECONDS or distance(o.pickup_lat,o.pickup_lng,loc.lat,loc.lng)>config.RADIUS_KM: continue
            if not planning.compatible(s,rider,loc,o): continue
            rider.reserved+=1; expires=now()+config.OFFER_TTL
            s.add(Offer(order_id=o.id,rider_id=rid,expires_at=expires)); job.due_at=expires
            return True
        age=max(0,now()-o.ready_at)
        job.due_at=now()+config.RETRY_SECONDS * min(4,1+int(age//30))
        return True

def run(stop:threading.Event):
    while not stop.is_set():
        try:
            if not process_one(): stop.wait(config.POLL_SECONDS)
        except Exception:
            operations.count("worker_failures")
            log.error('Dispatch transaction failed, retrying'); stop.wait(0.5)

if __name__=='__main__':
    from .db import init_db
    import signal
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    init_db(); run(stop)
