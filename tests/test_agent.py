"""Agent access: keys, MCP tools, agent wallet limits, phone approvals, OAuth sign-in."""

from __future__ import annotations

import base64
import hashlib
import secrets
from urllib.parse import parse_qs, urlparse

import pytest
from app.services import agent_service as svc
from app.services import agent_wallet as aw
from cryptography.fernet import Fernet
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from xp_core.config import get_settings
from xp_core.models.entities import AgentPayment, AuditEvent, Notification

INVOICE_2000 = "lntb20u1pqqqsyqcyq5rqwzqfqqqsyqcyq5rqwzqfqqqsyqcyq5rqwzqfqypqdq5xysxxatsyp3k7enxv4jsxqzpu"


class FakeWallet:
    def __init__(self, balance: int = 10_000, fee: int = 2):
        self.balance, self.fee, self.sent, self.fail = balance, fee, [], False

    async def balance_sats(self):
        return self.balance

    async def receive_invoice(self, amount_sats, description):
        return f"lntb{amount_sats or 0}fakeinvoice"

    async def prepare(self, destination, amount_sats):
        if amount_sats is None:
            amount_sats = svc.bolt11_amount_sats(destination)
        return aw.Prepared(amount_sats, self.fee, raw=destination)

    async def send(self, prepared, idempotency_key, comment):
        if self.fail:
            raise RuntimeError("no route")
        self.balance -= prepared.amount_sats + prepared.fee_sats
        self.sent.append((prepared.raw, prepared.amount_sats, idempotency_key))
        return "sent", f"pay-{len(self.sent)}"

    async def history(self, limit):
        return [{"direction": "out", "amount_sats": a} for _, a, _ in self.sent][:limit]


class FakeBackend:
    def __init__(self):
        self.wallets: dict[str, FakeWallet] = {}

    async def open(self, user_id, mnemonic, network):
        assert len(mnemonic.split()) == 12
        return self.wallets.setdefault(user_id, FakeWallet())


@pytest.fixture()
def agent_env(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "agent_wallet_key", Fernet.generate_key().decode())
    monkeypatch.setattr(s, "telegram_bot_token", None)
    backend = FakeBackend()
    aw.set_backend(backend)
    yield backend
    aw.set_backend(None)


async def _client():
    from app.main import app

    return AsyncClient(transport=ASGITransport(app=app), base_url="https://satish.test")


async def _rpc(c, token, method, params=None, mid=1):
    r = await c.post("/api/mcp", headers={"Authorization": f"Bearer {token}"},
                     json={"jsonrpc": "2.0", "id": mid, "method": method, "params": params or {}})
    assert r.status_code == 200, r.text
    return r.json()


async def _call(c, token, name, args=None):
    out = (await _rpc(c, token, "tools/call", {"name": name, "arguments": args or {}}))["result"]
    return out["structuredContent"], out["isError"]


# ------------------------------------------------------------------ pure helpers


def test_classify_destinations():
    assert svc.classify("@Musa") == ("username", "musa")
    assert svc.classify("musa") == ("username", "musa")
    assert svc.classify("Ada@Walletofsatoshi.com") == ("lightning", "ada@walletofsatoshi.com")
    assert svc.classify("lightning:" + INVOICE_2000.upper())[0] == "lightning"
    assert svc.classify("tb1qw508d6qejxtdg4y5r3zarvary0c5xw7kxpjzsx") == ("bitcoin", "tb1qw508d6qejxtdg4y5r3zarvary0c5xw7kxpjzsx")
    assert svc.classify("bitcoin:tb1qw508d6qejxtdg4y5r3zarvary0c5xw7kxpjzsx?amount=0.001")[0] == "bitcoin"
    assert svc.classify("not a thing!")[0] == "unknown"
    assert svc.bolt11_amount_sats(INVOICE_2000) == 2000
    assert svc.bolt11_amount_sats("lnbc1500n1pxyz") == 150
    assert svc.bolt11_amount_sats("lnbc1pxyz") is None


def test_phrase_encryption_roundtrip(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "agent_wallet_key", Fernet.generate_key().decode())
    m = aw.new_mnemonic()
    enc = aw.encrypt(s, m)
    assert m not in enc and aw.decrypt(s, enc) == m and len(m.split()) == 12


# ------------------------------------------------------------------ keys and MCP


async def test_keys_mcp_and_scopes(session, dev_user, agent_env):
    s = get_settings()
    async with await _client() as c:
        r = await c.post("/api/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "initialize"})
        assert r.status_code == 401 and "resource_metadata=" in r.headers["www-authenticate"]

        k = (await c.post("/api/v1/agent/keys", json={"name": "Claude", "scopes": ["request"],
                                                      "max_per_payment_sats": 10**9, "max_per_day_sats": 10**9})).json()
        token = k["secret"]
        assert token.startswith("sat_agent_") and k["scopes"] == ["read", "request"]
        assert k["max_per_payment_sats"] == s.agent_max_per_payment_sats  # capped at the server ceiling
        assert all("secret" not in x for x in (await c.get("/api/v1/agent")).json()["keys"])  # shown once
        assert (await c.post("/api/mcp", headers={"Authorization": "Bearer sat_agent_wrong"}, json={})).status_code == 401

        init = (await _rpc(c, token, "initialize", {"protocolVersion": "2025-06-18"}))["result"]
        assert init["protocolVersion"] == "2025-06-18" and init["serverInfo"]["name"] == "satish"
        names = {t["name"] for t in (await _rpc(c, token, "tools/list"))["result"]["tools"]}
        assert "create_payment_request" in names and "pay" not in names  # no pay scope, no pay tool
        out, err = await _call(c, token, "pay", {"to": "@musa", "amount_sats": 100})
        assert err and "permission" in out["error"]

        out, err = await _call(c, token, "get_account")
        assert not err and out["key"]["permissions"] == ["read", "request"]
        # a notification without id gets no answer
        r = await c.post("/api/mcp", headers={"Authorization": f"Bearer {token}"},
                         json={"jsonrpc": "2.0", "method": "notifications/initialized"})
        assert r.status_code == 202

        # pause, then revoke
        await c.patch(f"/api/v1/agent/keys/{k['id']}", json={"paused": True})
        out, err = await _call(c, token, "get_account")
        assert err and "paused" in out["error"]
        assert (await c.delete(f"/api/v1/agent/keys/{k['id']}")).status_code == 204
        assert (await c.post("/api/mcp", headers={"Authorization": f"Bearer {token}"}, json={})).status_code == 401

    audit = (await session.execute(select(AuditEvent).where(AuditEvent.event_type == "agent.get_account"))).scalars().all()
    assert audit, "tool calls are audited"


async def test_pay_from_agent_wallet_within_limits(session, dev_user, agent_env):
    async with await _client() as c:
        k = (await c.post("/api/v1/agent/keys", json={"max_per_payment_sats": 3_000, "max_per_day_sats": 5_000})).json()
        t = k["secret"]

        # no agent wallet yet: it becomes an approval, nothing is paid
        out, err = await _call(c, t, "pay", {"to": "ada@example.com", "amount_sats": 1_000})
        assert not err and out["status"] == "awaiting_approval" and "No agent wallet" in out["reason"]

        assert (await c.post("/api/v1/agent/wallet")).status_code == 201
        wallet = agent_env.wallets[dev_user.id]

        out, err = await _call(c, t, "pay", {"to": "ada@example.com", "amount_sats": 1_000, "note": "coffee",
                                             "idempotency_key": "order-1"})
        assert not err and out["status"] == "sent" and out["route"] == "agent_wallet" and out["fee_sats"] == 2
        again, _ = await _call(c, t, "pay", {"to": "ada@example.com", "amount_sats": 1_000, "idempotency_key": "order-1"})
        assert again["id"] == out["id"] and len(wallet.sent) == 1  # never paid twice

        out, _ = await _call(c, t, "pay", {"to": INVOICE_2000})  # amount from the invoice
        assert out["status"] == "sent" and out["amount_sats"] == 2000
        out, _ = await _call(c, t, "pay", {"to": INVOICE_2000, "amount_sats": 5})
        assert "2,000" in out["error"]

        out, _ = await _call(c, t, "pay", {"to": "ada@example.com", "amount_sats": 4_000})
        assert out["status"] == "awaiting_approval" and "per payment" in out["reason"]
        out, _ = await _call(c, t, "pay", {"to": "ada@example.com", "amount_sats": 2_500})
        assert out["status"] == "awaiting_approval" and "daily limit" in out["reason"]  # 3,004 used + 2,502 > 5,000
        out, _ = await _call(c, t, "pay", {"to": "tb1qw508d6qejxtdg4y5r3zarvary0c5xw7kxpjzsx", "amount_sats": 100})
        assert out["status"] == "awaiting_approval" and "Bitcoin" in out["reason"]

        wallet.fail = True
        out, _ = await _call(c, t, "pay", {"to": "bob@example.com", "amount_sats": 500})
        assert out["status"] == "failed"
        assert len(wallet.sent) == 2

        acct, _ = await _call(c, t, "get_account")
        assert acct["key"]["spent_last_24h_sats"] == 3_004  # the failed one doesn't count

        # two payments at once can't both squeeze under the daily limit
        import asyncio

        wallet.fail = False
        outs = await asyncio.gather(*[_call(c, t, "pay", {"to": "bob@example.com", "amount_sats": 1_000}) for _ in range(2)])
        assert sorted(o["status"] for o, _ in outs) == ["awaiting_approval", "sent"]

    paid = (await session.execute(select(Notification).where(Notification.kind == "agent.paid"))).scalars().all()
    assert len(paid) == 3
    from xp_core.services.relay import render_notification_text

    assert "coffee" in render_notification_text(paid[0]) and "agent wallet" in render_notification_text(paid[0])


async def test_low_balance_and_high_fee_need_approval(session, dev_user, agent_env):
    async with await _client() as c:
        t = (await c.post("/api/v1/agent/keys", json={"max_per_payment_sats": 50_000, "max_per_day_sats": 50_000})).json()["secret"]
        await c.post("/api/v1/agent/wallet")
        w = agent_env.wallets[dev_user.id]
        w.balance = 100
        out, _ = await _call(c, t, "pay", {"to": "ada@example.com", "amount_sats": 500})
        assert out["status"] == "awaiting_approval" and "100 sats" in out["reason"]
        w.balance, w.fee = 10_000, 400
        out, _ = await _call(c, t, "pay", {"to": "ada@example.com", "amount_sats": 1_000})
        assert out["status"] == "awaiting_approval" and "fee" in out["reason"]


async def test_phone_approval_flow(session, dev_user, agent_env):
    async with await _client() as c:
        t = (await c.post("/api/v1/agent/keys", json={"name": "Claude"})).json()["secret"]
        out, _ = await _call(c, t, "pay", {"to": "@musa", "amount_sats": 2_000, "note": "rent share"})
        pid = out["id"]
        ov = (await c.get("/api/v1/agent")).json()
        assert [a["id"] for a in ov["approvals"]] == [pid]

        a = (await c.get(f"/api/v1/agent/approvals/{pid}")).json()
        assert a["destination"] == "@musa" and a["key_name"] == "Claude" and a["amount_sats"] == 2_000
        assert (await c.post(f"/api/v1/agent/approvals/{pid}/done", json={"ref": "txid123"})).json()["status"] == "approved"
        assert (await c.post(f"/api/v1/agent/approvals/{pid}/decline")).status_code == 409
        got, _ = await _call(c, t, "get_payment", {"id": pid})
        assert got["status"] == "approved"

        out, _ = await _call(c, t, "pay", {"to": "@musa", "amount_sats": 2_000})
        assert (await c.post(f"/api/v1/agent/approvals/{out['id']}/decline")).json()["status"] == "declined"

    note = await session.scalar(select(Notification).where(Notification.kind == "agent.approval"))
    assert note is not None
    assert svc.approval_link("abc123", get_settings())


async def test_approvals_expire(session, dev_user, agent_env, monkeypatch):
    from datetime import timedelta

    async with await _client() as c:
        t = (await c.post("/api/v1/agent/keys", json={})).json()["secret"]
        out, _ = await _call(c, t, "pay", {"to": "@musa", "amount_sats": 2_000})
    p = await session.get(AgentPayment, out["id"])
    p.created_at = p.created_at - timedelta(hours=3)
    await session.commit()
    async with await _client() as c:
        got, _ = await _call(c, t, "get_payment", {"id": out["id"]})
    assert got["status"] == "expired"


# ------------------------------------------------------------------ OAuth for claude.ai


def _pkce():
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    return verifier, challenge


async def test_oauth_paste_key_flow(session, dev_user, agent_env):
    async with await _client() as c:
        meta = (await c.get("/.well-known/oauth-authorization-server")).json()
        assert meta["authorization_endpoint"] == "https://satish.test/api/oauth/authorize"
        prm = (await c.get("/.well-known/oauth-protected-resource")).json()
        assert prm["resource"] == "https://satish.test/api/mcp"

        assert (await c.post("/api/oauth/register", json={"redirect_uris": ["http://evil.example/cb"]})).status_code == 400
        assert (await c.post("/api/oauth/register", json={"redirect_uris": ["https://claude.ai.evil.example/cb"]})).status_code == 400
        assert (await c.post("/api/oauth/register", json={"redirect_uris": ["http://localhost:33418/callback"]})).status_code == 201
        reg = (await c.post("/api/oauth/register", json={"client_name": "Claude",
                                                         "redirect_uris": ["https://claude.ai/api/mcp/auth_callback"]})).json()
        cid = reg["client_id"]
        verifier, challenge = _pkce()
        q = {"response_type": "code", "client_id": cid, "redirect_uri": "https://claude.ai/api/mcp/auth_callback",
             "code_challenge": challenge, "code_challenge_method": "S256", "state": "xyz"}
        page = await c.get("/api/oauth/authorize", params=q)
        assert page.status_code == 200 and "Connect Claude to Satish" in page.text
        assert page.headers["x-frame-options"] == "DENY"
        bad = await c.get("/api/oauth/authorize", params={**q, "redirect_uri": "https://evil.example/cb"})
        assert bad.status_code == 400

        k = (await c.post("/api/v1/agent/keys", json={"name": "Claude"})).json()
        wrong = await c.post("/api/oauth/authorize", data={**q, "agent_key": "sat_agent_nope"})
        assert wrong.status_code == 401
        r = await c.post("/api/oauth/authorize", data={**q, "agent_key": k["secret"]})
        assert r.status_code == 302
        loc = urlparse(r.headers["location"])
        assert loc.netloc == "claude.ai"
        got = parse_qs(loc.query)
        assert got["state"] == ["xyz"]
        code = got["code"][0]

        form = {"grant_type": "authorization_code", "code": code, "redirect_uri": q["redirect_uri"], "client_id": cid}
        assert (await c.post("/api/oauth/token", data={**form, "code_verifier": "wrong"})).status_code == 400
        tok = (await c.post("/api/oauth/token", data={**form, "code_verifier": verifier})).json()
        assert tok["access_token"].startswith("sat_at_") and tok["token_type"] == "Bearer"
        assert (await c.post("/api/oauth/token", data={**form, "code_verifier": verifier})).status_code == 400  # once only

        out, err = await _call(c, tok["access_token"], "get_account")
        assert not err and out["key"]["name"] == "Claude"
        assert k["secret"] not in tok["access_token"]

        ref = (await c.post("/api/oauth/token", data={"grant_type": "refresh_token", "refresh_token": tok["refresh_token"]})).json()
        assert ref["access_token"].startswith("sat_at_")

        await c.delete(f"/api/v1/agent/keys/{k['id']}")
        r = await c.post("/api/mcp", headers={"Authorization": f"Bearer {ref['access_token']}"}, json={})
        assert r.status_code == 401  # revoking the key cuts the connector off
        assert (await c.post("/api/oauth/token", data={"grant_type": "refresh_token",
                                                       "refresh_token": tok["refresh_token"]})).status_code == 400


async def test_closure_needs_empty_agent_wallet_and_erases_agent_rows(session, dev_user, agent_env):
    async with await _client() as c:
        t = (await c.post("/api/v1/agent/keys", json={})).json()["secret"]
        await _call(c, t, "pay", {"to": "@musa", "amount_sats": 2_000})
        await c.post("/api/v1/agent/wallet")
        exp = (await c.get("/api/v1/account/export")).json()
        assert exp["sections"]["agent_keys"] and "key_hash" not in exp["sections"]["agent_keys"][0]
        r = await c.post("/api/v1/agent/wallet/withdraw")
        assert r.status_code == 422  # no Lightning address to send it to in this test
        assert (await c.delete("/api/v1/agent/wallet")).status_code == 422  # still has sats
        agent_env.wallets[dev_user.id].balance = 0
        assert (await c.delete("/api/v1/agent/wallet")).status_code == 204
    from xp_core.services.closure import close_account

    out = await close_account(session, dev_user, get_settings())
    assert out["erased"]["agent_keys"] == 1 and out["erased"]["agent_payments"] == 1
