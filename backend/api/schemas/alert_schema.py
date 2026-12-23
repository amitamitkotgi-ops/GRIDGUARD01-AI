"""
backend/api/schemas/alert_schema.py
=====================================
WHAT:  Pydantic models for alert API responses.
WHY:   Defines the JSON shape returned by GET /api/alerts.
HOW:   Used by the alerts route and analytics service.
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class AlertResponse(BaseModel):
    """Shape of one alert record returned by the API."""

    id: int
    alert_id: str
    equipment_id: str
    timestamp: datetime
    alert_type: str
    severity: str
    message: str
    status: str
    is_active: bool
    telemetry_id: Optional[int] = None
    acknowledged_at: Optional[datetime] = None
    resolved_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class AlertActionResponse(BaseModel):
    """Response returned after acknowledging or resolving an alert."""

    message: str
    alert: AlertResponse


class AlertListResponse(BaseModel):
    """Wrapper for a list of alerts with metadata."""

    total: int = Field(description="Total number of alerts returned.")
    active_count: int = Field(description="Number of currently OPEN/active alerts.")
    alerts: list[AlertResponse]
