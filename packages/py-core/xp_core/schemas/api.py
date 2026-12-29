"""Pydantic wire schemas shared by API responses and the generated TS client."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel

# health


class ComponentStatus(BaseModel):
    name: str
    status: Literal["ok", "error", "not_configured"]
    detail: str | None = None


class HealthOut(BaseModel):
    status: Literal["ok", "degraded"]
    env: str
    version: str
    database: ComponentStatus
    queue: ComponentStatus
    lightning: ComponentStatus


# auth / users


class UserOut(BaseModel):
    id: str
    display_name: str | None
    status: str
    created_at: datetime


class SessionOut(BaseModel):
    session_token: str
    user: UserOut
    mode: Literal["telegram", "dev"]


class SessionInfoOut(BaseModel):
    """Session metadata for the lifecycle UI - never the token or its hash."""

    id: str
    created_via: str
    created_at: datetime
    last_used_at: datetime | None
    expires_at: datetime


# wallets


class CapabilitiesOut(BaseModel):
    wallets: str
    lightning: str
    notes: list[str]


# notifications


class NotificationsPageOut(BaseModel):
    notifications: list[NotificationOut]
    unread: int


class NotificationOut(BaseModel):
    id: str
    kind: str
    payload: dict[str, Any] | None
    job_id: str | None
    run_id: str | None
    read_at: datetime | None
    relay_status: str | None = None
    created_at: datetime


# account export + closure


class AccountClosureIn(BaseModel):
    confirm: Literal["CLOSE"]


class AccountClosureOut(BaseModel):
    status: str
    closed_at: str
    erased: dict[str, int]
    anonymized: dict[str, int]
    retained: list[str]
    disclosures: list[str]
