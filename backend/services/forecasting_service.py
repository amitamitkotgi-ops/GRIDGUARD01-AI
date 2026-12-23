"""
backend/services/forecasting_service.py
=========================================
WHAT:  Backend service for energy forecasting.

       Queries recent telemetry, runs the EWMA forecast, and saves
       the result as a Prediction row (type=FORECAST).

HOW:   Called from GET /api/forecast and GET /api/analytics/energy.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from backend.database.models import Prediction, Telemetry
from backend.utils.logger import get_logger

logger = get_logger(__name__)

N_RECENT_READINGS = 24   # ~2 minutes of 5-second readings


def _get_recent_readings(
    db: Session,
    equipment_id: str,
    source: str | None = None,
) -> list[dict[str, Any]]:
    query = db.query(Telemetry).filter(Telemetry.equipment_id == equipment_id)
    query = query.filter(Telemetry.source == (source or "simulator"))
    rows = query.order_by(Telemetry.timestamp.desc()).limit(N_RECENT_READINGS).all()
    rows = list(reversed(rows))
    return [{"power_w": r.power_w, "energy_wh": r.energy_wh} for r in rows]


def run_forecast(
    db: Session,
    equipment_id: str,
    telemetry_id: int | None = None,
    source: str | None = None,
) -> dict[str, Any]:
    """Run energy forecast for an equipment and persist the result."""
    from ai_models.energy_forecasting.predict import forecast_energy

    readings = _get_recent_readings(db, equipment_id, source=source)
    result   = forecast_energy(readings)

    if telemetry_id is None:
        return result
    # Persist Prediction row
    try:
        forecast_ts_str = result.get("forecast_timestamp")
        forecast_ts = None
        if forecast_ts_str:
            try:
                forecast_ts = datetime.fromisoformat(forecast_ts_str)
            except Exception:
                forecast_ts = None

        prediction = Prediction(
            equipment_id=equipment_id,
            prediction_type="FORECAST",
            predicted_energy_wh=result.get("predicted_energy_wh"),
            forecast_timestamp=forecast_ts,
            confidence_note=result.get("confidence_note"),
            telemetry_id=telemetry_id,
        )
        db.add(prediction)
        db.commit()
    except Exception as exc:
        db.rollback()
        logger.error("Failed to save forecast prediction: %s", exc)

    return result
