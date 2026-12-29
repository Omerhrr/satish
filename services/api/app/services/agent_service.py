"""Agent access: what an AI assistant (Claude over MCP) may do with Satish.

Security model, in one place:

- An agent key (``sat_agent_...``) is made in the app, shown once and stored
  as a hash. It has scopes (read, request, pay) and two payment limits, can be
  paused or revoked at any time, and every use is recorded.
- The main wallet's keys stay on the owner's phone. An assistant can never
  move that money by itself: payments from it become *approvals*, a Telegram
  message the owner opens and pays (or declines) in the wallet with the
  normal review, @username signature checks and daily limit.
- Small Lightning payments can go from the *agent wallet*, a separate hot
  wallet the owner funds. These need the ``pay`` scope, must fit the key's
  per-payment and per-day limits (fees included) and the server ceilings,
  and the owner gets a Telegram message for each one.
- Bitcoin (on-chain) payments always need approval.
"""

from __future__ import annotations

import asyncio
import hashlib
import re
import secrets
from datetime import UTC, datetime, timedelta

import httpx
from app.services import agent_wallet as aw
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from xp_core.config import Settings, get_settings
from xp_core.logging import get_logger
from xp_core.models.entities import (
    AgentKey,
    AgentPayment,
    AgentWallet,
    Notification,
    TelegramAccount,
    User,
    WalletHandle,
)

log = get_logger(__name__)

KEY_PREFIX = "sat_agent_"
SCOPES = ("read", "request", "pay")
MAX_KEYS = 5
OPEN_STATUSES = ("sent", "pending")  # count against the daily limit


_key_locks: dict[str, asyncio.Lock] = {}


def _lock(key_id: str) -> asyncio.Lock:
    """One payment at a time per key, so two at once can't both fit under the daily limit."""
    return _key_locks.setdefault(key_id, asyncio.Lock())


class AgentError(Exception):
    """Something the assistant should be told plainly (not a crash)."""


def _now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def hash_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def new_key_secret() -> str:
    return KEY_PREFIX + secrets.token_urlsafe(32)


async def resolve_key(session: AsyncSession, token: str) -> tuple[User, AgentKey] | None:
    if not token.startswith(KEY_PREFIX):
        return None
    k = await session.scalar(select(AgentKey).where(AgentKey.key_hash == hash_key(token), AgentKey.revoked_at.is_(None)))
    if k is None:
        return None
    user = await session.get(User, k.user_id)
    if user is None:
        return None
    k.last_used_at = _now()
    await session.commit()
    return user, k


def require(key: AgentKey, scope: str) -> None:
    if scope not in (key.scopes or []):
        raise AgentError(f"This key isn't allowed to do that (needs the '{scope}' permission). The owner can change it in Satish → Connect to Claude.")
    if key.paused:
        raise AgentError("The owner has paused this key in Satish.")


# ------------------------------------------------------------------ destinations

_BOLT11 = re.compile(r"^(lnbc|lntb|lntbs|lnbcrt|lntbs)([0-9]+[munp]?)?1[02-9ac-hj-np-z]+$")
_LN_ADDRESS = re.compile(r"^[a-z0-9._+-]+@[a-z0-9-]+(\.[a-z0-9-]+)+$")
_USERNAME = re.compile(r"^@?[a-z0-9_]{3,32}$")
_BTC = re.compile(r"^(bc1|tb1|bcrt1)[02-9ac-hj-np-z]{8,87}$|^[123mn][1-9A-HJ-NP-Za-km-z]{25,34}$")
_SPARK = re.compile(r"^(sp|sprt|spt|sparkrt|spark)1[02-9ac-hj-np-z]{20,}$")


def bolt11_amount_sats(invoice: str) -> int | None:
    m = re.match(r"^ln(?:bcrt|bc|tbs|tb)(\d+)([munp]?)1", invoice.lower())
    if not m:
        return None
    n = int(m.group(1))
    mult = {"": 100_000_000, "m": 100_000, "u": 100, "n": 0.1, "p": 0.0001}[m.group(2)]
    return int(n * mult)


def classify(destination: str) -> tuple[str, str]:
    """-> (kind, cleaned). kind: username | lightning | bitcoin."""
    d = destination.strip()
    low = d.lower()
    for pre in ("lightning:", "bitcoin:"):
        if low.startswith(pre):
            d = d[len(pre):]
            low = d.lower()
            if pre == "bitcoin:":
                d = d.split("?", 1)[0]
                return ("bitcoin", d) if _BTC.match(d) else ("unknown", d)
    if _BOLT11.match(low):
        return "lightning", low
    if _LN_ADDRESS.match(low) and not low.startswith("@"):
        return "lightning", low
    if _SPARK.match(low):
        return "lightning", low
    if _BTC.match(d):
        return "bitcoin", d
    if _USERNAME.match(low):
        return "username", low.lstrip("@")
    return "unknown", d


async def username_spark(session: AsyncSession, username: str, settings: Settings) -> str | None:
    h = await session.scalar(
        select(WalletHandle).where(
            func.lower(WalletHandle.username) == username.lower(),
            WalletHandle.network == settings.onchain_network,
            WalletHandle.status == "active",
        )
    )
    if h is None:
        raise AgentError(f"There's no Satish user @{username}.")
    return h.spark_address if h.spark_network == settings.tk_lightning_network else None


# ------------------------------------------------------------------ agent wallet


async def wallet_row(session: AsyncSession, user: User) -> AgentWallet | None:
    return await session.get(AgentWallet, user.id)


async def open_wallet(session: AsyncSession, user: User, settings: Settings, create: bool = False) -> aw.UserWallet:
    row = await wallet_row(session, user)
    if row is None:
        if not create:
            raise AgentError("There's no agent wallet yet. The owner can set one up in Satish → Connect to Claude.")
        row = AgentWallet(user_id=user.id, network=settings.tk_lightning_network, mnemonic_enc=aw.encrypt(settings, aw.new_mnemonic()))
        session.add(row)
        await session.commit()
    return await aw.get_backend(settings).open(user.id, aw.decrypt(settings, row.mnemonic_enc), row.network)


async def spent_today(session: AsyncSession, key: AgentKey) -> int:
    since = _now() - timedelta(hours=24)
    total = await session.scalar(
        select(func.coalesce(func.sum(AgentPayment.amount_sats + func.coalesce(AgentPayment.fee_sats, 0)), 0)).where(
            AgentPayment.key_id == key.id,
            AgentPayment.route == "agent_wallet",
            AgentPayment.status.in_(OPEN_STATUSES),
            AgentPayment.created_at >= since,
        )
    )
    return int(total or 0)


def limits(key: AgentKey, settings: Settings) -> tuple[int, int]:
    return (
        min(key.max_per_payment_sats, settings.agent_max_per_payment_sats),
        min(key.max_per_day_sats, settings.agent_max_per_day_sats),
    )


# ------------------------------------------------------------------ paying


def _payment_out(p: AgentPayment) -> dict:
    return {
        "id": p.id,
        "status": p.status,
        "route": p.route,
        "to": p.destination if p.destination_kind != "lightning" or len(p.destination) < 80 else p.destination[:24] + "…",
        "kind": p.destination_kind,
        "amount_sats": p.amount_sats,
        "fee_sats": p.fee_sats,
        "note": p.note,
        "reason": p.reason,
        "created_at": p.created_at.isoformat() + "Z",
        "decided_at": p.decided_at.isoformat() + "Z" if p.decided_at else None,
    }


payment_out = _payment_out


async def pay(
    session: AsyncSession,
    user: User,
    key: AgentKey,
    destination: str,
    amount_sats: int | None,
    note: str | None,
    idempotency_key: str | None,
    settings: Settings | None = None,
) -> dict:
    settings = settings or get_settings()
    require(key, "pay")
    async with _lock(key.id):
        return await _pay_locked(session, user, key, destination, amount_sats, note, idempotency_key, settings)


async def _pay_locked(session, user, key, destination, amount_sats, note, idempotency_key, settings) -> dict:
    if idempotency_key:
        prior = await session.scalar(
            select(AgentPayment).where(AgentPayment.key_id == key.id, AgentPayment.idempotency_key == idempotency_key)
        )
        if prior is not None:
            return _payment_out(prior)

    kind, cleaned = classify(destination)
    if kind == "unknown":
        raise AgentError("I don't recognise that destination. Use a Satish @username, a Lightning invoice or address, or a Bitcoin address.")
    if kind == "lightning" and _BOLT11.match(cleaned):
        inv_amount = bolt11_amount_sats(cleaned)
        if inv_amount and amount_sats and inv_amount != amount_sats:
            raise AgentError(f"That invoice is for {inv_amount:,} sats, not {amount_sats:,}.")
        amount_sats = inv_amount or amount_sats
    if not amount_sats or amount_sats <= 0:
        raise AgentError("Say how much to pay (in sats, or with a currency).")
    if amount_sats > 100_000_000_00:
        raise AgentError("That amount is too large.")

    p = AgentPayment(
        id=secrets.token_hex(6), user_id=user.id, key_id=key.id, route="approval", status="awaiting_approval",
        destination=cleaned if kind != "username" else "@" + cleaned, destination_kind=kind,
        amount_sats=amount_sats, note=(note or "")[:140] or None, idempotency_key=idempotency_key,
    )

    # Try the agent wallet first: Lightning only, within limits.
    reason = None
    per_payment, per_day = limits(key, settings)
    target = cleaned
    if kind == "bitcoin":
        reason = "Bitcoin payments always need your approval."
    elif not aw.enabled(settings) or await wallet_row(session, user) is None:
        reason = "No agent wallet is set up, so this needs your approval."
    elif amount_sats > per_payment:
        reason = f"Above this key's limit of {per_payment:,} sats per payment."
    else:
        if kind == "username":
            target = await username_spark(session, cleaned, settings) or ""
            if not target:
                reason = f"@{cleaned} has no Lightning address yet, so this goes from your main wallet."
    if reason is None:
        used = await spent_today(session, key)
        try:
            w = await open_wallet(session, user, settings)
            prep = await w.prepare(target, None if _BOLT11.match(target) and bolt11_amount_sats(target) else amount_sats)
        except aw.AgentSendError as exc:
            raise AgentError(str(exc)) from exc
        except AgentError:
            raise
        except Exception as exc:
            log.warning("agent_prepare_failed", error=type(exc).__name__)
            prep = None
            reason = "The agent wallet couldn't prepare this payment (low balance or no route)."
        if prep is not None:
            max_fee = max(10, amount_sats // 50)  # 2%, at least 10 sats
            if prep.fee_sats > max_fee:
                reason = f"The network fee ({prep.fee_sats:,} sats) is unusually high."
            elif used + prep.amount_sats + prep.fee_sats > per_day:
                reason = f"Above this key's daily limit of {per_day:,} sats ({used:,} used in the last 24 hours)."
            else:
                try:
                    balance = await w.balance_sats()
                except Exception:
                    balance = None
                if balance is not None and balance < prep.amount_sats + prep.fee_sats:
                    reason = f"The agent wallet has {balance:,} sats, not enough for this."
                else:
                    p.route, p.status, p.fee_sats = "agent_wallet", "pending", prep.fee_sats
                    session.add(p)
                    await session.commit()  # reserve against the daily limit before sending
                    try:
                        status, ref = await w.send(prep, idempotency_key=f"agent-{p.id}", comment=note)
                    except Exception as exc:
                        log.warning("agent_send_failed", error=type(exc).__name__)
                        p.status, p.reason = "failed", "The payment failed. Nothing was sent."
                        await session.commit()
                        return _payment_out(p)
                    p.status, p.payment_ref, p.decided_at = status, ref, _now()
                    session.add(Notification(user_id=user.id, kind="agent.paid", payload={
                        "key_name": key.name, "amount_sats": p.amount_sats, "fee_sats": p.fee_sats,
                        "to": p.destination if kind == "username" else "a Lightning wallet", "note": p.note, "id": p.id,
                    }))
                    await session.commit()
                    return _payment_out(p)

    # Needs the owner: an approval on their phone.
    p.reason = reason
    session.add(p)
    await session.commit()
    await notify_approval(session, user, key, p, settings)
    return _payment_out(p)


def approval_link(payment_id: str, settings: Settings) -> str:
    from app.api.v1.group_pay import mini_app_link

    link = mini_app_link(f"ap_{payment_id}")
    if "?gp=" in link:
        link = link.split("?gp=", 1)[0] + f"?ap={payment_id}"
    return link


def approval_text(key_name: str, p: AgentPayment) -> str:
    to = p.destination if p.destination_kind != "lightning" or len(p.destination) < 60 else "a Lightning invoice"
    lines = [f"🤖 {key_name} wants to pay {p.amount_sats:,} sats to {to}."]
    if p.note:
        lines.append(f"Note: {p.note}")
    if p.reason:
        lines.append(f"Why it's asking you: {p.reason}")
    lines.append("Only approve if you asked for this. Nothing is sent until you confirm in your wallet.")
    return "\n".join(lines)


async def notify_approval(session: AsyncSession, user: User, key: AgentKey, p: AgentPayment, settings: Settings) -> None:
    note = Notification(user_id=user.id, kind="agent.approval", payload={
        "key_name": key.name, "id": p.id, "amount_sats": p.amount_sats, "to": p.destination, "note": p.note, "reason": p.reason,
    })
    session.add(note)
    await session.commit()
    chat = await session.scalar(select(TelegramAccount.telegram_user_id).where(TelegramAccount.user_id == user.id))
    if not (settings.telegram_bot_token and chat):
        return
    try:
        async with httpx.AsyncClient(timeout=8) as client:
            r = await client.post(
                f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage",
                json={
                    "chat_id": chat,
                    "text": approval_text(key.name, p),
                    "reply_markup": {"inline_keyboard": [[{"text": "Review in Satish", "url": approval_link(p.id, settings)}]]},
                },
            )
        if r.status_code == 200:
            note.relay_status, note.relayed_at, note.relay_detail = "sent", _now(), "sent directly with a review button"
            await session.commit()
    except httpx.HTTPError as exc:
        log.info("agent_approval_push_failed", error=type(exc).__name__)


async def expire_old(session: AsyncSession, user_id: str, settings: Settings) -> None:
    cutoff = _now() - timedelta(minutes=settings.agent_approval_ttl_minutes)
    rows = (await session.execute(
        select(AgentPayment).where(
            AgentPayment.user_id == user_id, AgentPayment.status == "awaiting_approval", AgentPayment.created_at < cutoff
        )
    )).scalars().all()
    for r in rows:
        r.status, r.decided_at = "expired", _now()
    if rows:
        await session.commit()
