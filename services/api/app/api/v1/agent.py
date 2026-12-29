"""Connect to Claude: the owner's side of agent access (signed-in app session).

  GET    /agent                      keys, agent wallet, limits, waiting approvals
  POST   /agent/keys                 make a key (secret shown once)
  PATCH  /agent/keys/{id}            pause, limits, permissions
  DELETE /agent/keys/{id}            revoke
  POST   /agent/wallet               set up the agent wallet
  GET    /agent/wallet               balance and history
  POST   /agent/wallet/topup         an invoice to fund it
  POST   /agent/wallet/withdraw      send it back to the owner's own Lightning address
  DELETE /agent/wallet               forget it once it's empty
  GET    /agent/payments             everything assistants asked to pay
  GET    /agent/approvals/{id}       one approval, for the wallet to fill in
  POST   /agent/approvals/{id}/done  the owner paid it from their wallet
  POST   /agent/approvals/{id}/decline

The assistant's side is the MCP endpoint (app/api/mcp.py).
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from xp_core.config import get_settings
from xp_core.logging import get_logger
from xp_core.models.entities import AgentKey, AgentPayment
from xp_core.services import handles as handles_svc

from app.deps import CurrentUser, DbSession
from app.services import agent_service as svc
from app.services import agent_wallet as aw

log = get_logger(__name__)
router = APIRouter(prefix="/agent", tags=["agent"])

Scope = Literal["read", "request", "pay"]


def _now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _key_out(k: AgentKey, used: int | None = None) -> dict:
    s = get_settings()
    per_payment, per_day = svc.limits(k, s)
    return {
        "id": k.id, "name": k.name, "prefix": k.prefix, "scopes": k.scopes, "paused": k.paused,
        "max_per_payment_sats": per_payment, "max_per_day_sats": per_day, "spent_today_sats": used,
        "created_at": k.created_at.isoformat() + "Z",
        "last_used_at": k.last_used_at.isoformat() + "Z" if k.last_used_at else None,
    }


@router.get("")
async def overview(user: CurrentUser, session: DbSession) -> dict:
    s = get_settings()
    await svc.expire_old(session, user.id, s)
    keys = (await session.execute(
        select(AgentKey).where(AgentKey.user_id == user.id, AgentKey.revoked_at.is_(None)).order_by(AgentKey.created_at)
    )).scalars().all()
    waiting = (await session.execute(
        select(AgentPayment).where(AgentPayment.user_id == user.id, AgentPayment.status == "awaiting_approval")
        .order_by(AgentPayment.created_at.desc())
    )).scalars().all()
    row = await svc.wallet_row(session, user)
    return {
        "keys": [_key_out(k, await svc.spent_today(session, k)) for k in keys],
        "wallet": {"available": aw.enabled(s), "exists": row is not None, "network": row.network if row else s.tk_lightning_network},
        "ceilings": {
            "max_per_payment_sats": s.agent_max_per_payment_sats,
            "max_per_day_sats": s.agent_max_per_day_sats,
            "max_wallet_sats": s.agent_max_wallet_sats,
        },
        "approvals": [svc.payment_out(p) for p in waiting],
    }


class KeyIn(BaseModel):
    name: str = Field(default="Claude", min_length=1, max_length=60)
    scopes: list[Scope] = Field(default_factory=lambda: ["read", "request", "pay"])
    max_per_payment_sats: int = Field(default=5_000, ge=0)
    max_per_day_sats: int = Field(default=20_000, ge=0)


@router.post("/keys", status_code=status.HTTP_201_CREATED)
async def create_key(payload: KeyIn, user: CurrentUser, session: DbSession) -> dict:
    s = get_settings()
    count = len((await session.execute(
        select(AgentKey.id).where(AgentKey.user_id == user.id, AgentKey.revoked_at.is_(None))
    )).all())
    if count >= svc.MAX_KEYS:
        raise HTTPException(422, f"You can have up to {svc.MAX_KEYS} keys. Revoke one first.")
    secret = svc.new_key_secret()
    k = AgentKey(
        user_id=user.id, name=payload.name.strip(), prefix=secret[:16], key_hash=svc.hash_key(secret),
        scopes=sorted(set(payload.scopes or ["read"]) | {"read"}),
        max_per_payment_sats=min(payload.max_per_payment_sats, s.agent_max_per_payment_sats),
        max_per_day_sats=min(payload.max_per_day_sats, s.agent_max_per_day_sats),
    )
    session.add(k)
    await session.commit()
    log.info("agent_key_created", user_id=user.id, key_id=k.id, scopes=k.scopes)
    return {**_key_out(k, 0), "secret": secret, "mcp_path": f"/mcp/{secret}"}


class KeyPatch(BaseModel):
    paused: bool | None = None
    scopes: list[Scope] | None = None
    max_per_payment_sats: int | None = Field(default=None, ge=0)
    max_per_day_sats: int | None = Field(default=None, ge=0)
    name: str | None = Field(default=None, min_length=1, max_length=60)


async def _own_key(session, user, key_id: str) -> AgentKey:
    k = await session.get(AgentKey, key_id)
    if k is None or k.user_id != user.id or k.revoked_at is not None:
        raise HTTPException(404, "No such key.")
    return k


@router.patch("/keys/{key_id}")
async def update_key(key_id: str, payload: KeyPatch, user: CurrentUser, session: DbSession) -> dict:
    s = get_settings()
    k = await _own_key(session, user, key_id)
    if payload.paused is not None:
        k.paused = payload.paused
    if payload.scopes is not None:
        k.scopes = sorted(set(payload.scopes) | {"read"})
    if payload.max_per_payment_sats is not None:
        k.max_per_payment_sats = min(payload.max_per_payment_sats, s.agent_max_per_payment_sats)
    if payload.max_per_day_sats is not None:
        k.max_per_day_sats = min(payload.max_per_day_sats, s.agent_max_per_day_sats)
    if payload.name:
        k.name = payload.name.strip()
    await session.commit()
    return _key_out(k, await svc.spent_today(session, k))


@router.delete("/keys/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_key(key_id: str, user: CurrentUser, session: DbSession) -> None:
    k = await _own_key(session, user, key_id)
    k.revoked_at = _now()
    await session.commit()
    log.info("agent_key_revoked", user_id=user.id, key_id=k.id)


# ------------------------------------------------------------------ agent wallet


def _wallet_error(exc: Exception) -> HTTPException:
    if isinstance(exc, (aw.AgentWalletUnavailable, svc.AgentError)):
        return HTTPException(503, str(exc))
    log.warning("agent_wallet_error", error=type(exc).__name__)
    return HTTPException(503, "The agent wallet can't be reached right now.")


@router.post("/wallet", status_code=status.HTTP_201_CREATED)
async def create_wallet(user: CurrentUser, session: DbSession) -> dict:
    s = get_settings()
    if not aw.enabled(s):
        raise HTTPException(503, "The agent wallet is off on this server.")
    try:
        w = await svc.open_wallet(session, user, s, create=True)
        return {"exists": True, "balance_sats": await w.balance_sats()}
    except Exception as exc:
        raise _wallet_error(exc) from exc


@router.get("/wallet")
async def get_wallet(user: CurrentUser, session: DbSession) -> dict:
    s = get_settings()
    if await svc.wallet_row(session, user) is None:
        return {"exists": False, "available": aw.enabled(s)}
    try:
        w = await svc.open_wallet(session, user, s)
        return {"exists": True, "available": True, "balance_sats": await w.balance_sats(), "history": await w.history(20)}
    except Exception as exc:
        raise _wallet_error(exc) from exc


class AmountIn(BaseModel):
    amount_sats: int | None = Field(default=None, ge=1)


@router.post("/wallet/topup")
async def topup(payload: AmountIn, user: CurrentUser, session: DbSession) -> dict:
    s = get_settings()
    try:
        w = await svc.open_wallet(session, user, s)
        balance = await w.balance_sats()
        room = s.agent_max_wallet_sats - balance
        if room <= 0 or (payload.amount_sats or 0) > room:
            raise HTTPException(422, f"The agent wallet can hold up to {s.agent_max_wallet_sats:,} sats; it has {balance:,}.")
        invoice = await w.receive_invoice(payload.amount_sats, "Satish agent wallet top-up")
        return {"invoice": invoice, "balance_sats": balance}
    except HTTPException:
        raise
    except Exception as exc:
        raise _wallet_error(exc) from exc


@router.post("/wallet/withdraw")
async def withdraw(payload: AmountIn, user: CurrentUser, session: DbSession) -> dict:
    """Send agent wallet money to the owner's own @username Lightning address (all of it by default)."""
    s = get_settings()
    handle = await handles_svc.my_handle(session, user, s.onchain_network)
    if handle is None or not handle.spark_address or handle.spark_network != s.tk_lightning_network:
        raise HTTPException(422, "Turn on Lightning in your wallet first, so there's somewhere to send it.")
    try:
        w = await svc.open_wallet(session, user, s)
        balance = await w.balance_sats()
        amount = payload.amount_sats or balance
        if amount <= 0 or amount > balance:
            raise HTTPException(422, f"The agent wallet has {balance:,} sats.")
        prep = await w.prepare(handle.spark_address, amount)
        if prep.amount_sats + prep.fee_sats > balance:
            prep = await w.prepare(handle.spark_address, balance - prep.fee_sats)
        status_, ref = await w.send(prep, idempotency_key=f"withdraw-{user.id}-{int(_now().timestamp())}", comment=None)
        return {"status": status_, "amount_sats": prep.amount_sats, "fee_sats": prep.fee_sats, "ref": ref}
    except HTTPException:
        raise
    except Exception as exc:
        raise _wallet_error(exc) from exc


@router.delete("/wallet", status_code=status.HTTP_204_NO_CONTENT)
async def remove_wallet(user: CurrentUser, session: DbSession) -> None:
    """Forget an empty agent wallet (needed before closing the account)."""
    s = get_settings()
    row = await svc.wallet_row(session, user)
    if row is None:
        return
    try:
        balance = await (await svc.open_wallet(session, user, s)).balance_sats()
    except Exception as exc:
        raise _wallet_error(exc) from exc
    if balance > 0:
        raise HTTPException(422, f"The agent wallet still has {balance:,} sats. Move them back first.")
    await session.delete(row)
    await session.commit()


# ------------------------------------------------------------------ payments and approvals


@router.get("/payments")
async def payments(user: CurrentUser, session: DbSession, limit: int = Query(default=30, ge=1, le=100)) -> dict:
    await svc.expire_old(session, user.id, get_settings())
    rows = (await session.execute(
        select(AgentPayment).where(AgentPayment.user_id == user.id).order_by(AgentPayment.created_at.desc()).limit(limit)
    )).scalars().all()
    return {"data": [svc.payment_out(p) for p in rows]}


async def _own_approval(session, user, payment_id: str) -> AgentPayment:
    await svc.expire_old(session, user.id, get_settings())
    p = await session.get(AgentPayment, payment_id)
    if p is None or p.user_id != user.id or p.route != "approval":
        raise HTTPException(404, "No such approval.")
    return p


@router.get("/approvals/{payment_id}")
async def get_approval(payment_id: str, user: CurrentUser, session: DbSession) -> dict:
    p = await _own_approval(session, user, payment_id)
    key = await session.get(AgentKey, p.key_id) if p.key_id else None
    out = svc.payment_out(p)
    out["destination"] = p.destination  # the full invoice, for the wallet to pay
    out["key_name"] = key.name if key else "An assistant"
    return out


class DoneIn(BaseModel):
    ref: str | None = Field(default=None, max_length=128)


@router.post("/approvals/{payment_id}/done")
async def approval_done(payment_id: str, payload: DoneIn, user: CurrentUser, session: DbSession) -> dict:
    p = await _own_approval(session, user, payment_id)
    if p.status != "awaiting_approval":
        raise HTTPException(409, f"This approval is already {p.status}.")
    p.status, p.payment_ref, p.decided_at = "approved", payload.ref, _now()
    await session.commit()
    return svc.payment_out(p)


@router.post("/approvals/{payment_id}/decline")
async def approval_decline(payment_id: str, user: CurrentUser, session: DbSession) -> dict:
    p = await _own_approval(session, user, payment_id)
    if p.status != "awaiting_approval":
        raise HTTPException(409, f"This approval is already {p.status}.")
    p.status, p.decided_at = "declined", _now()
    await session.commit()
    return svc.payment_out(p)
