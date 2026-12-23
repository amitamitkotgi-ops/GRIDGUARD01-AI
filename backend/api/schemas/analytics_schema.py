"""
backend/api/schemas/analytics_schema.py
=========================================
WHAT:  Pydantic models for analytics API responses.
WHY:   Defines the JSON shapes for summary, energy, and health analytics.
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class SummaryResponse(BaseModel):
    """Overall system summary — GET /api/analytics/summary."""
    equipment_id: str
    total_telemetry_readings: int
    latest_voltage_v: Optional[float] = None
    latest_current_a: Optional[float] = None
    latest_power_w: Optional[float] = None
    latest_temperature_c: Optional[float] = None
    avg_power_w: Optional[float] = None
    max_temperature_c: Optional[float] = None
    total_energy_wh: Optional[float] = None
    open_alert_count: int = 0
    anomaly_count: int = 0
    health_score: Optional[float] = None
    risk_level: str = "UNKNOWN"
    last_updated: Optional[datetime] = None


class EnergyAnalyticsResponse(BaseModel):
    """Energy analytics — GET /api/analytics/energy."""
    equipment_id: str
    period_readings: int
    total_energy_wh: Optional[float] = None
    avg_power_w: Optional[float] = None
    max_power_w: Optional[float] = None
    min_power_w: Optional[float] = None
    forecast_next_hour_wh: Optional[float] = None
    forecast_confidence: Optional[str] = None
    prototype_note: str = "PROTOTYPE: EWMA forecast. Not validated."


class HealthAnalyticsResponse(BaseModel):
    """Health analytics — GET /api/analytics/health."""
    equipment_id: str
    health_score: Optional[float] = None
    risk_level: str = "UNKNOWN"
    risk_factors: list[str] = Field(default_factory=list)
    recommendation: str = ""
    readings_used: int = 0
    prototype_note: str = "PROTOTYPE: Rule-based heuristics. Not validated."
