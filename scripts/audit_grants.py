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
            return 0 if len(rows)==len(TABLES) and all(rls and not grants for _,rls,_,grants,_ in rows) else 1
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
