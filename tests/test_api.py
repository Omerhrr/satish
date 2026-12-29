"""API contract tests: health and auth, via ASGI transport."""

from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient


@pytest.fixture()
async def client(session, dev_user):
    from app.main import app

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


async def test_healthz(client):
    resp = await client.get("/healthz")
    assert resp.status_code == 200
    body = resp.json()
    assert body["service"] == "satish-api"


async def test_health_reports_components(client):
    resp = await client.get("/api/v1/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["database"]["status"] == "ok"
    assert body["lightning"]["name"] == "lightning"


async def test_request_id_echoed(client):
    resp = await client.get("/healthz", headers={"X-Request-ID": "trace-123"})
    assert resp.headers.get("X-Request-ID") == "trace-123"


async def test_telegram_auth_dev_mode_issues_session(client):
    resp = await client.post("/api/v1/auth/telegram", json={"init_data": ""})
    assert resp.status_code == 200
    body = resp.json()
    assert body["mode"] == "dev"
    assert body["session_token"]
