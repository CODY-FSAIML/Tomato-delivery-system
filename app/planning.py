"""Optional two-order route planning and bounded local pressure priority."""
from itertools import permutations
from sqlalchemy import select, or_, func
from .db import Actor, Job, Location, Offer, Order
from . import config


def plan(loc, orders, *, enforce_limits=True):
    from .service import distance
    stops = []
    direct = {}
    for o in orders:
        start = (loc.lat, loc.lng)
        pickup = (o.pickup_lat, o.pickup_lng)
        end = (o.delivery_lat, o.delivery_lng)
        if o.status == 'PICKED_UP':
            direct[o.id] = distance(*start, *end)
        else:
            stops.append((o.id, 'pickup', pickup))
            direct[o.id] = distance(*start, *pickup) + distance(*pickup, *end)
        stops.append((o.id, 'drop', end))
    best = None
    for route in permutations(stops):
        point = (loc.lat, loc.lng)
        picked = {o.id for o in orders if o.status == 'PICKED_UP'}
        arrivals = {}
        length = 0
        for oid, action, target in route:
            length += distance(*point, *target)
            point = target
            if action == 'pickup':
                picked.add(oid)
            elif oid not in picked:
                break
            else:
                extra = length - direct[oid]
                if enforce_limits and (extra > config.MAX_DETOUR_KM or extra*75/config.ETA_SPEED_KMH > config.MAX_DELAY_MIN):
                    break
                arrivals[oid] = length
        else:
            if best is None or length < best[0]:
                best = length, arrivals, route
    return best


def companions(s, rid, oid, reservations=False):
    linked = Order.rider_id == rid
    if reservations:
        linked = or_(linked, Order.id.in_(select(Offer.order_id).where(
            Offer.rider_id == rid, Offer.status == 'PENDING')))
    return list(s.scalars(select(Order).where(linked, Order.id != oid,
                        Order.status.in_(['READY','PICKED_UP'])).limit(2)))


def compatible(s, rider, loc, order):
    if not config.BATCH_ROUTES or not (rider.active + rider.reserved):
        return True
    others = companions(s, rider.id, order.id, True)
    return len(others) == 1 and plan(loc, [order, others[0]]) is not None


def zone_id(lat,lng):
    return int((lat+90)*50+1e-8), int((lng+180)*50+1e-8)


def in_zone(lat,lng,zone):
    return (func.floor((lat+90)*50+1e-8)==zone[0],
            func.floor((lng+180)*50+1e-8)==zone[1])


def due_job(s, t):
    base = select(Job).where(Job.due_at <= t).order_by(Job.due_at, Job.order_id)
    if config.SURGE:
        rows = s.execute(select(Job.order_id, Job.due_at, Order.pickup_lat, Order.pickup_lng)
                         .join(Order, Order.id==Job.order_id).where(Job.due_at<=t)
                         .order_by(Job.due_at, Job.order_id).limit(16)).all()
        # A common score cannot change the order of jobs within one zone.
        zones = {zone_id(row.pickup_lat,row.pickup_lng) for row in rows}
        if len(zones)>1 and t-rows[0].due_at < config.SURGE_WINDOW:
            pressure = {}
            for row in rows:
                zone = zone_id(row.pickup_lat,row.pickup_lng)
                if zone in pressure:
                    continue
                demand = s.scalar(select(func.count()).select_from(Order).where(
                    Order.status=='READY', Order.rider_id.is_(None),
                    *in_zone(Order.pickup_lat,Order.pickup_lng,zone)))
                free = s.scalar(select(func.sum(Actor.capacity-Actor.active-Actor.reserved))
                    .join(Location,Location.rider_id==Actor.id).where(Actor.role=='rider',
                    Location.seen_at>t-config.OFFLINE_SECONDS,*in_zone(Location.lat,Location.lng,zone))) or 0
                pressure[zone] = demand/(demand+free+1)
            def priority(row):
                zone = zone_id(row.pickup_lat,row.pickup_lng)
                return row.due_at-config.SURGE_WINDOW*pressure[zone]
            winner = min(rows,key=priority)
            job = s.scalar(select(Job).where(Job.order_id==winner.order_id,
                           Job.due_at<=t).with_for_update(skip_locked=True))
            if job is not None:
                return job
    return s.scalar(base.limit(1).with_for_update(skip_locked=True))
