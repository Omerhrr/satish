"""arq WorkerSettings - run with: arq worker.settings.WorkerSettings"""

from __future__ import annotations

from typing import Any

from xp_core.config import get_settings
from xp_core.logging import setup_logging

from worker.jobs.relay import relay_notifications_job
from worker.jobs.retention import run_retention_sweep_job


async def startup(ctx: dict[str, Any]) -> None:
    settings = get_settings()
    setup_logging(settings.log_level)
    ctx["settings"] = settings


async def shutdown(ctx: dict[str, Any]) -> None:
    pass


async def payment_request_sweep(ctx: dict[str, Any]) -> dict[str, Any]:
    """Mark shareable payment requests paid and notify their owners."""
    from xp_core.db import get_session_factory
    from xp_core.services.handles import sweep_requests

    async with get_session_factory()() as session:
        return await sweep_requests(session, get_settings())


async def webhook_sweep(ctx: dict[str, Any]) -> dict[str, Any]:
    """Deliver developer webhooks (request.paid) and retry failed ones."""
    from xp_core.db import get_session_factory
    from xp_core.services.webhooks import deliver_pending

    async with get_session_factory()() as session:
        return await deliver_pending(session)


async def price_alert_sweep(ctx: dict[str, Any]) -> dict[str, Any]:
    """Fire bitcoin price alerts (sent to Telegram by the relay sweep)."""
    from app.api.v1.money import sweep_price_alerts
    from app.api.v1.price import current_rates
    from xp_core.db import get_session_factory

    rates = await current_rates()
    async with get_session_factory()() as session:
        return {"fired": await sweep_price_alerts(session, dict(rates.get("btc") or {}))}


async def wallet_alert_sweep(ctx: dict[str, Any]) -> dict[str, Any]:
    """Queue Telegram messages for bitcoin arriving at watched wallet addresses."""
    from xp_core.db import get_session_factory
    from xp_core.services.wallet_alerts import sweep

    async with get_session_factory()() as session:
        return await sweep(session, get_settings())


def _build_cron_jobs() -> tuple:
    """Cron built lazily so import never requires settings resolution."""
    from arq.cron import cron

    relay_minutes = max(1, get_settings().relay_sweep_interval_seconds // 60)
    every_minute = set(range(60))
    return (
        # Telegram messages: one send decision per notification.
        cron(
            relay_notifications_job,
            timeout=55,
            minute=set(range(0, 60, relay_minutes)) if relay_minutes < 60 else None,
            run_at_startup=True,
        ),
        cron(payment_request_sweep, minute=every_minute, run_at_startup=True, timeout=55),
        cron(wallet_alert_sweep, minute=every_minute, run_at_startup=True, timeout=55),
        cron(price_alert_sweep, minute=every_minute, run_at_startup=True, timeout=55),
        cron(webhook_sweep, minute=every_minute, second={0, 30}, run_at_startup=True, timeout=25),
        # Privacy windows, daily at 03:17 UTC.
        cron(run_retention_sweep_job, minute=17, hour=3, run_at_startup=False),
    )


def _redis_settings():
    """Point arq at XP_REDIS_URL (arq otherwise assumes localhost:6379)."""
    from arq.connections import RedisSettings

    url = get_settings().redis_url
    return RedisSettings.from_dsn(url) if url else RedisSettings()


class WorkerSettings:
    """arq configuration; functions are the allowlisted job surface."""

    functions = (relay_notifications_job, run_retention_sweep_job)
    redis_settings = _redis_settings()
    cron_jobs = _build_cron_jobs()
    on_startup = startup
    on_shutdown = shutdown
    max_jobs = 4
    job_timeout = 120
    keep_result = 3600
    health_check_interval = 30
