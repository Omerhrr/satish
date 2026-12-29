"""Satish data model.

The server never stores keys or balances. Tables left over from removed
features (the old server wallet, Satish AI and TK credits) stay in existing
databases but have no models here.

Conventions:
- UTC datetimes, integer satoshi amounts (never floats),
  UUID string PKs for portability across SQLite (dev) and Postgres (prod).
- Constraints encode invariants at the DB level where feasible.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from xp_core.db import Base, new_id, utcnow

# users & identity


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    status: Mapped[str] = mapped_column(String(32), default="active")  # active|suspended|closed
    display_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    telegram_accounts: Mapped[list[TelegramAccount]] = relationship(back_populates="user")


class TelegramAccount(Base):
    __tablename__ = "telegram_accounts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    telegram_user_id: Mapped[int] = mapped_column(BigInteger, unique=True)
    username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    linked_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    status: Mapped[str] = mapped_column(String(32), default="linked")

    user: Mapped[User] = relationship(back_populates="telegram_accounts")


class Session(Base):
    __tablename__ = "sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    # Phase-2 hardening: visibility + audit for the session lifecycle UI.
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_via: Mapped[str] = mapped_column(String(32), default="miniapp")


class DeviceLink(Base):
    """Browser-extension sign-in: the extension shows a short code, the user
    sends ``/link CODE`` to the bot, and the extension (polling with a secret
    only it knows) receives a session for the same Telegram account."""

    __tablename__ = "device_links"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    code: Mapped[str] = mapped_column(String(12), index=True)
    poll_hash: Mapped[str] = mapped_column(String(64), unique=True)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    linked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


# wallets


class PriceAlert(Base):
    """'Tell me when bitcoin goes above ₦150m' - checked every minute,
    sent once via Telegram, then switched off."""

    __tablename__ = "price_alerts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    currency: Mapped[str] = mapped_column(String(8))
    direction: Mapped[str] = mapped_column(String(8))  # above | below
    target: Mapped[float] = mapped_column(Float)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    triggered_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class SavingsGoal(Base):
    """'₦50k school fees by December' - progress is computed on the phone
    from the wallet balance (the server never sees it); this row only holds
    the goal so it follows the user across devices."""

    __tablename__ = "savings_goals"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(80))
    target_amount: Mapped[float] = mapped_column(Float)
    currency: Mapped[str] = mapped_column(String(8))  # SAT or a fiat code
    deadline: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    weekly_reminder: Mapped[bool] = mapped_column(Boolean, default=False)
    reached_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class GroupPayment(Base):
    """A payment card posted in a Telegram group by the Satish bot.

    kind=pay: "/pay ₦2000 @musa" - one payment to @musa.
    kind=split: "/split ₦10000 @a @b dinner" - everyone named pays their
    share to the person who split it. People tap the card, pay from their
    own wallet in the Mini App, and the card ticks them off. Keys never
    touch the chat; the server only records who said they paid."""

    __tablename__ = "group_payments"

    id: Mapped[str] = mapped_column(String(16), primary_key=True)
    kind: Mapped[str] = mapped_column(String(8))  # pay | split
    creator_user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    to_username: Mapped[str] = mapped_column(String(32))  # Satish @username that gets paid
    amount_sats: Mapped[int] = mapped_column(BigInteger)  # per person
    display: Mapped[str] = mapped_column(String(64))  # "₦2,500" as typed
    note: Mapped[str | None] = mapped_column(String(140), nullable=True)
    participants: Mapped[list | None] = mapped_column(JSON, nullable=True)  # telegram usernames (split)
    paid: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # who -> txid/ref
    declined: Mapped[list | None] = mapped_column(JSON, nullable=True)  # who said no (split)
    pay_url: Mapped[str | None] = mapped_column(String(255), nullable=True)  # t.me link that opens the Mini App
    chat_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    message_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class AuditEvent(Base):
    """Security and business event trail. Never store secrets in metadata."""

    __tablename__ = "audit_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    actor_type: Mapped[str] = mapped_column(String(32))  # user|agent|system|admin
    actor_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    event_type: Mapped[str] = mapped_column(String(64), index=True)
    resource_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    resource_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    request_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    metadata_redacted: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)

    __table_args__ = (
        Index("ix_audit_event_resource", "event_type", "resource_type", "resource_id"),
    )


class Notification(Base):
    """A message for a user (payment arrived, request paid, price alert...).

    Persisted and API-readable. The relay fields record exactly ONE push
    decision per notification:
    ``relay_status`` is sent | refused | unknown | skipped, set together with
    ``relayed_at``; unknown outcomes are never retried automatically.
    """

    __tablename__ = "notifications"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    kind: Mapped[str] = mapped_column(String(64))
    payload: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    # Left over from the removed automation feature; always empty now.
    job_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    run_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    read_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    relayed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    relay_status: Mapped[str | None] = mapped_column(String(16), nullable=True)
    relay_detail: Mapped[str | None] = mapped_column(String(512), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)


class WalletHandle(Base):
    """A public @username for a user's on-device wallet (per network).

    The server never holds keys. It stores the username, the wallet's
    identity PUBLIC key, and a pool of receive addresses each signed by that
    key (HandleAddress), so payers' phones can verify an address really came
    from @username even if this server were compromised.
    status: active | released (old names stay reserved for a while).
    """

    __tablename__ = "wallet_handles"
    __table_args__ = (UniqueConstraint("network", "username", name="uq_handle_network_username"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    network: Mapped[str] = mapped_column(String(16))
    username: Mapped[str] = mapped_column(String(32))
    identity_pubkey: Mapped[str] = mapped_column(String(66))
    status: Mapped[str] = mapped_column(String(16), default="active")
    released_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # Lightning (Spark) address published by the owner's phone, signed by the identity key.
    spark_address: Mapped[str | None] = mapped_column(String(300), nullable=True)
    spark_signature: Mapped[str | None] = mapped_column(String(160), nullable=True)
    spark_network: Mapped[str | None] = mapped_column(String(16), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class HandleAddress(Base):
    """One signed receive address in a user's pool. status: available | issued."""

    __tablename__ = "handle_addresses"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    network: Mapped[str] = mapped_column(String(16), index=True)
    identity_pubkey: Mapped[str] = mapped_column(String(66))
    address: Mapped[str] = mapped_column(String(100), unique=True)
    derivation_index: Mapped[int] = mapped_column(Integer)
    signature: Mapped[str] = mapped_column(String(160))
    status: Mapped[str] = mapped_column(String(16), default="available", index=True)
    issued_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class PaymentRequest(Base):
    """A shareable request to pay a user (link + QR). status: open | paid | cancelled."""

    __tablename__ = "payment_requests"

    id: Mapped[str] = mapped_column(String(24), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    network: Mapped[str] = mapped_column(String(16))
    username: Mapped[str] = mapped_column(String(32))
    address: Mapped[str] = mapped_column(String(100))
    signature: Mapped[str] = mapped_column(String(160))
    identity_pubkey: Mapped[str] = mapped_column(String(66))
    amount_sats: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    note: Mapped[str | None] = mapped_column(String(140), nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="open", index=True)
    paid_sats: Mapped[int] = mapped_column(BigInteger, default=0)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    checked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    # Developer API: who made it and the developer's own reference data.
    api_key_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    meta: Mapped[dict | None] = mapped_column("metadata", JSON, nullable=True)
    redirect_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    # Lightning (developer API): an invoice from Satish's wallet; once paid the
    # sats are forwarded to the owner's Lightning (Spark) address.
    ln_invoice: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    ln_destination: Mapped[str | None] = mapped_column(String(300), nullable=True)
    paid_via: Mapped[str | None] = mapped_column(String(16), nullable=True)  # onchain | lightning
    forward_status: Mapped[str | None] = mapped_column(String(16), nullable=True)  # pending | sent | failed
    forward_ref: Mapped[str | None] = mapped_column(String(128), nullable=True)
    forward_attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    forward_error: Mapped[str | None] = mapped_column(String(300), nullable=True)


class ApiKey(Base):
    """A developer API key. Only a hash is stored; the key is shown once."""

    __tablename__ = "api_keys"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(60))
    prefix: Mapped[str] = mapped_column(String(20))  # shown in lists, e.g. sk_test_ab12
    key_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    network: Mapped[str] = mapped_column(String(16))  # testnet | mainnet
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class WebhookEndpoint(Base):
    """Where Satish posts events (request.paid) for a developer, signed with
    HMAC-SHA256 using the endpoint's secret."""

    __tablename__ = "webhook_endpoints"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    url: Mapped[str] = mapped_column(String(500))
    secret: Mapped[str] = mapped_column(String(80))  # whsec_..., shown to its owner
    events: Mapped[list | None] = mapped_column(JSON, nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class WebhookDelivery(Base):
    """One event to one endpoint, retried with backoff until it gets a 2xx."""

    __tablename__ = "webhook_deliveries"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    endpoint_id: Mapped[str] = mapped_column(ForeignKey("webhook_endpoints.id"), index=True)
    event: Mapped[str] = mapped_column(String(40))
    payload: Mapped[dict] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(16), default="pending", index=True)  # pending | delivered | failed
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    last_status_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_error: Mapped[str | None] = mapped_column(String(300), nullable=True)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class WalletAlertSetting(Base):
    """A user's opt-in for Telegram messages when their wallet receives bitcoin."""

    __tablename__ = "wallet_alert_settings"
    __table_args__ = (UniqueConstraint("user_id", "network", name="uq_wallet_alert_user_network"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    network: Mapped[str] = mapped_column(String(16))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class WatchedAddress(Base):
    """A receive address the user asked us to watch for incoming payments.

    Watch-only: an address, never a key. ``seen`` maps txid -> "p" (pending)
    or "c" (confirmed) so each payment produces at most one "received" and one
    "confirmed" message. The first check only records existing payments
    (``baseline``), so turning alerts on never replays old history.
    """

    __tablename__ = "watched_addresses"
    __table_args__ = (UniqueConstraint("user_id", "address", name="uq_watched_user_address"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    network: Mapped[str] = mapped_column(String(16), index=True)
    address: Mapped[str] = mapped_column(String(100))
    seen: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    baseline: Mapped[bool] = mapped_column(Boolean, default=False)
    checked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)



class AgentKey(Base):
    """A key that lets an AI assistant (Claude, over MCP) use Satish for its owner.

    Stored only as a hash and shown once. Scopes say what it may do; the two
    limits cap what it may pay from the agent wallet without asking. Anything
    bigger is sent to the owner's phone for approval."""

    __tablename__ = "agent_keys"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(60))
    prefix: Mapped[str] = mapped_column(String(16))
    key_hash: Mapped[str] = mapped_column(String(64), unique=True)
    scopes: Mapped[list] = mapped_column(JSON)  # read | request | pay
    max_per_payment_sats: Mapped[int] = mapped_column(BigInteger, default=0)
    max_per_day_sats: Mapped[int] = mapped_column(BigInteger, default=0)
    paused: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class AgentWallet(Base):
    """A small Lightning wallet the owner funds for their AI assistant.

    Unlike the main wallet, its phrase is on the server (encrypted with
    XP_AGENT_WALLET_KEY), so the assistant can pay without the phone. Keep
    only spending money in it; the owner can withdraw everything any time."""

    __tablename__ = "agent_wallets"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)
    network: Mapped[str] = mapped_column(String(16))
    mnemonic_enc: Mapped[str] = mapped_column(String(512))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class AgentPayment(Base):
    """Every payment an assistant asked for, paid or not.

    route=agent_wallet: paid from the agent wallet within the key's limits.
    route=approval: waiting for (or decided by) the owner on their phone."""

    __tablename__ = "agent_payments"

    id: Mapped[str] = mapped_column(String(16), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    key_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    route: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16))  # sent | pending | failed | awaiting_approval | approved | declined | expired
    destination: Mapped[str] = mapped_column(String(600))
    destination_kind: Mapped[str] = mapped_column(String(16))  # username | lightning | bitcoin
    amount_sats: Mapped[int] = mapped_column(BigInteger)
    fee_sats: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    note: Mapped[str | None] = mapped_column(String(140), nullable=True)
    reason: Mapped[str | None] = mapped_column(String(200), nullable=True)  # why it needs approval / why it failed
    payment_ref: Mapped[str | None] = mapped_column(String(128), nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

ALL_TABLES = [
    AgentKey,
    AgentWallet,
    AgentPayment,
    User,
    TelegramAccount,
    Session,
    DeviceLink,
    PriceAlert,
    SavingsGoal,
    GroupPayment,
    Notification,
    AuditEvent,
    WalletHandle,
    HandleAddress,
    PaymentRequest,
    ApiKey,
    WebhookEndpoint,
    WebhookDelivery,
    WalletAlertSetting,
    WatchedAddress,
]
