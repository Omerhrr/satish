"""Health and capabilities endpoints."""

from __future__ import annotations

from fastapi import APIRouter
from sqlalchemy import text
from xp_core.config import get_settings
from xp_core.schemas.api import CapabilitiesOut, ComponentStatus, HealthOut

from app.deps import DbSession

router = APIRouter(tags=["health"])

VERSION = "0.1.0"


async def _db_status(session: DbSession) -> ComponentStatus:
    try:
        await session.execute(text("SELECT 1"))
        return ComponentStatus(name="database", status="ok")
    except Exception as exc:
        return ComponentStatus(name="database", status="error", detail=str(exc)[:200])


@router.get("/health", response_model=HealthOut)
async def health(session: DbSession) -> HealthOut:
    settings = get_settings()
    db = await _db_status(session)
    queue = (
        ComponentStatus(name="queue", status="ok", detail=settings.redis_url)
        if settings.redis_url
        else ComponentStatus(
            name="queue", status="not_configured", detail="inline dev execution (no redis)"
        )
    )
    lightning = (
        ComponentStatus(name="lightning", status="ok", detail=settings.tk_lightning_network)
        if settings.tk_ln_mnemonic
        else ComponentStatus(
            name="lightning",
            status="not_configured",
            detail="no operator wallet: developer payment requests are Bitcoin only",
        )
    )
    overall = "ok" if db.status == "ok" else "degraded"
    return HealthOut(
        status=overall,  # type: ignore[arg-type]
        env=settings.env,
        version=VERSION,
        database=db,
        queue=queue,
        lightning=lightning,
    )


@router.get("/capabilities", response_model=CapabilitiesOut)
async def capabilities() -> CapabilitiesOut:
    """What the server does, stated plainly."""
    return CapabilitiesOut(
        wallets="self-custodial, on the user's device (BIP84); the server holds no wallet keys",
        lightning="on the user's device (Breez SDK, Spark); the server only runs the operator wallet for developer payments",
        notes=["No private key or seed material ever passes through this API."],
    )
