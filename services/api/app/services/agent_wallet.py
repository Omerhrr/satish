"""The agent wallet: a small Lightning wallet an owner funds for their AI assistant.

Each user gets their own Breez SDK Spark wallet. Its 12 words are made on the
server and stored encrypted with XP_AGENT_WALLET_KEY (Fernet), so the
assistant can pay without the owner's phone. That makes it a hot wallet held
by the server: it is for spending money only, capped by the server ceilings
and each key's limits, and the owner can withdraw everything at any time.

The main Satish wallet is untouched: its keys stay on the phone, and anything
paid from it goes through the phone's own review (see agent_service).
"""

from __future__ import annotations

import asyncio
import contextlib
import os
import secrets
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Any, Protocol

from xp_core.config import Settings
from xp_core.logging import get_logger

log = get_logger(__name__)


class AgentWalletUnavailable(RuntimeError):
    """The agent wallet is switched off on this server or can't be reached."""


class AgentSendError(RuntimeError):
    """A payment from the agent wallet failed before anything was sent."""


@dataclass
class Prepared:
    amount_sats: int
    fee_sats: int
    raw: Any = field(default=None, repr=False)
    lnurl: bool = False


class UserWallet(Protocol):
    async def balance_sats(self) -> int: ...
    async def receive_invoice(self, amount_sats: int | None, description: str) -> str: ...
    async def prepare(self, destination: str, amount_sats: int | None) -> Prepared: ...
    async def send(self, prepared: Prepared, idempotency_key: str, comment: str | None) -> tuple[str, str]: ...
    async def history(self, limit: int) -> list[dict]: ...


class Backend(Protocol):
    async def open(self, user_id: str, mnemonic: str, network: str) -> UserWallet: ...


# ------------------------------------------------------------------ phrase encryption


def _fernet(settings: Settings):
    from cryptography.fernet import Fernet

    if not settings.agent_wallet_key:
        raise AgentWalletUnavailable("The agent wallet is off on this server (XP_AGENT_WALLET_KEY is not set).")
    return Fernet(settings.agent_wallet_key.encode())


def new_mnemonic() -> str:
    from embit import bip39

    return bip39.mnemonic_from_bytes(secrets.token_bytes(16))


def encrypt(settings: Settings, mnemonic: str) -> str:
    return _fernet(settings).encrypt(mnemonic.encode()).decode()


def decrypt(settings: Settings, token: str) -> str:
    return _fernet(settings).decrypt(token.encode()).decode()


def enabled(settings: Settings) -> bool:
    return bool(settings.agent_wallet_key) or _backend is not None


# ------------------------------------------------------------------ Breez


class BreezUserWallet:
    def __init__(self, sdk) -> None:
        self.sdk = sdk

    async def balance_sats(self) -> int:
        import breez_sdk_spark as b

        info = await self.sdk.get_info(b.GetInfoRequest(ensure_synced=True))
        return int(info.balance_sats)

    async def receive_invoice(self, amount_sats: int | None, description: str) -> str:
        import breez_sdk_spark as b

        resp = await self.sdk.receive_payment(
            b.ReceivePaymentRequest(
                payment_method=b.ReceivePaymentMethod.BOLT11_INVOICE(
                    description=description, amount_sats=amount_sats, expiry_secs=3600,
                    payment_hash=None, receiver_identity_public_key=None,
                )
            )
        )
        return resp.payment_request

    async def prepare(self, destination: str, amount_sats: int | None) -> Prepared:
        import breez_sdk_spark as b

        parsed = await self.sdk.parse(destination)
        if parsed.is_lightning_address() or parsed.is_lnurl_pay():
            details = parsed[0]
            pay_request = getattr(details, "pay_request", details)
            if not amount_sats:
                raise AgentSendError("Give an amount for a Lightning address.")
            prep = await self.sdk.prepare_lnurl_pay(b.PrepareLnurlPayRequest(amount=amount_sats, pay_request=pay_request))
            return Prepared(int(prep.amount_sats), int(prep.fee_sats), prep, lnurl=True)
        prep = await self.sdk.prepare_send_payment(
            b.PrepareSendPaymentRequest(payment_request=b.PaymentRequest.INPUT(input=destination), amount=amount_sats)
        )
        m = prep.payment_method
        fee = 0
        if m.is_bolt11_invoice():
            fee = int(m.lightning_fee_sats or 0)
        elif m.is_spark_address() or m.is_spark_invoice():
            fee = int(getattr(m, "fee", 0) or 0)
        elif m.is_bitcoin_address():
            raise AgentSendError("Bitcoin addresses are paid from the main wallet, with approval.")
        return Prepared(int(prep.amount), fee, prep)

    async def send(self, prepared: Prepared, idempotency_key: str, comment: str | None) -> tuple[str, str]:
        import breez_sdk_spark as b

        if prepared.lnurl:
            resp = await self.sdk.lnurl_pay(b.LnurlPayRequest(prepare_response=prepared.raw, idempotency_key=idempotency_key))
        else:
            resp = await self.sdk.send_payment(
                b.SendPaymentRequest(prepare_response=prepared.raw, idempotency_key=idempotency_key)
            )
        p = resp.payment
        status = "pending" if p.status == b.PaymentStatus.PENDING else "sent" if p.status == b.PaymentStatus.COMPLETED else "failed"
        return status, str(p.id)

    async def history(self, limit: int) -> list[dict]:
        import breez_sdk_spark as b

        resp = await self.sdk.list_payments(b.ListPaymentsRequest(limit=limit))
        out = []
        for p in resp.payments:
            out.append({
                "id": str(p.id),
                "direction": "in" if p.payment_type == b.PaymentType.RECEIVE else "out",
                "amount_sats": int(p.amount),
                "fee_sats": int(p.fees),
                "status": str(p.status).rsplit(".", 1)[-1].lower(),
                "at": int(p.timestamp),
            })
        return out


class BreezBackend:
    """One Breez SDK per user, opened on demand, the least recently used closed past 20."""

    MAX_OPEN = 20

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._open: OrderedDict[str, BreezUserWallet] = OrderedDict()
        self._lock = asyncio.Lock()

    async def open(self, user_id: str, mnemonic: str, network: str) -> UserWallet:
        async with self._lock:
            if user_id in self._open:
                self._open.move_to_end(user_id)
                return self._open[user_id]
            import breez_sdk_spark as b

            s = self.settings
            net = b.Network.MAINNET if network == "mainnet" else b.Network.REGTEST
            if net == b.Network.MAINNET and not s.breez_api_key:
                raise AgentWalletUnavailable("Mainnet Lightning needs XP_BREEZ_API_KEY.")
            config = b.default_config(network=net)
            if s.breez_api_key:
                config.api_key = s.breez_api_key
            storage = os.path.join(s.agent_wallet_storage_dir, network, user_id)
            os.makedirs(storage, exist_ok=True)
            sdk = await b.connect(
                b.ConnectRequest(config=config, seed=b.Seed.MNEMONIC(mnemonic=mnemonic, passphrase=None), storage_dir=storage)
            )
            w = BreezUserWallet(sdk)
            self._open[user_id] = w
            while len(self._open) > self.MAX_OPEN:
                _, old = self._open.popitem(last=False)
                with contextlib.suppress(Exception):  # closing is best effort
                    await old.sdk.disconnect()
            return w


_backend: Backend | None = None


def get_backend(settings: Settings) -> Backend:
    global _backend
    if _backend is None:
        if not settings.agent_wallet_key:
            raise AgentWalletUnavailable("The agent wallet is off on this server (XP_AGENT_WALLET_KEY is not set).")
        _backend = BreezBackend(settings)
    return _backend


def set_backend(backend: Backend | None) -> None:
    """Test seam."""
    global _backend
    _backend = backend
