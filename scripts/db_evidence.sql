-- Read-only aggregate snapshot. Use an isolated evaluation database.
-- Run before, during and after the approved test. Shared sessions include other apps.
BEGIN READ ONLY;
SET LOCAL statement_timeout = '5s';
SELECT now() AS sampled_at,
       count(*) AS client_sessions,
       count(*) FILTER (WHERE state = 'active') AS active_sessions,
       count(*) FILTER (WHERE wait_event_type = 'Lock') AS waiting_for_locks,
       current_setting('max_connections') AS server_limit
FROM pg_stat_activity
WHERE datname = current_database() AND backend_type = 'client backend'
  AND pid <> pg_backend_pid();

SELECT count(*) FILTER (WHERE due_at <= extract(epoch FROM now())) AS due_jobs,
       count(*) AS total_jobs
FROM public.dispatch_jobs;

SELECT count(*) FILTER (WHERE active < 0 OR reserved < 0 OR active + reserved > capacity)
           AS capacity_violations,
       sum(active) AS active_slots, sum(reserved) AS reserved_slots
FROM public.actors WHERE role = 'rider';

-- Final reconciliation across the dedicated test database, not just the last request.
WITH counts AS (
    SELECT o.id, o.status, o.paid,
           count(f.id) FILTER (WHERE f.status = 'ACCEPTED') AS accepted,
           count(f.id) FILTER (WHERE f.status = 'ACCEPTED' AND f.rider_id = o.rider_id) AS matched,
           count(f.id) FILTER (WHERE f.status = 'EXPIRED') AS expired
    FROM public.orders o LEFT JOIN public.offers f ON f.order_id = o.id
    GROUP BY o.id
)
SELECT count(*) AS orders, count(*) FILTER (WHERE paid) AS paid_orders,
       count(*) FILTER (WHERE status = 'DELIVERED') AS delivered,
       count(*) FILTER (WHERE accepted > 1) AS duplicate_assignments,
       count(*) FILTER (WHERE status = 'DELIVERED' AND matched <> 1) AS rider_mismatches,
       sum(expired) AS expired_offers
FROM counts;
ROLLBACK;
