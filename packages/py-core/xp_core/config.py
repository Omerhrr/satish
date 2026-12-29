"""Central application settings.

All services read the same settings object so configuration stays consistent.
Every value is environment-overridable with the ``XP_`` prefix (12-factor style).
Local development never requires production secrets.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="XP_",
        env_file=(".env", "../.env", "../../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # environment
    env: Literal["dev", "regtest", "testnet", "staging", "prod"] = "dev"
    log_level: str = "INFO"
    # Relaxes auth for local/sandbox development only. Defaults OFF so a
    # deployment that forgets to configure it fails closed, not open.
    dev_mode: bool = False

    # Operator credential for /ops/*. Constant-time compared, never
    # logged, never echoed back. When set it is REQUIRED for every ops
    # request in every environment; when unset, ops surfaces run only in
    # DEV_MODE and refuse (503) anywhere else instead of opening unauthenticated.
    ops_operator_token: str | None = None

    # HTTP
    api_host: str = "0.0.0.0"
    api_port: int = 8001
    cors_origins: list[str] = ["*"]  # tighten per-environment before testnet+
    request_id_header: str = "X-Request-ID"

    # persistence
    # Postgres in shared environments; SQLite keeps local dev zero-dependency.
    database_url: str = "sqlite+aiosqlite:///./data/xp-dev.db"
    db_echo: bool = False

    # queue
    # Redis-backed; a PostgreSQL-backed queue is the documented alternative
    # pending the operational prototype.
    redis_url: str | None = None  # None => inline dev execution of worker jobs

    # local data folder (the demo shop keeps a signing secret here when no
    # other secret is configured)
    artifact_dir: str = "./data/artifacts"

    # Telegram
    telegram_bot_token: str | None = None
    telegram_init_data_max_age_seconds: int = 86400
    mini_app_url: str = "https://t.me/SatishBot/app"
    telegram_bot_username: str | None = None  # without @, shown on the extension sign-in screen
    # Short name of the Mini App in BotFather (t.me/<bot>/<short>). Empty: links use the bot's
    # Main Mini App (t.me/<bot>?startapp=...), set in BotFather > Bot Settings > Configure Mini App.
    telegram_miniapp_short_name: str = ""
    # Notification relay: "canned" records a deterministic
    # local receipt and states that nothing was transmitted; "bot_api" sends
    # for real and refuses to construct without a bot token.
    telegram_relay_mode: str = "canned"
    # Unread notifications older than this are skipped as stale, never pushed.
    telegram_relay_lookback_hours: int = 24

    # sessions
    # Short-lived bearer sessions (trust boundary control: "Short-lived
    # sessions and authorization checks"). The Mini App re-exchanges fresh
    # initData on every launch, so a short TTL costs nothing in UX.
    session_ttl_hours: int = 24
    extension_session_ttl_hours: int = 24 * 30  # browser extension stays signed in
    cors_allow_extensions: bool = True  # chrome-extension:// / moz-extension:// origins

    # Operator Lightning wallet: receives developer Lightning payments and
    # forwards them to each developer's own wallet (see docs/developers.md).
    # The setting names keep their original "tk_" spelling so existing
    # servers keep working. The phrase can spend: keep only a small float.
    tk_wallet_mnemonic: str | None = None  # 12 words of a Satish wallet used only for this; never logged
    tk_lightning_mnemonic: str | None = None  # older name for the same thing
    tk_lightning_network: str = "regtest"  # regtest | mainnet (mainnet needs breez_api_key)
    breez_api_key: str | None = None
    tk_lightning_storage_dir: str = "/data/tk-lightning"

    # --- Agent access (Claude and other assistants over MCP) ---
    # Fernet key that encrypts agent wallet phrases at rest. Without it the
    # agent wallet is off; keys, reads and phone approvals still work.
    # Make one: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
    agent_wallet_key: str | None = None
    agent_wallet_storage_dir: str = "/data/agent-wallets"
    # Server-wide ceilings; each key's own limits must be at or below these.
    agent_max_per_payment_sats: int = 50_000
    agent_max_per_day_sats: int = 200_000
    agent_max_wallet_sats: int = 500_000  # top-ups refused above this balance
    agent_approval_ttl_minutes: int = 60
    # Where the OAuth sign-in may send people back to (Claude's own callbacks),
    # so a look-alike app can't use the Satish page to collect keys.
    agent_oauth_redirect_hosts: str = "claude.ai,claude.com,localhost,127.0.0.1"

    @property
    def tk_ln_mnemonic(self) -> str | None:
        return self.tk_wallet_mnemonic or self.tk_lightning_mnemonic

    # Buy bitcoin (Onramper). The API key is public; the signing key is an
    # Ed25519 private key (PEM) used to sign widget links server-side so the
    # user's own wallet address can be pre-filled safely. Never logged.
    onramper_api_key: str | None = None
    onramper_signing_key: str | None = None
    onramper_default_fiat: str = "NGN"
    onramper_widget_url: str = "https://buy.onramper.com"
    coingecko_api_key: str | None = None  # optional free "demo" key, raises rate limits

    onchain_network: Literal["mainnet", "testnet"] = "testnet"  # testnet = testnet4
    onchain_esplora_url: str | None = None  # default: mempool.space for the network
    onchain_min_conf: int = 1  # 0 accepts unconfirmed payments (demo only)

    # Notification relay sweep cadence (worker cron).
    relay_sweep_interval_seconds: int = 60

    # abuse controls
    # Token buckets per (route class, subject); limits are code-pinned
    # in xp_core.services.ratelimit.RULES (auth tightest, money tight, reads
    # loose). Kill switch for operators. backend=memory is per-process;
    # backend=redis shares buckets across workers through an atomic Lua
    # token bucket and requires redis_url (refuses to construct without it),
    # failing OPEN with a disclosed degraded state when Redis is unreachable.
    rate_limit_enabled: bool = True
    rate_limit_backend: Literal["memory", "redis"] = "memory"
    rate_limit_bucket_ttl_seconds: int = 3600  # idle bucket eviction
    rate_limit_max_buckets: int = 10_000

    # privacy / retention
    # Days after which the retention sweep deletes expired data classes.
    # Money-trail and audit surfaces are never swept (see
    # xp_core/jobs/retention.py PRESERVED_SURFACES and docs/privacy.md).
    retention_sessions_days: int = 7
    retention_notifications_read_days: int = 30
    retention_notifications_unread_days: int = 90

    @model_validator(mode="after")
    def _refuse_dev_mode_in_shared_envs(self) -> Settings:
        if self.dev_mode and self.env in ("staging", "prod"):
            raise ValueError(
                f"XP_DEV_MODE=true is refused when XP_ENV={self.env}: dev mode "
                "disables authentication"
            )
        return self

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")


@lru_cache
def get_settings() -> Settings:
    return Settings()
