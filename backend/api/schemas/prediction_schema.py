"""
backend/api/schemas/prediction_schema.py
==========================================
WHAT:  Pydantic models for AI prediction API responses.

WHY:   Defines the JSON shapes for health/risk, anomaly, and forecast
       results returned by the analytics and GET /api/anomalies endpoints.

HOW:   Used by analytics routes (Phase 10) and inline in POST /api/telemetry
       responses when AI results are included.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field


class HealthPredictionResponse(BaseModel):
    """Equipment health assessment result."""

    health_score: Optional[float] = Field(
        default=None,
        description="Health score 0-100. 100 = perfect. None if insufficient data.",
    )
    risk_level: str = Field(
        description="LOW, MEDIUM, HIGH, CRITICAL, or UNKNOWN.",
    )
    risk_factors: list[str] = Field(
        default_factory=list,
        description="List of human-readable conditions that reduced the score.",
    )
    recommendation: str = Field(
        description="Action advice based on risk level.",
    )
    readings_used: int = Field(
        description="Number of recent telemetry readings used to compute the score.",
    )
    prototype_note: str = Field(
        description="Disclaimer about prototype limitations.",
    )


class AnomalyPredictionResponse(BaseModel):
    """Anomaly detection result for one telemetry reading."""

    id: int
    equipment_id: str
    timestamp: datetime
    prediction_type: str
    anomaly_score: Optional[float]
    anomaly_classification: Optional[str]
    severity: Optional[str]
    telemetry_id: Optional[int]

    model_config = {"from_attributes": True}


class PredictionListResponse(BaseModel):
    """Wrapper for a list of predictions."""

    total: int
    predictions: list[AnomalyPredictionResponse]
