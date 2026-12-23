"""
backend/services/prediction_service.py
========================================
WHAT:  Backend service for prototype predictive maintenance.

       Queries recent telemetry from the database, calls the health scoring
       model, saves the result as a Prediction row, and raises a
       HEALTH_DEGRADATION alert if health is degraded.

WHY:   Keeps AI logic out of route handlers.

HOW:   Called from POST /api/telemetry after anomaly detection:
           from backend.services.prediction_service import run_health_assessment
           health_result = run_health_assessment(db, equipment_id, telemetry_id)

       Also called directly from GET /api/analytics/health.

WINDOW:
       Uses the most recent N_RECENT_READINGS telemetry rows for the equipment.
       Default: 12 readings (~1 minute at 5-second intervals).
"""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy.orm import Session

from backend.database.models import Prediction, Telemetry
from backend.services.alert_engine import create_ai_alert
from backend.utils.logger import get_logger

logger = get_logger(__name__)

# How many recent readings to use for health scoring
N_RECENT_READINGS = 12


def _get_recent_readings(
    db: Session,
    equipment_id: str,
    n: int = N_RECENT_READINGS,
    source: str | None = None,
) -> list[dict[str, Any]]:
    """Fetch the N most recent telemetry readings for an equipment."""
    query = db.query(Telemetry).filter(Telemetry.equipment_id == equipment_id)
    if source:
        query = query.filter(Telemetry.source == source)
    rows = query.order_by(Telemetry.timestamp.desc()).limit(n).all()
    # Reverse so newest is last (natural time order)
    rows = list(reversed(rows))
    return [
        {
            "voltage_v":     row.voltage_v,
            "current_a":     row.current_a,
            "power_w":       row.power_w,
            "temperature_c": row.temperature_c,
            "energy_wh":     row.energy_wh,
        }
        for row in rows
    ]


def run_health_assessment(
    db: Session,
    equipment_id: str,
    telemetry_id: int | None = None,
    source: str | None = None,
) -> dict[str, Any]:
    """Run the health assessment for an equipment and persist the result."""
    from ai_models.predictive_maintenance.predict import predict_health

    readings = _get_recent_readings(db, equipment_id, source=source)
    result = predict_health(readings)
    if telemetry_id is None:
        return result

    # ── Persist prediction ─────────────────────────────────────────────────────
    try:
        prediction = Prediction(
            equipment_id=equipment_id,
            prediction_type="HEALTH",
            health_score=result.get("health_score"),
            risk_level=result.get("risk_level"),
            risk_factors=json.dumps(result.get("risk_factors", [])),
            recommendation=result.get("recommendation"),
            severity=_risk_to_severity(result.get("risk_level", "UNKNOWN")),
            telemetry_id=telemetry_id,
        )
        db.add(prediction)
        db.commit()
    except Exception as exc:
        db.rollback()
        logger.error("Failed to save health prediction: %s", exc)

    # ── Create alert if risk is HIGH or CRITICAL ───────────────────────────────
    risk_level = result.get("risk_level", "UNKNOWN")
    health_score = result.get("health_score")

    if risk_level in ("HIGH", "CRITICAL") and health_score is not None:
        severity = "CRITICAL" if risk_level == "CRITICAL" else "WARNING"
        factors  = result.get("risk_factors", [])
        message  = (
            f"Equipment health degraded. Score={health_score:.1f}/100. "
            f"Risk={risk_level}. "
            f"Factors: {', '.join(factors[:3]) if factors else 'none'}. "
            "PROTOTYPE heuristic — not validated against real failure data."
        )
        create_ai_alert(
            db=db,
            equipment_id=equipment_id,
            alert_type="HEALTH_DEGRADATION",
            severity=severity,
            message=message,
            telemetry_id=telemetry_id,
        )
        logger.warning(
            "Health degraded | equipment=%s score=%.1f risk=%s",
            equipment_id, health_score, risk_level,
        )

    return result


def _risk_to_severity(risk_level: str) -> str:
    """Map risk level to alert severity string."""
    mapping = {
        "LOW":      "NORMAL",
        "MEDIUM":   "WARNING",
        "HIGH":     "WARNING",
        "CRITICAL": "CRITICAL",
        "UNKNOWN":  "NORMAL",
    }
    return mapping.get(risk_level, "NORMAL")


def get_latest_health(
    db: Session,
    equipment_id: str,
    source: str | None = None,
) -> dict[str, Any] | None:
    """Return the most recent stored health prediction for an equipment."""
    query = db.query(Prediction).filter_by(
        equipment_id=equipment_id, prediction_type="HEALTH"
    )
    if source:
        query = query.join(Telemetry, Prediction.telemetry_id == Telemetry.id).filter(
            Telemetry.source == source
        )
    row = query.order_by(Prediction.timestamp.desc()).first()
    if row is None:
        return None
    return {
        "health_score":   row.health_score,
        "risk_level":     row.risk_level or "UNKNOWN",
        "risk_factors":   json.loads(row.risk_factors) if row.risk_factors else [],
        "recommendation": row.recommendation or "",
        "readings_used":  N_RECENT_READINGS,
        "prototype_note": (
            "PROTOTYPE: Health score from rule-based heuristics. "
            "Not validated against real failure data."
        ),
    }
