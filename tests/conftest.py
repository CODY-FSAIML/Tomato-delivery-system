"""Set test configuration before collection imports the application."""
import os
from tempfile import TemporaryDirectory
from pathlib import Path

import pytest


_directory = TemporaryDirectory(prefix="tomato-tests-")
_url = "sqlite:///" + (Path(_directory.name) / "test.db").as_posix()
# Only the disposable harness and CI supply a loopback port. Never accept a URL.
if port := os.getenv("TOMATO_TEST_PORT"):
    from sqlalchemy import URL
    _url = URL.create("postgresql+psycopg", username="tomato",
                      password=os.environ["TOMATO_TEST_PASSWORD"],
                      host="127.0.0.1", port=int(port),
                      database="tomato_test").render_as_string(hide_password=False)
_env = pytest.MonkeyPatch()
for key, value in {
    "DATABASE_URL": _url,
    "ENABLE_EVAL": "true",
    "RUN_WORKER": "false",
    "RATE_LIMIT": "false",
    "SURGE": "false",
    "BATCH_ROUTES": "false",
    "JWT_SECRET": "test-only-signing-key-for-tomato-live",
    "WEBHOOK_SECRET": "test-only-webhook",
    "ADMIN_EMAIL": "",
    "ADMIN_PASSWORD": "",
    "GEMINI_API_KEY": "",
    "AI_PROVIDER": "",
    "AI_MODEL": "",
    "OPENAI_API_KEY": "",
}.items():
    _env.setenv(key, value)

from app.db import engine

from sqlalchemy.engine import make_url

if engine.url != make_url(_url):
    raise pytest.UsageError("Application already bound to a non-test database")


def pytest_unconfigure(config):
    engine.dispose()
    _env.undo()
    _directory.cleanup()
