"""Disposable local PostGIS tests and HTTP benchmarks. Never read DATABASE_URL."""
import os
import secrets
import subprocess as sp
import sys
import time
import socket
from pathlib import Path
import httpx
import psycopg

os.chdir(Path(__file__).resolve().parents[1])
password = secrets.token_hex(20)
env = dict(os.environ, POSTGRES_PASSWORD=password, TOMATO_TEST_PASSWORD=password,
           JWT_SECRET=secrets.token_hex(32), WEBHOOK_SECRET=secrets.token_hex(24),
           RUN_WORKER='true', ENABLE_EVAL='true', GEMINI_API_KEY='', OPENAI_API_KEY='', ADMIN_EMAIL='',
           DISPATCH_WORKERS='2', PYTHONUNBUFFERED='1')


def docker(*args):
    return sp.check_output(['docker', *args], env=env, text=True).strip()


def run(*args):
    sp.run([sys.executable, *args], env=env, check=True)


def benchmark(db, args):
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = str(sock.getsockname()[1])
    base = 'http://127.0.0.1:' + port
    proc = sp.Popen([sys.executable, '-m', 'uvicorn', 'app.main:app', '--port', port,
                     '--no-access-log', '--log-level', 'warning'], env=env)
    try:
        for _ in range(60):
            if proc.poll() is not None:
                raise RuntimeError('Server startup failed')
            try:
                if httpx.get(base+'/health').is_success:
                    break
            except httpx.ConnectError:
                time.sleep(.25)
        else:
            raise TimeoutError('Startup')
        if args[0] == 'sse':
            run('scripts/smoke_tracking.py', '--url', base)
        else:
            import json
            sim=sp.run([sys.executable,'scripts/simulate.py','--url',base,'--orders',args[0],
                        '--riders',args[1],'--spread-seconds',args[2],*args[3:]],
                       env=env,stdout=sp.PIPE,text=True)
            row = db.execute("""SELECT
                (SELECT count(*) FROM offers WHERE status='EXPIRED'),
                (SELECT count(*) FROM actors WHERE active<>0 OR reserved<>0),
                (SELECT count(*) FROM orders o WHERE status<>'DELIVERED' OR
                  (SELECT count(*) FROM offers f WHERE f.order_id=o.id AND
                   f.status='ACCEPTED' AND f.rider_id=o.rider_id)<>1)""").fetchone()
            report=json.loads(sim.stdout)
            report.update(offer_timeouts=row[0],nonzero_loads=row[1],inconsistent_orders=row[2])
            print(json.dumps(report,indent=2),flush=True)
            sim.check_returncode()
            assert row[1:] == (0, 0)
    finally:
        proc.terminate()
        proc.wait(timeout=15)


def main():
    cid = docker('run', '--rm', '-d', '-p', '127.0.0.1::5432', '-e', 'POSTGRES_USER=tomato',
                 '-e', 'POSTGRES_DB=tomato_test', '-e', 'POSTGRES_PASSWORD', 'postgis/postgis:16-3.4')
    try:
        port = docker('port', cid, '5432/tcp').split(':')[-1]
        env['TOMATO_TEST_PORT'] = port
        env['DATABASE_URL'] = f'postgresql+psycopg://tomato:{password}@127.0.0.1:{port}/tomato_test'
        for _ in range(90):
            try:
                db = psycopg.connect(host='127.0.0.1', port=port, user='tomato', password=password,
                                     dbname='tomato_test', autocommit=True, connect_timeout=2)
                break
            except psycopg.OperationalError:
                time.sleep(.5)
        else:
            raise TimeoutError('PostGIS startup')
        with db:
            print(db.execute('SELECT version(),postgis_lib_version()').fetchone(), flush=True)
            if len(sys.argv)>1:
                benchmark(db, sys.argv[1:])
            else:
                run('-m', 'pytest', '-q', '-s', '--tb=short')
                db.execute('CREATE ROLE anon; CREATE ROLE authenticated')
                db.execute(Path('migrations/001_backend_private.sql').read_text())
                db.execute('SET ROLE anon')
                try:
                    db.execute('SELECT * FROM actors LIMIT 1')
                except psycopg.errors.InsufficientPrivilege:
                    print('Anonymous table read denied')
                else:
                    raise AssertionError('Anonymous read allowed')
    finally:
        docker('stop', '-t', '2', cid)


if __name__ == '__main__':
    main()
