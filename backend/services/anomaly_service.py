"""
backend/services/anomaly_service.py
=====================================
WHAT:  Backend service that runs anomaly detection on incoming telemetry
       and optionally creates an AI_ANOMALY alert when an anomaly is detected.

WHY:   Keeps AI logic out of route handlers.  The route calls one function
       and gets back a result dict.

HOW:   Called from POST /api/telemetry after the telemetry row is committed:
           from backend.services.anomaly_service import run_anomaly_detection
           anomaly_result = run_anomaly_detection(db, telemetry_row)

RETURNS:
       A dict with anomaly_score, classification, severity, model_available.
       On anomaly detection (WARNING/CRITICAL), creates an AI_ANOMALY alert.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from backend.database.models import Telemetry, Prediction
from backend.services.alert_engine import create_ai_alert
from backend.utils.logger import get_logger

logger = get_logger(__name__)


def run_anomaly_detection(
    db: Session,
    telemetry_row: Telemetry,
) -> dict[str, Any]:
    """Run anomaly detection on a telemetry reading and persist the result.

    Steps:
        1. Build a feature dict from the telemetry row.
        2. Call predict_anomaly() from the AI model layer.
        3. Save a Prediction row (type=ANOMALY) to the database.
        4. If anomalous, call create_ai_alert() to raise an AI_ANOMALY alert.

    Args:
        db:            Database session.
        telemetry_row: Committed Telemetry ORM object.

    Returns:
        The prediction result dict from predict_anomaly().
        Always returns a dict even if the model is unavailable or errors occur.
    """
    # Import here to avoid circular imports and to keep the model loading lazy
    from ai_models.anomaly_detection.predict import predict_anomaly

    # Build feature dict from ORM object
    reading = {
        "voltage_v":     telemetry_row.voltage_v,
        "current_a":     telemetry_row.current_a,
        "power_w":       telemetry_row.power_w,
        "temperature_c": telemetry_row.temperature_c,
        "energy_wh":     telemetry_row.energy_wh,
    }

    try:
        result = predict_anomaly(reading)
    except Exception as exc:
        logger.error("Anomaly service error: %s", exc)
        return {
            "anomaly_score":    None,
            "classification":   "UNKNOWN",
            "severity":         "NORMAL",
            "model_available":  False,
            "note":             str(exc),
        }

    # ── Persist prediction to database ────────────────────────────────────────
    try:
        prediction = Prediction(
            equipment_id=telemetry_row.equipment_id,
            prediction_type="ANOMALY",
            anomaly_score=result.get("anomaly_score"),
            anomaly_classification=result.get("classification"),
            severity=result.get("severity"),
            telemetry_id=telemetry_row.id,
        )
        db.add(prediction)
        db.commit()
    except Exception as exc:
        db.rollback()
        logger.error("Failed to save anomaly prediction: %s", exc)

    # ── Create alert if anomaly detected ──────────────────────────────────────
    severity = result.get("severity", "NORMAL")
    if severity in ("WARNING", "CRITICAL") and result.get("model_available"):
        score = result.get("anomaly_score")
        create_ai_alert(
            db=db,
            equipment_id=telemetry_row.equipment_id,
            alert_type="AI_ANOMALY",
            severity=severity,
            message=(
                f"Isolation Forest anomaly detected. "
                f"Score={score:.4f}. "
                f"Classification={result.get('classification')}. "
                "PROTOTYPE: trained on synthetic data."
            ),
            telemetry_id=telemetry_row.id,
        )
        logger.info(
            "Anomaly detected | equipment=%s score=%.4f severity=%s",
            telemetry_row.equipment_id,
            score if score is not None else 0.0,
            severity,
        )

    return result
