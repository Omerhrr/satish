"""Self-serve account export and closure.

``export_user_data`` returns one JSON document with everything the server
keeps about a user. Secrets (session and API key hashes, webhook signing
secrets) are never exported, and the document says so.

``close_account``:
1. refuses, with the reasons, while a developer Lightning payment is still
   being forwarded to the user (money owed to them is never dropped);
2. hard-deletes the user's content and sign-ins (usernames, payment
   requests, alerts, goals, API keys, webhooks, notifications, devices);
3. deletes rows left over from features that no longer exist (Satish AI);
4. unlinks Telegram, drops the display name and marks the user closed. The
   user row stays only as an anchor for the audit trail.

Closing an account never touches the user's money: their wallet lives on
their device and their 12 words still control it.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, func, inspect, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from xp_core.logging import get_logger
from xp_core.models.entities import (
    AgentKey,
    AgentPayment,
    AgentWallet,
    ApiKey,
    AuditEvent,
    DeviceLink,
    GroupPayment,
    HandleAddress,
    Notification,
    PaymentRequest,
    PriceAlert,
    SavingsGoal,
    Session,
    TelegramAccount,
    User,
    WalletAlertSetting,
    WalletHandle,
    WatchedAddress,
    WebhookDelivery,
    WebhookEndpoint,
)

log = get_logger(__name__)

RETAINED_SURFACES = ["audit_events"]

CLOSURE_DISCLOSURES = [
    "Audit events are kept as the security trail; they no longer carry your name.",
    "Your bitcoin is not affected: your wallet lives on your device and your "
    "recovery phrase remains the only control over your funds.",
    "This action is permanent; the account cannot be restored.",
]

# Tables from removed features (Satish AI, TK credits). They may still exist
# in older databases; a closing user's rows in them are deleted too.
LEGACY_USER_TABLES = [
    "ai_memories",
    "chat_turns",
    "email_drafts",
    "approvals",
    "automation_runs",
    "scheduled_jobs",
    "artifacts",
    "connected_services",
]


class ClosureBlocked(Exception):
    """Closure preconditions unmet; carries precise reasons."""

    def __init__(self, reasons: list[str]):
        self.reasons = reasons
        super().__init__("; ".join(reasons))


def _dump(rows: list[Any], skip: frozenset[str] = frozenset()) -> list[dict[str, Any]]:
    out = []
    for row in rows:
        item = {c.name: getattr(row, c.name) for c in row.__table__.columns if c.name not in skip}
        for key, value in item.items():
            if isinstance(value, datetime):
                item[key] = value.isoformat()
        out.append(item)
    return out


async def _rows(session: AsyncSession, model: Any, *where: Any) -> list[Any]:
    return list((await session.execute(select(model).where(*where))).scalars().all())


async def export_user_data(session: AsyncSession, user: User) -> dict[str, Any]:
    """Full JSON export of the caller's data; secrets are never included."""
    uid = user.id
    endpoints = await _rows(session, WebhookEndpoint, WebhookEndpoint.user_id == uid)
    endpoint_ids = [e.id for e in endpoints]
    no_user = frozenset({"user_id"})
    sections: dict[str, Any] = {
        "profile": _dump([user], skip=frozenset({"id"})),
        "telegram_accounts": _dump(await _rows(session, TelegramAccount, TelegramAccount.user_id == uid), no_user),
        "sessions": _dump(await _rows(session, Session, Session.user_id == uid), frozenset({"user_id", "token_hash"})),
        "usernames": _dump(await _rows(session, WalletHandle, WalletHandle.user_id == uid), no_user),
        "username_addresses": _dump(await _rows(session, HandleAddress, HandleAddress.user_id == uid), no_user),
        "payment_requests": _dump(await _rows(session, PaymentRequest, PaymentRequest.user_id == uid), no_user),
        "group_payments_created": _dump(await _rows(session, GroupPayment, GroupPayment.creator_user_id == uid)),
        "price_alerts": _dump(await _rows(session, PriceAlert, PriceAlert.user_id == uid), no_user),
        "savings_goals": _dump(await _rows(session, SavingsGoal, SavingsGoal.user_id == uid), no_user),
        "wallet_alert_settings": _dump(await _rows(session, WalletAlertSetting, WalletAlertSetting.user_id == uid), no_user),
        "watched_addresses": _dump(await _rows(session, WatchedAddress, WatchedAddress.user_id == uid), no_user),
        "api_keys": _dump(await _rows(session, ApiKey, ApiKey.user_id == uid), frozenset({"user_id", "key_hash"})),
        "webhook_endpoints": _dump(endpoints, frozenset({"user_id", "secret"})),
        "webhook_deliveries": _dump(
            await _rows(session, WebhookDelivery, WebhookDelivery.endpoint_id.in_(endpoint_ids)) if endpoint_ids else []
        ),
        "notifications": _dump(await _rows(session, Notification, Notification.user_id == uid), no_user),
        "agent_keys": _dump(await _rows(session, AgentKey, AgentKey.user_id == uid), frozenset({"user_id", "key_hash"})),
        "agent_payments": _dump(await _rows(session, AgentPayment, AgentPayment.user_id == uid), no_user),
    }
    return {
        "generated_at": datetime.now(UTC).isoformat(),
        "user_id": uid,
        "sections": sections,
        "disclosures": [
            "Session, API key and agent key hashes, webhook signing secrets and the agent wallet phrase are not exported.",
            "Your wallet, balances, contacts and notes are on your device, not on the server.",
            "This export reflects the database at generation time.",
        ],
    }


async def _existing_tables(session: AsyncSession) -> set[str]:
    conn = await session.connection()
    return set(await conn.run_sync(lambda c: inspect(c).get_table_names()))


async def close_account(
    session: AsyncSession,
    user: User,
    settings: Any,
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Self-serve closure. Raises ClosureBlocked when something is still in flight."""
    now = now or datetime.now(UTC)
    uid = user.id

    reasons: list[str] = []
    forwarding = (
        await session.execute(
            select(func.count()).select_from(PaymentRequest).where(
                PaymentRequest.user_id == uid, PaymentRequest.forward_status == "pending"
            )
        )
    ).scalar_one()
    if forwarding:
        reasons.append(
            f"{forwarding} Lightning payment(s) are still being passed on to you - try again in a minute"
        )
    if await session.get(AgentWallet, uid) is not None:
        reasons.append(
            "you still have an agent wallet - move its sats back and remove it in Connect to Claude first"
        )
    if user.status == "closed":
        reasons.append("account is already closed")
    if reasons:
        raise ClosureBlocked(reasons)

    erased: dict[str, int] = {}

    async def _erase(name: str, model: Any, *where: Any) -> None:
        result = await session.execute(delete(model).where(*where))
        erased[name] = int(result.rowcount or 0)

    endpoint_ids = list(
        (await session.execute(select(WebhookEndpoint.id).where(WebhookEndpoint.user_id == uid))).scalars().all()
    )
    await _erase("sessions", Session, Session.user_id == uid)
    await _erase("device_links", DeviceLink, DeviceLink.user_id == uid)
    await _erase("notifications", Notification, Notification.user_id == uid)
    await _erase("payment_requests", PaymentRequest, PaymentRequest.user_id == uid)
    await _erase("username_addresses", HandleAddress, HandleAddress.user_id == uid)
    await _erase("usernames", WalletHandle, WalletHandle.user_id == uid)
    await _erase("watched_addresses", WatchedAddress, WatchedAddress.user_id == uid)
    await _erase("wallet_alert_settings", WalletAlertSetting, WalletAlertSetting.user_id == uid)
    await _erase("price_alerts", PriceAlert, PriceAlert.user_id == uid)
    await _erase("savings_goals", SavingsGoal, SavingsGoal.user_id == uid)
    await _erase("group_payments", GroupPayment, GroupPayment.creator_user_id == uid)
    if endpoint_ids:
        await _erase("webhook_deliveries", WebhookDelivery, WebhookDelivery.endpoint_id.in_(endpoint_ids))
    await _erase("webhook_endpoints", WebhookEndpoint, WebhookEndpoint.user_id == uid)
    await _erase("api_keys", ApiKey, ApiKey.user_id == uid)
    await _erase("agent_keys", AgentKey, AgentKey.user_id == uid)
    await _erase("agent_payments", AgentPayment, AgentPayment.user_id == uid)

    # Rows left over from removed features, where those tables still exist.
    tables = await _existing_tables(session)
    if "service_credentials" in tables and "connected_services" in tables:
        await session.execute(
            text(
                "DELETE FROM service_credentials WHERE connection_id IN "
                "(SELECT id FROM connected_services WHERE user_id = :u)"
            ),
            {"u": uid},
        )
    for table in LEGACY_USER_TABLES:
        if table in tables:
            result = await session.execute(text(f"DELETE FROM {table} WHERE user_id = :u"), {"u": uid})
            erased[table] = int(result.rowcount or 0)
    if "tasks" in tables:
        await session.execute(
            text("UPDATE tasks SET objective = '[erased on account closure]', deliverable = NULL WHERE user_id = :u"),
            {"u": uid},
        )

    await _erase("telegram_accounts", TelegramAccount, TelegramAccount.user_id == uid)
    await session.execute(update(User).where(User.id == uid).values(display_name=None, status="closed"))

    session.add(
        AuditEvent(
            actor_type="user",
            actor_id=uid,
            event_type="account.closed",
            resource_type="user",
            resource_id=uid,
            metadata_redacted={"erased": erased, "at": now.isoformat()},
        )
    )
    await session.commit()
    log.info("account_closed", user_id=uid, **erased)
    return {
        "status": "closed",
        "closed_at": now.isoformat(),
        "erased": erased,
        "anonymized": {"user_identity": 1},
        "retained": RETAINED_SURFACES,
        "disclosures": CLOSURE_DISCLOSURES,
    }
