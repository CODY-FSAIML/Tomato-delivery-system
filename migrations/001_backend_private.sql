-- Apply as the table owner after initialization. No changes to other public tables.
BEGIN;
SET LOCAL lock_timeout = '3s';
DO $$
DECLARE
    name text;
    client text;
BEGIN
    FOREACH name IN ARRAY ARRAY['actors','orders','rider_locations','offers','dispatch_jobs','payment_events','order_events']
    LOOP
        EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', name);
        EXECUTE format('REVOKE ALL ON TABLE public.%I FROM PUBLIC', name);
        FOREACH client IN ARRAY ARRAY['anon','authenticated']
        LOOP
            IF EXISTS (SELECT FROM pg_roles WHERE rolname=client) THEN
                EXECUTE format('REVOKE ALL ON TABLE public.%I FROM %I', name, client);
                IF has_table_privilege(client, format('public.%I',name), 'SELECT,INSERT,UPDATE,DELETE,TRUNCATE') THEN
                    RAISE EXCEPTION 'Residual grant on %', name;
                END IF;
            END IF;
        END LOOP;
    END LOOP;
END $$;
COMMIT;
