"""Privacy and retention sweep.

The policy lives in docs/privacy.md; this job enforces it. Windows are
settings (XP_RETENTION_*), and each sweep deletes only inside its window:

- sessions        -> expired or revoked rows older than
                     retention_sessions_days (default 7).
- notifications   -> read rows older than retention_notifications_read_days
                     (default 30); unread rows older than
                     retention_notifications_unread_days (default 90), so an
                     unsent notification cannot silently vanish.
- audit_events    -> never (security trail).

The worker runs it daily; tests run it directly. Every run returns a
per-table report and logs one structured event (counts only, never content).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from xp_core.config import get_settings
from xp_core.logging import get_logger
from xp_core.models.entities import AuditEvent, Notification, Session

log = get_logger(__name__)

# Surfaces this sweep never touches, reported so the report proves the boundary.
PRESERVED_SURFACES = ["audit_events"]


def _naive(dt: datetime) -> datetime:
    if dt.tzinfo is not None:
        return dt.astimezone(UTC).replace(tzinfo=None)
    return dt


async def retention_sweep(session: AsyncSession, now: datetime | None = None) -> dict[str, Any]:
    """Delete expired rows within configured windows; return a report."""
    settings = get_settings()
    now = _naive(now or datetime.now(UTC))
    report: dict[str, Any] = {"ran_at": now.isoformat(), "deleted": {}, "preserved": PRESERVED_SURFACES}

    session_cutoff = now - timedelta(days=settings.retention_sessions_days)
    res = await session.execute(
        delete(Session).where(
            (Session.expires_at < session_cutoff)
            | (Session.revoked_at.is_not(None) & (Session.revoked_at < session_cutoff))
        )
    )
    report["deleted"]["sessions"] = res.rowcount

    read_cutoff = now - timedelta(days=settings.retention_notifications_read_days)
    unread_cutoff = now - timedelta(days=settings.retention_notifications_unread_days)
    res = await session.execute(
        delete(Notification).where(
            (Notification.read_at.is_not(None) & (Notification.read_at < read_cutoff))
            | (Notification.read_at.is_(None) & (Notification.created_at < unread_cutoff))
        )
    )
    report["deleted"]["notifications"] = res.rowcount

    await session.commit()
    log.info("retention_sweep_complete", deleted=report["deleted"])
    return report


async def retention_proof(session: AsyncSession) -> dict[str, int]:
    """Read-only counter proving the preserved surface still exists (drill aid)."""
    n = (await session.execute(select(func.count()).select_from(AuditEvent))).scalar_one()
    return {"audit_events": int(n)}


__all__ = ["PRESERVED_SURFACES", "retention_proof", "retention_sweep"]
