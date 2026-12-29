"""Aggregated /api/v1 router."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1 import (
    account,
    agent,
    auth,
    developers,
    device_link,
    group_pay,
    handles,
    health,
    money,
    notifications,
    onramp,
    ops,
    price,
    wallet_alerts,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(handles.router)
api_router.include_router(auth.router)
api_router.include_router(device_link.router)
api_router.include_router(money.router)
api_router.include_router(group_pay.router)
api_router.include_router(developers.router)
api_router.include_router(account.router)
api_router.include_router(agent.router)
api_router.include_router(notifications.router)
api_router.include_router(onramp.router)
api_router.include_router(ops.router)
api_router.include_router(price.router)
api_router.include_router(wallet_alerts.router)
