"""Ops router: a health summary for the operator.

Needs the operator credential (XP_OPS_OPERATOR_TOKEN) on every request,
constant-time compared; grants and denials are audited. Without a configured
credential the surface runs only in dev mode and refuses (503) anywhere
else, so a missing setup never becomes public access. Counts only, never
content.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, select
from xp_core.config import get_settings
from xp_core.models.entities import PaymentRequest, WebhookDelivery

from app.deps import DbSession, require_operator

router = APIRouter(prefix="/ops", tags=["ops"], dependencies=[Depends(require_operator)])


@router.get("/observability")
async def observability(session: DbSession, request: Request) -> dict[str, Any]:
    """What an operator should watch: stuck Lightning forwards, failing webhooks, rate limiting."""
    settings = get_settings()
    forwards = dict(
        (
            await session.execute(
                select(PaymentRequest.forward_status, func.count())
                .where(PaymentRequest.forward_status.is_not(None))
                .group_by(PaymentRequest.forward_status)
            )
        ).all()
    )
    webhooks = dict(
        (
            await session.execute(
                select(WebhookDelivery.status, func.count()).group_by(WebhookDelivery.status)
            )
        ).all()
    )
    limiter = getattr(request.app.state, "rate_limiter", None)
    return {
        "env": settings.env,
        "lightning_forwards": {k: forwards.get(k, 0) for k in ("pending", "sent", "failed")},
        "webhook_deliveries": {k: webhooks.get(k, 0) for k in ("pending", "delivered", "failed")},
        "rate_limit_enabled": settings.rate_limit_enabled,
        "rate_limit_backend": settings.rate_limit_backend,
        "rate_limit_degraded_checks": getattr(limiter, "degraded_checks", 0),
        "retention_policy": {
            "sessions_days": settings.retention_sessions_days,
            "notifications_read_days": settings.retention_notifications_read_days,
            "notifications_unread_days": settings.retention_notifications_unread_days,
        },
    }
