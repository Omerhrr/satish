"""Account export and closure."""

from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, text
from xp_core.models.entities import (
    ApiKey,
    AuditEvent,
    Notification,
    PaymentRequest,
    PriceAlert,
    Session,
    TelegramAccount,
    WalletHandle,
    WebhookEndpoint,
)
from xp_core.services.security import create_session


async def seed(session, user):
    session.add_all(
        [
            TelegramAccount(user_id=user.id, telegram_user_id=4242, username="ada"),
            WalletHandle(user_id=user.id, network="testnet", username="ada", identity_pubkey="02" + "ab" * 32),
            PriceAlert(user_id=user.id, currency="NGN", direction="above", target=150_000_000),
            ApiKey(user_id=user.id, name="shop", prefix="sk_test_abcd", key_hash="SECRET-HASH", network="testnet"),
            WebhookEndpoint(user_id=user.id, url="https://example.com/hook", secret="whsec_SECRET", events=["request.paid"]),
            Notification(user_id=user.id, kind="request.paid", payload={"amount_sats": 1000}),
        ]
    )
    await session.commit()


@pytest.mark.asyncio
async def test_export_has_everything_but_secrets(client, session, dev_user):
    await seed(session, dev_user)
    resp = await client.get("/api/v1/account/export")
    assert resp.status_code == 200
    assert "satish-account-export" in resp.headers["content-disposition"]
    body = resp.json()
    for section in ("usernames", "price_alerts", "api_keys", "webhook_endpoints", "notifications", "sessions"):
        assert section in body["sections"]
    raw = resp.text
    assert "SECRET-HASH" not in raw and "whsec_SECRET" not in raw
    assert body["sections"]["usernames"][0]["username"] == "ada"


@pytest.mark.asyncio
async def test_closure_waits_for_lightning_forward(client, session, dev_user):
    session.add(
        PaymentRequest(
            id="req_forwarding01", user_id=dev_user.id, username="ada", network="testnet", address="tb1qtest",
            identity_pubkey="02" + "ab" * 32, signature="00", amount_sats=1000, forward_status="pending",
        )
    )
    await session.commit()
    resp = await client.post("/api/v1/account/closure", json={"confirm": "CLOSE"})
    assert resp.status_code == 409
    assert any("Lightning" in r for r in resp.json()["detail"]["reasons"])


@pytest.mark.asyncio
async def test_closure_requires_typed_confirmation(client, session, dev_user):
    resp = await client.post("/api/v1/account/closure", json={"confirm": "close"})
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_closure_erases_data_and_leftover_ai_rows(client, session, dev_user):
    await seed(session, dev_user)
    # A table left over from the removed Satish AI feature, as in an older database.
    await session.execute(text("CREATE TABLE ai_memories (id TEXT PRIMARY KEY, user_id TEXT, text TEXT)"))
    await session.execute(text("INSERT INTO ai_memories VALUES ('m1', :u, 'likes rice'), ('m2', 'other', 'x')"), {"u": dev_user.id})
    await session.commit()

    resp = await client.post("/api/v1/account/closure", json={"confirm": "CLOSE"})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "closed"
    assert body["erased"]["ai_memories"] == 1
    assert any("recovery phrase" in d for d in body["disclosures"])

    for model in (TelegramAccount, WalletHandle, PriceAlert, ApiKey, WebhookEndpoint, Notification, Session):
        assert (await session.execute(select(model))).scalars().all() == [], model.__name__
    left = (await session.execute(text("SELECT user_id FROM ai_memories"))).scalars().all()
    assert left == ["other"]
    audit = (
        await session.execute(select(AuditEvent).where(AuditEvent.event_type == "account.closed"))
    ).scalar_one()
    assert audit.metadata_redacted["erased"] == body["erased"]


@pytest.mark.asyncio
async def test_closure_is_terminal(session):
    """Second closure over the SAME identity is refused (bearer-authed)."""
    from xp_core.models.entities import User

    user = User(display_name="Terminal User")
    session.add(user)
    await session.flush()
    token, _row = await create_session(session, user.id)
    await session.commit()

    from app.main import app

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        headers = {"Authorization": f"Bearer {token}"}
        first = await client.post(
            "/api/v1/account/closure", json={"confirm": "CLOSE"}, headers=headers
        )
        assert first.status_code == 200
        second = await client.post(
            "/api/v1/account/closure", json={"confirm": "CLOSE"}, headers=headers
        )
        assert second.status_code == 401  # sessions erased with the account


@pytest.mark.asyncio
async def test_bearer_session_dead_after_closure(session):
    """Closure erases sessions: the bearer token cannot outlive the account."""
    from xp_core.models.entities import User

    user = User(display_name="Closing User")
    session.add(user)
    await session.flush()
    token, _row = await create_session(session, user.id)
    await session.commit()

    from app.main import app

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        headers = {"Authorization": f"Bearer {token}"}
        ok = await client.post(
            "/api/v1/account/closure", json={"confirm": "CLOSE"}, headers=headers
        )
        assert ok.status_code == 200
        dead = await client.get("/api/v1/account/export", headers=headers)
        assert dead.status_code == 401
