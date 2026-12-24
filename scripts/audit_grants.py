"""Inspect Supabase metadata only. No application row reads or persistent writes."""
import os
import sys
from pathlib import Path
from dotenv import dotenv_values
import psycopg
from sqlalchemy.engine import make_url

TABLES = ['actors','orders','rider_locations','offers','dispatch_jobs','payment_events','order_events']


def audit():
    url = make_url(os.getenv('DATABASE_URL') or dotenv_values(Path(__file__).resolve().parents[1]/'.env')['DATABASE_URL'])
    if not (url.host or '').endswith('.pooler.supabase.com') or url.port != 5432:
        raise ValueError('Expected Supabase session pooler')
    import ssl
    import tempfile
    with tempfile.NamedTemporaryFile(mode='w', delete=False) as pem:
        for cert in ssl.create_default_context().get_ca_certs(binary_form=True):
            pem.write(ssl.DER_cert_to_PEM_cert(cert))
    try:
        with psycopg.connect(host=url.host, port=url.port, user=url.username, password=url.password,
                             dbname=url.database, connect_timeout=8, sslmode='verify-full',
                             sslrootcert=os.getenv("SUPABASE_CA_FILE") or pem.name, prepare_threshold=None) as db:
            db.execute('SET TRANSACTION READ ONLY')
            db.execute("SET LOCAL statement_timeout='5s'")
            print(db.execute("""SELECT current_setting('server_version'),extversion,
                              extnamespace::regnamespace::text FROM pg_extension WHERE extname='postgis'""").fetchone())
            rows=db.execute("""SELECT c.relname,c.relrowsecurity,
                  EXISTS (SELECT FROM pg_policies p WHERE p.schemaname='public' AND p.tablename=c.relname),
                  EXISTS (SELECT FROM pg_roles r WHERE rolname IN ('anon','authenticated') AND
                            (has_table_privilege(r.oid,c.oid,'SELECT,INSERT,UPDATE,DELETE,TRUNCATE') OR
                             has_any_column_privilege(r.oid,c.oid,'SELECT,INSERT,UPDATE'))),
                  pg_has_role(current_user,c.relowner,'USAGE')
                  FROM pg_class c WHERE relnamespace='public'::regnamespace AND relname=ANY(%s)
                  ORDER BY c.relname""",(TABLES,)).fetchall()
            print('Table, RLS, policies present, client grants, owner membership')
            for row in rows:
                print(*row)
            print('Policies by table, command and role')
            for policy in db.execute('''SELECT tablename,cmd,roles FROM pg_policies
                    WHERE schemaname='public' AND tablename=ANY(%s)''',(TABLES,)):
                print(*policy)
            print('Table, backend effective DML, forced RLS, client-readable dependent views')
            backend_ok=True
            for table in db.execute('''SELECT c.relname,
                    (SELECT bool_and(has_table_privilege(current_user,c.oid,op))
                     FROM unnest(ARRAY['SELECT','INSERT','UPDATE','DELETE']) op),
                    c.relforcerowsecurity,
                    (SELECT count(DISTINCT v.oid) FROM pg_depend d
                     JOIN pg_rewrite w ON w.oid=d.objid AND d.classid='pg_rewrite'::regclass
                     JOIN pg_class v ON v.oid=w.ev_class
                     WHERE d.refobjid=c.oid AND d.refclassid='pg_class'::regclass
                     AND v.relkind IN ('v','m') AND v.relnamespace='public'::regnamespace
                     AND (has_table_privilege('anon',v.oid,'SELECT') OR
                          has_table_privilege('authenticated',v.oid,'SELECT')))
                    FROM pg_class c WHERE relnamespace='public'::regnamespace AND relname=ANY(%s)
                    ORDER BY c.relname''',(TABLES,)):
                print(*table)
                backend_ok &= table[1] and not table[2] and table[3]==0
            routines=db.execute('''
                    SELECT count(*) FROM pg_proc WHERE pronamespace='public'::regnamespace
                    AND prosecdef AND (has_function_privilege('anon',oid,'EXECUTE')
                    OR has_function_privilege('authenticated',oid,'EXECUTE'))''').fetchone()[0]
            print('Public client-executable security definer routines',routines)
            # Exercise the same PostgreSQL roles as the Data API without returning rows.
            from psycopg import sql
            denied=0
            for role in ('anon','authenticated'):
                db.execute(sql.SQL('SET LOCAL ROLE {}').format(sql.Identifier(role)))
                for name in TABLES:
                    try:
                        with db.transaction():
                            db.execute(sql.SQL('SELECT * FROM public.{} LIMIT 0').format(sql.Identifier(name)))
                    except psycopg.errors.InsufficientPrivilege:
                        denied+=1
                db.execute('RESET ROLE')
            print('Denied zero-row client reads',denied,'of',2*len(TABLES))
            secure = (backend_ok and not routines and denied==2*len(TABLES)
                      and len(rows)==len(TABLES)
                      and all(rls and not grants and owner for _,rls,_,grants,owner in rows))
            return 0 if secure else 1
    finally:
        Path(pem.name).unlink()


if __name__=='__main__':
    try:
        sys.exit(audit())
    except Exception as exc:
        print('Metadata check failed', type(exc).__name__, getattr(exc,'sqlstate',None))
        for reason in ['certificate verify failed','timed out','authentication failed','Tenant or user not found','resolve','refused','root certificate','Network is unreachable','timeout expired','server closed','SSL error']:
            if reason in str(exc):
                print(reason)
        sys.exit(2)
