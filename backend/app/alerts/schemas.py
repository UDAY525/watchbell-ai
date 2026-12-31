"""Alerts schemas."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class AlertResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    watch_id: uuid.UUID
    headline: str
    summary: str
    evidence_quote: str
    source_url: str
    confidence: float
    watch_closed: bool
    user_action: str | None
    acknowledged_at: datetime | None
    triggered_at: datetime


class AlertListResponse(BaseModel):
    server_now: datetime
    items: list[AlertResponse]
