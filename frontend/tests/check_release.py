"""Smoke-test the staged artifact in a clean interpreter with disposable SQLite."""
import os
import secrets
import sys
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient


def check(release: Path) -> None:
    if not __debug__ or 'app.config' in sys.modules:
        raise RuntimeError('Run in a fresh interpreter with assertions enabled')
    web = release / 'web'
    assert {p.name for p in release.iterdir()} == {'app', 'web', 'requirements.txt'}
    assert all(p.is_file() and p.suffix == '.py' for p in (release / 'app').iterdir())
    assert {p.name for p in web.iterdir()} == {'assets', 'images', 'index.html', 'NOTICE.txt'}
    for path in release.rglob('*'):
        assert not path.is_symlink() and not path.name.startswith('.'), path
    files = [p for p in web.rglob('*') if p.is_file()]
    for path in files:
        if path.parent == web:
            continue
        allowed = {'.js', '.css', '.woff2'} if path.is_relative_to(web / 'assets') else {'.svg', '.webp'}
        assert path.suffix in allowed, path
    assert any(f.suffix == '.js' for f in files)
    assert any(f.suffix == '.css' for f in files)

    with tempfile.TemporaryDirectory() as temp:
        db = Path(temp) / 'check.db'
        os.environ.update(
            DATABASE_URL='sqlite:///' + db.as_posix(), JWT_SECRET=secrets.token_hex(32),
            WEBHOOK_SECRET=secrets.token_hex(32), RUN_WORKER='true', ENABLE_EVAL='false',
            ADMIN_EMAIL='', ADMIN_PASSWORD='', GEMINI_API_KEY='', OPENAI_API_KEY='',
        )
        sys.path.insert(0, str(release))
        from app import main
        from app.db import engine

        assert Path(main.__file__).resolve() == release / 'app' / 'main.py'
        assert Path(engine.url.database).resolve() == db.resolve()
        index = (web / 'index.html').read_bytes()
        try:
            with TestClient(main.app, follow_redirects=False) as client:
                for path in ['/', '/demo', '/customer', '/restaurant', '/rider', '/engineering']:
                    response = client.get(path)
                    assert response.status_code == 200 and response.content == index
                    assert response.headers['cache-control'] == 'no-cache'
                    assert client.head(path).status_code == 200
                for file in files:
                    if file.name != 'index.html':
                        response = client.get('/' + file.relative_to(web).as_posix())
                        assert response.status_code == 200 and response.content == file.read_bytes(), file
                for path in ['/health', '/ready']:
                    assert client.get(path).json() == {'status': 'ok'}
                assert 'SwaggerUIBundle' in client.get('/docs').text
                assert 'redoc' in client.get('/redoc').text.lower()
                schema = client.get('/openapi.json').json()
                assert '/api/orders/{id}/track' in schema['paths']
                assert not set(schema['paths']).intersection({'/', '/demo', '/customer', '/restaurant', '/rider', '/engineering', '/NOTICE.txt'})
                for path in ['/api/unknown', '/api/orders/invalid/track', '/api/admin/metrics',
                             '/assets/missing.js', '/images/missing.webp', '/.env', '/unknown']:
                    response = client.get(path)
                    expected = 401 if path in ('/api/admin/metrics', '/api/orders/invalid/track') else 404
                    assert response.status_code == expected and 'error' in response.json(), path
                assert client.post('/_local/start').status_code == 404
                assert client.post('/api/orders', json={}).status_code == 401
        finally:
            engine.dispose()
    print('Release routing and package checks passed:', len(files), 'web files')


if __name__ == '__main__':
    check(Path(sys.argv[1]).resolve())
