"""Serve only a local staged checkout with disposable settings for browser tests."""
from pathlib import Path
import os
import secrets
import sys
import tempfile

import uvicorn

if __name__ == '__main__':
    root = Path(sys.argv[1]).resolve()
    if not (root / 'web/index.html').is_file():
        raise SystemExit('Stage the application first')
    port = int(os.environ.get('TEST_DEMO_PORT','4195'))
    with tempfile.TemporaryDirectory() as temp:
        db = Path(temp) / 'test.db'
        os.environ.update(DATABASE_URL='sqlite:///' + db.as_posix(),
                          ENABLE_EVAL='false', RUN_WORKER='true', RATE_LIMIT='true',
                          JWT_SECRET=secrets.token_hex(32), WEBHOOK_SECRET=secrets.token_hex(32),
                          ADMIN_EMAIL='', ADMIN_PASSWORD='', GEMINI_API_KEY='', OPENAI_API_KEY='',
                          TOMATO_DEMO_ORIGIN=f'http://127.0.0.1:{port}')
        sys.path.insert(0, str(root))
        from app import main
        from app.db import engine
        if Path(main.__file__).resolve() != root / 'app/main.py' or Path(engine.url.database).resolve() != db:
            raise RuntimeError('Unexpected runtime or database')
        try:
            uvicorn.run(main.app, host='127.0.0.1', port=port, access_log=False)
        finally:
            engine.dispose()

