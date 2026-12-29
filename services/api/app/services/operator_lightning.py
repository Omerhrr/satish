"""The operator's Lightning wallet.

Breez SDK Spark (the same kind of wallet as the in-app one) running inside
the API, opened from XP_TK_WALLET_MNEMONIC. It issues the Lightning invoices
for developer payment requests, sees them paid, and forwards the sats to
each developer's own Lightning wallet (see dev_lightning).

The phrase can spend this wallet, so the operator should keep only a small
float here and move anything else out (documented in deploy/README).
"""

from __future__ import annotations

import asyncio
import os
from typing import Protocol

from xp_core.config import Settings
from xp_core.logging import get_logger

log = get_logger(__name__)

class OperatorLightningUnavailable(RuntimeError):
    pass


class PayeeWallet(Protocol):
    async def create_invoice(self, amount_sats: int, description: str, expiry_secs: int) -> str: ...
    async def paid_invoices(self, since_unix: int) -> set[str]: ...
    async def forward(self, destination: str, amount_sats: int, idempotency_key: str) -> str: ...


class BreezPayeeWallet:
    """The operator's wallet via the Breez SDK (lazy, one per process)."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._sdk = None
        self._lock = asyncio.Lock()

    async def _get(self):
        async with self._lock:
            if self._sdk is not None:
                return self._sdk
            import breez_sdk_spark as b  # heavy native module, import lazily

            s = self.settings
            network = b.Network.MAINNET if s.tk_lightning_network == "mainnet" else b.Network.REGTEST
            if network == b.Network.MAINNET and not s.breez_api_key:
                raise OperatorLightningUnavailable("mainnet Lightning needs XP_BREEZ_API_KEY")
            config = b.default_config(network=network)
            if s.breez_api_key:
                config.api_key = s.breez_api_key
            storage = os.path.join(s.tk_lightning_storage_dir, f"{s.tk_lightning_network}-{os.getpid()}")
            os.makedirs(storage, exist_ok=True)
            self._sdk = await b.connect(
                b.ConnectRequest(
                    config=config,
                    seed=b.Seed.MNEMONIC(mnemonic=" ".join((s.tk_ln_mnemonic or "").lower().split()), passphrase=None),
                    storage_dir=storage,
                )
            )
            log.info("operator_lightning_connected", network=s.tk_lightning_network)
            return self._sdk

    async def create_invoice(self, amount_sats: int, description: str, expiry_secs: int) -> str:
        import breez_sdk_spark as b

        sdk = await self._get()
        resp = await sdk.receive_payment(
            b.ReceivePaymentRequest(
                payment_method=b.ReceivePaymentMethod.BOLT11_INVOICE(
                    description=description,
                    amount_sats=amount_sats,
                    expiry_secs=expiry_secs,
                    payment_hash=None,
                    receiver_identity_public_key=None,
                )
            )
        )
        return resp.payment_request

    async def paid_invoices(self, since_unix: int) -> set[str]:
        import breez_sdk_spark as b

        sdk = await self._get()
        resp = await sdk.list_payments(
            b.ListPaymentsRequest(
                type_filter=[b.PaymentType.RECEIVE],
                status_filter=[b.PaymentStatus.COMPLETED],
                from_timestamp=since_unix,
                limit=500,
            )
        )
        out: set[str] = set()
        for p in resp.payments:
            inv = getattr(p.details, "invoice", None) if p.details is not None else None
            if inv:
                out.add(inv.lower())
        return out


_wallet: PayeeWallet | None = None


async def _breez_forward(self, destination: str, amount_sats: int, idempotency_key: str) -> str:
    """Send sats on to a developer's Lightning (Spark) address. Returns the payment id."""
    import breez_sdk_spark as b

    sdk = await self._get()
    prep = await sdk.prepare_send_payment(
        b.PrepareSendPaymentRequest(payment_request=b.PaymentRequest.INPUT(input=destination), amount=amount_sats)
    )
    resp = await sdk.send_payment(b.SendPaymentRequest(prepare_response=prep, idempotency_key=idempotency_key))
    return str(resp.payment.id)


BreezPayeeWallet.forward = _breez_forward  # type: ignore[attr-defined]


def get_wallet(settings: Settings) -> PayeeWallet:
    global _wallet
    if _wallet is None:
        if not settings.tk_ln_mnemonic:
            raise OperatorLightningUnavailable("Lightning needs XP_TK_WALLET_MNEMONIC (the operator wallet)")
        _wallet = BreezPayeeWallet(settings)
    return _wallet


def set_wallet(wallet: PayeeWallet | None) -> None:
    """Test seam."""
    global _wallet
    _wallet = wallet


def available(settings: Settings) -> bool:
    return bool(settings.tk_ln_mnemonic) or _wallet is not None
