"""
backend/services/analytics_service.py
=======================================
WHAT:  Aggregation logic for analytics endpoints.
WHY:   Keeps query logic out of route handlers.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.database.models import Alert, Prediction, Telemetry
from backend.utils.logger import get_logger

logger = get_logger(__name__)


def get_summary(
    db: Session,
    equipment_id: str = "MOTOR_001",
    source: str | None = None,
) -> dict[str, Any]:
    """Compute the overall system summary for one equipment (optionally filtered by source)."""
    tel_q = db.query(Telemetry).filter_by(equipment_id=equipment_id)
    if source:
        tel_q = tel_q.filter(Telemetry.source == source)

    total = tel_q.count()
    latest = tel_q.order_by(Telemetry.timestamp.desc()).first()

    avg_q = db.query(func.avg(Telemetry.power_w)).filter_by(equipment_id=equipment_id)
    max_q = db.query(func.max(Telemetry.temperature_c)).filter_by(equipment_id=equipment_id)
    if source:
        avg_q = avg_q.filter(Telemetry.source == source)
        max_q = max_q.filter(Telemetry.source == source)
    avg_power = avg_q.scalar()
    max_temp = max_q.scalar()

    alert_q = db.query(Alert).filter_by(equipment_id=equipment_id, is_active=True)
    if source:
        alert_q = alert_q.join(Telemetry, Alert.telemetry_id == Telemetry.id).filter(
            Telemetry.source == source
        )
    open_alerts = alert_q.count()

    anom_q = (
        db.query(Prediction)
        .filter_by(equipment_id=equipment_id, prediction_type="ANOMALY")
        .filter(Prediction.anomaly_classification == "ANOMALY")
    )
    if source:
        anom_q = anom_q.join(Telemetry, Prediction.telemetry_id == Telemetry.id).filter(
            Telemetry.source == source
        )
    anomaly_count = anom_q.count()

    health_q = db.query(Prediction).filter_by(equipment_id=equipment_id, prediction_type="HEALTH")
    if source:
        health_q = health_q.join(Telemetry, Prediction.telemetry_id == Telemetry.id).filter(
            Telemetry.source == source
        )
    health_row = health_q.order_by(Prediction.timestamp.desc()).first()

    return {
        "equipment_id":             equipment_id,
        "total_telemetry_readings": total,
        "latest_voltage_v":         latest.voltage_v if latest else None,
        "latest_current_a":         latest.current_a if latest else None,
        "latest_power_w":           latest.power_w if latest else None,
        "latest_temperature_c":     latest.temperature_c if latest else None,
        "avg_power_w":              round(avg_power, 4) if avg_power is not None else None,
        "max_temperature_c":        max_temp,
        "total_energy_wh":          latest.energy_wh if latest else None,
        "open_alert_count":         open_alerts,
        "anomaly_count":            anomaly_count,
        "health_score":             health_row.health_score if health_row else None,
        "risk_level":               health_row.risk_level if health_row else "UNKNOWN",
        "last_updated":             latest.timestamp if latest else None,
    }


def get_energy_analytics(
    db: Session,
    equipment_id: str = "MOTOR_001",
    source: str | None = None,
) -> dict[str, Any]:
    """Compute energy analytics for one equipment (optionally filtered by source)."""
    q = db.query(Telemetry).filter_by(equipment_id=equipment_id)
    q = q.filter(Telemetry.source == (source or "simulator"))
    rows = q.order_by(Telemetry.timestamp.desc()).limit(100).all()

    if not rows:
        return {
            "equipment_id":         equipment_id,
            "period_readings":      0,
            "total_energy_wh":      None,
            "avg_power_w":          None,
            "max_power_w":          None,
            "min_power_w":          None,
            "forecast_next_hour_wh": None,
            "forecast_confidence":  None,
            "prototype_note":       "No telemetry data available.",
        }

    powers = [r.power_w for r in rows]

    from ai_models.energy_forecasting.predict import forecast_energy
    readings = [{"power_w": r.power_w, "energy_wh": r.energy_wh} for r in reversed(rows)]
    fc = forecast_energy(readings)

    return {
        "equipment_id":         equipment_id,
        "period_readings":      len(rows),
        "total_energy_wh":      rows[0].energy_wh if rows else None,
        "avg_power_w":          round(sum(powers) / len(powers), 4),
        "max_power_w":          max(powers),
        "min_power_w":          min(powers),
        "forecast_next_hour_wh": fc.get("predicted_energy_wh"),
        "forecast_confidence":  fc.get("confidence_note"),
        "prototype_note":       fc.get("prototype_note", ""),
    }
