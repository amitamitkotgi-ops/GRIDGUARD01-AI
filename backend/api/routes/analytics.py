"""
backend/api/routes/analytics.py
=================================
WHAT:  Analytics, forecast, and anomaly list endpoints.

       GET /api/analytics/summary   — overall system summary
       GET /api/analytics/energy    — energy usage + forecast
       GET /api/analytics/health    — equipment health score
       GET /api/forecast            — next-hour energy forecast
       GET /api/anomalies           — list anomaly predictions
"""

from __future__ import annotations

from typing import Literal, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from backend.database.database import get_db
from backend.database.models import Prediction, Telemetry
from backend.api.schemas.analytics_schema import (
    EnergyAnalyticsResponse,
    HealthAnalyticsResponse,
    SummaryResponse,
)
from backend.api.schemas.prediction_schema import (
    AnomalyPredictionResponse,
    PredictionListResponse,
)
from backend.services.analytics_service import get_energy_analytics, get_summary
from backend.services.prediction_service import get_latest_health, run_health_assessment
from backend.services.forecasting_service import run_forecast
from backend.utils.logger import get_logger

logger = get_logger(__name__)
router = APIRouter(tags=["Analytics"])


# ---------------------------------------------------------------------------
# GET /api/analytics/summary
# ---------------------------------------------------------------------------
@router.get("/analytics/summary", response_model=SummaryResponse,
            summary="Overall system summary")
def analytics_summary(
    equipment_id: str = Query(default="MOTOR_001"),
    source: Optional[Literal["hardware", "simulator"]] = Query(default=None),
    db: Session = Depends(get_db),
) -> SummaryResponse:
    data = get_summary(db, equipment_id, source=source)
    return SummaryResponse(**data)


# ---------------------------------------------------------------------------
# GET /api/analytics/energy
# ---------------------------------------------------------------------------
@router.get("/analytics/energy", response_model=EnergyAnalyticsResponse,
            summary="Energy analytics")
def analytics_energy(
    equipment_id: str = Query(default="MOTOR_001"),
    source: Optional[Literal["hardware", "simulator"]] = Query(default=None),
    db: Session = Depends(get_db),
) -> EnergyAnalyticsResponse:
    data = get_energy_analytics(db, equipment_id, source=source)
    return EnergyAnalyticsResponse(**data)


# ---------------------------------------------------------------------------
# GET /api/analytics/health
# ---------------------------------------------------------------------------
@router.get("/analytics/health", response_model=HealthAnalyticsResponse,
            summary="Equipment health analytics")
def analytics_health(
    equipment_id: str = Query(default="MOTOR_001"),
    source: Optional[Literal["hardware", "simulator"]] = Query(default=None),
    db: Session = Depends(get_db),
) -> HealthAnalyticsResponse:
    # Try stored prediction first; if none, compute fresh
    stored = get_latest_health(db, equipment_id, source=source)
    if stored:
        return HealthAnalyticsResponse(equipment_id=equipment_id, **stored)
    # Compute on demand
    result = run_health_assessment(db, equipment_id, source=source)
    return HealthAnalyticsResponse(
        equipment_id=equipment_id,
        health_score=result.get("health_score"),
        risk_level=result.get("risk_level", "UNKNOWN"),
        risk_factors=result.get("risk_factors", []),
        recommendation=result.get("recommendation", ""),
        readings_used=result.get("readings_used", 0),
        prototype_note=result.get("prototype_note", ""),
    )


# ---------------------------------------------------------------------------
# GET /api/forecast
# ---------------------------------------------------------------------------
@router.get("/forecast", summary="Next-hour energy forecast")
def get_forecast(
    equipment_id: str = Query(default="MOTOR_001"),
    source: Optional[Literal["hardware", "simulator"]] = Query(default=None),
    db: Session = Depends(get_db),
) -> dict:
    """Return EWMA-based next-hour energy forecast."""
    return run_forecast(db, equipment_id, source=source)


# ---------------------------------------------------------------------------
# GET /api/anomalies
# ---------------------------------------------------------------------------
@router.get("/anomalies", response_model=PredictionListResponse,
            summary="List anomaly detection results")
def get_anomalies(
    equipment_id: Optional[str] = Query(default=None),
    source: Optional[Literal["hardware", "simulator"]] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=1000),
    db: Session = Depends(get_db),
) -> PredictionListResponse:
    """Return stored anomaly prediction records, newest first."""
    query = db.query(Prediction).filter_by(prediction_type="ANOMALY")
    if source:
        query = query.join(Telemetry, Prediction.telemetry_id == Telemetry.id).filter(
            Telemetry.source == source
        )
    if equipment_id:
        query = query.filter(Prediction.equipment_id == equipment_id)
    rows = query.order_by(Prediction.timestamp.desc()).limit(limit).all()
    return PredictionListResponse(total=len(rows), predictions=rows)
