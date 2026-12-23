"""
tests/conftest.py
=================
Ensure pytest runs with deterministic default settings regardless of local .env.
"""

from __future__ import annotations

import pytest

from config.settings import settings


@pytest.fixture(autouse=True, scope="session")
def isolate_settings_from_local_env():
    """Disable DEMO_AUTO_START by default during unit/integration test runs."""
    orig_auto = settings.DEMO_AUTO_START
    settings.DEMO_AUTO_START = False
    yield
    settings.DEMO_AUTO_START = orig_auto

import secrets
from fastapi.testclient import TestClient

settings.OPERATOR_KEY = secrets.token_hex(32)
settings.DEVICE_KEY = secrets.token_hex(32)


class AuthClient(TestClient):
    def __init__(self, app):
        super().__init__(app, headers={"X-API-Key": settings.OPERATOR_KEY})

    def post(self, url, **kwargs):
        if (kwargs.get("json") or {}).get("source") == "hardware":
            kwargs["headers"] = {"X-API-Key": settings.DEVICE_KEY}
        return super().post(url, **kwargs)
