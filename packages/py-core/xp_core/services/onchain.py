"""Bitcoin address helpers shared by the server.

Derives watch-only BIP84 addresses and checks, through an Esplora API
(mempool.space by default), how much an address has received. The server
never holds a key that can spend.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import httpx
from embit import bip32, script
from embit.networks import NETWORKS

from xp_core.config import Settings

DEFAULT_ESPLORA = {
    "mainnet": "https://mempool.space/api",
    "testnet": "https://mempool.space/testnet4/api",
}


class OnchainConfigError(RuntimeError):
    pass


def _net(name: str) -> dict[str, Any]:
    if name == "mainnet":
        return NETWORKS["main"]
    if name == "testnet":
        return NETWORKS["test"]
    raise OnchainConfigError(f"unknown network {name!r}")


def esplora_url(settings: Settings) -> str:
    return (settings.onchain_esplora_url or DEFAULT_ESPLORA[settings.onchain_network]).rstrip("/")


def xpub_from_mnemonic(mnemonic: str, network: str) -> str:
    """BIP84 account xpub m/84'/coin'/0' - the same keys the Satish app uses."""
    from embit import bip39

    seed = bip39.mnemonic_to_seed(" ".join(mnemonic.lower().split()))
    net = _net(network)
    root = bip32.HDKey.from_seed(seed, version=net["xprv"])
    coin = 0 if network == "mainnet" else 1
    return root.derive(f"m/84h/{coin}h/0h").to_public().to_base58(version=net["xpub"])


def derive_address(xpub: str, network: str, index: int) -> str:
    """Receive address m/.../0/index for a BIP84 account xpub (any version bytes)."""
    try:
        account = bip32.HDKey.from_base58(xpub.strip())
    except Exception as exc:
        raise OnchainConfigError("not a valid extended public key") from exc
    if account.is_private:
        raise OnchainConfigError("expected a PUBLIC extended key, never a private one")
    return script.p2wpkh(account.derive([0, index])).address(_net(network))


@dataclass
class PaymentCheck:
    address: str
    counted_sats: int = 0  # meets the confirmation policy
    seen_sats: int = 0  # anything seen, including unconfirmed
    txids: list[str] = field(default_factory=list)


async def check_address(
    client: httpx.AsyncClient, base: str, address: str, min_conf: int
) -> PaymentCheck:
    tip_resp = await client.get(f"{base}/blocks/tip/height")
    tip_resp.raise_for_status()
    tip = int(tip_resp.text)
    resp = await client.get(f"{base}/address/{address}/txs")
    resp.raise_for_status()
    out = PaymentCheck(address=address)
    for tx in resp.json():
        value = sum(o.get("value", 0) for o in tx.get("vout", []) if o.get("scriptpubkey_address") == address)
        if not value:
            continue
        st = tx.get("status", {})
        confs = (tip - st["block_height"] + 1) if st.get("confirmed") and st.get("block_height") else 0
        out.seen_sats += value
        out.txids.append(tx["txid"])
        if confs >= min_conf:
            out.counted_sats += value
    return out
