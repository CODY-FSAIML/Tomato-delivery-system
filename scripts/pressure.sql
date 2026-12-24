-- Capture before and after the isolated two-zone check. Counters are cumulative.
BEGIN READ ONLY;
SET LOCAL statement_timeout = '5s';
SET LOCAL search_path TO public, extensions;
SELECT now() AS sampled_at,
       coalesce(sum(calls) FILTER (WHERE query ILIKE '%floor(%orders.pickup_lat%'
                               AND query ILIKE '%count(%'), 0) AS demand_queries,
       coalesce(sum(calls) FILTER (WHERE query ILIKE '%floor(%rider_locations.lat%'
                               AND query ILIKE '%sum(%actors.capacity%'), 0) AS supply_queries
FROM pg_stat_statements
WHERE dbid = (SELECT oid FROM pg_database WHERE datname = current_database())
  AND query NOT ILIKE '%pg_stat_statements%';

-- Synthetic coordinates belong to scripts/zone_check.py. No actor IDs are returned.
SELECT CASE WHEN o.pickup_lat = 25.111 THEN 'lower pressure' ELSE 'higher pressure' END AS zone,
       o.status, o.paid, o.ready_at, f.created_at AS offered_at, a.active, a.reserved
FROM public.orders o JOIN public.offers f ON f.order_id = o.id AND f.rider_id = o.rider_id
JOIN public.actors a ON o.rider_id = a.id
WHERE o.pickup_lat IN (25.111, 25.311) AND o.pickup_lng = 73.651
  AND o.delivery_lng = 73.652 AND f.status = 'ACCEPTED'
  AND o.created_at >= extract(epoch FROM now()) - 300
ORDER BY f.created_at;
ROLLBACK;
