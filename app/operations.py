"""Bounded process-local quotas and operational counters."""
import logging
import threading
import time
from collections import Counter, OrderedDict
from sqlalchemy import select, func
from . import config
from .db import Actor, Job, Offer, Location, Order, tx, now
from .errors import ApiError

guard = threading.Lock()
buckets = OrderedDict()
stats = Counter()
log = logging.getLogger(__name__)


def count(name, value=1):
    with guard:
        stats[name] += value


def check(group, key, maximum):
    if not config.RATE_LIMIT:
        return
    minute = int(time.monotonic() // 60)
    identity = (group, key)
    with guard:
        window, used = buckets.pop(identity, (minute, 0))
        used = used + 1 if window == minute else 1
        buckets[identity] = (minute, used)
        if len(buckets) > 20000:
            buckets.popitem(last=False)
    if used > maximum:
        raise ApiError(429, 'RATE_LIMIT', 'Request quota exceeded')


def diagnostics():
    with guard:
        result = dict(stats)
    with tx() as s:
        t = now()
        result['due_jobs'] = s.scalar(select(func.count()).select_from(Job).where(Job.due_at <= t))
        result['expired_offers'] = s.scalar(select(func.count()).select_from(Offer).where(Offer.status=='EXPIRED'))
        result['mean_ready_to_winning_offer_seconds'] = s.scalar(select(func.avg(Offer.created_at-Order.ready_at))
            .join(Order,Order.id==Offer.order_id).where(Offer.status=='ACCEPTED'))
        online, free = s.execute(select(func.count(), func.sum(Actor.capacity-Actor.active-Actor.reserved))
            .select_from(Actor).join(Location, Actor.id==Location.rider_id)
            .where(Location.seen_at>t-config.OFFLINE_SECONDS,Actor.role=='rider')).one()
        result.update(online_riders=online, free_capacity=free or 0)
    return result
