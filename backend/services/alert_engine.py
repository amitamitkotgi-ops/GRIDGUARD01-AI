"""
backend/services/alert_engine.py
==================================
WHAT:  Threshold-based alert engine. Checks each telemetry reading against
       the limits defined in config/thresholds.yaml and creates Alert rows
       in the database when a threshold is exceeded.

WHY:   Separating alert logic from the route handler keeps routes thin and
       makes the alert rules easy to test independently.

HOW:   Called from POST /api/telemetry after the reading is saved:
           from backend.services.alert_engine import check_and_create_alerts
           alerts_generated = check_and_create_alerts(db, telemetry_row)

ALERT TYPES:
    HIGH_TEMPERATURE   — temperature_c exceeds threshold
    HIGH_CURRENT       — current_a exceeds threshold
    LOW_VOLTAGE        — voltage_v falls below threshold
    POWER_SPIKE        — power_w exceeds threshold
    (AI_ANOMALY and HEALTH_DEGRADATION are added in Phases 7 and 8)

DUPLICATE PREVENTION:
    If an alert of the same type and severity is already OPEN for the same
    equipment, a new one is NOT created. This prevents alert floods when
    a condition persists across many readings.
    The threshold used is the most severe applicable level (CRITICAL before
    WARNING). An existing WARNING alert is resolved and replaced if conditions
    escalate to CRITICAL.

THRESHOLDS:
    All numeric limits come from config/thresholds.yaml.
    They are loaded once at module import time and cached.
"""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import yaml
from sqlalchemy.orm import Session

from backend.database.models import Alert, Telemetry
from backend.utils.logger import get_logger

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# Load thresholds from YAML — once at import time
# ---------------------------------------------------------------------------
_THRESHOLDS_PATH = Path(__file__).parent.parent.parent / "config" / "thresholds.yaml"


def _load_thresholds() -> dict:
    """Load and return the thresholds YAML as a plain dict."""
    try:
        with open(_THRESHOLDS_PATH, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        logger.info("Alert thresholds loaded from %s", _THRESHOLDS_PATH)
        return data
    except FileNotFoundError:
        logger.error("Thresholds file not found at %s — using built-in defaults.", _THRESHOLDS_PATH)
        # Fallback defaults mirror thresholds.yaml exactly
        return {
            "temperature": {"warning": 65.0, "critical": 80.0},
            "current":     {"warning": 3.5,  "critical": 5.0},
            "voltage":     {"warning_low": 10.5, "critical_low": 9.0},
            "power":       {"warning": 40.0, "critical": 55.0},
            "health":      {"warning": 60,   "critical": 40},
            "anomaly":     {"warning_score": -0.1, "critical_score": -0.3},
        }


_THRESHOLDS: dict = _load_thresholds()


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _make_alert_id() -> str:
    """Generate a short unique alert ID."""
    return f"ALT-{uuid.uuid4().hex[:12].upper()}"


def _has_active_alert(
    db: Session,
    equipment_id: str,
    alert_type: str,
    severity: str,
) -> bool:
    """Return True if an OPEN alert of this type+severity already exists.

    Args:
        db:           Database session.
        equipment_id: Equipment to check.
        alert_type:   e.g. "HIGH_TEMPERATURE"
        severity:     "WARNING" or "CRITICAL"

    Returns:
        True if a duplicate active alert exists.
    """
    return (
        db.query(Alert)
        .filter_by(
            equipment_id=equipment_id,
            alert_type=alert_type,
            severity=severity,
            is_active=True,
        )
        .first()
        is not None
    )


def _resolve_lower_severity(
    db: Session,
    equipment_id: str,
    alert_type: str,
    lower_severity: str,
) -> None:
    """Close any open alerts of lower severity when a higher one fires.

    Example: if we are raising CRITICAL HIGH_TEMPERATURE, close any open
    WARNING HIGH_TEMPERATURE so the dashboard shows only the critical one.

    Args:
        db:             Database session.
        equipment_id:   Equipment to check.
        alert_type:     Alert category.
        lower_severity: The lower-severity level to resolve ("WARNING").
    """
    existing = (
        db.query(Alert)
        .filter_by(
            equipment_id=equipment_id,
            alert_type=alert_type,
            severity=lower_severity,
            status="OPEN",
            is_active=True,
        )
        .all()
    )
    for alert in existing:
        alert.status = "RESOLVED"
        alert.is_active = False
    if existing:
        db.flush()  # Write within the current transaction (caller commits)


def _create_alert(
    db: Session,
    equipment_id: str,
    alert_type: str,
    severity: str,
    message: str,
    telemetry_id: Optional[int] = None,
) -> Alert:
    """Create and add one Alert row to the session (does not commit).

    Args:
        db:           Database session.
        equipment_id: Equipment that triggered the alert.
        alert_type:   Alert category string.
        severity:     "WARNING" or "CRITICAL".
        message:      Human-readable description.
        telemetry_id: Optional link to the triggering telemetry row.

    Returns:
        The unsaved Alert ORM object.
    """
    alert = Alert(
        alert_id=_make_alert_id(),
        equipment_id=equipment_id,
        timestamp=datetime.now(timezone.utc),
        alert_type=alert_type,
        severity=severity,
        message=message,
        status="OPEN",
        is_active=True,
        telemetry_id=telemetry_id,
    )
    db.add(alert)
    logger.warning(
        "ALERT [%s] %s — %s: %s",
        severity,
        equipment_id,
        alert_type,
        message,
    )
    return alert


# ---------------------------------------------------------------------------
# Individual check functions
# ---------------------------------------------------------------------------

def _check_temperature(
    db: Session, row: Telemetry, thresholds: dict
) -> int:
    """Check temperature thresholds. Returns number of new alerts created."""
    t = row.temperature_c
    if t is None:
        return 0  # Missing/disconnected temperature sensor — never fabricate 0°C

    cfg = thresholds.get("temperature", {})
    critical = cfg.get("critical", 80.0)
    warning  = cfg.get("warning",  65.0)
    count    = 0

    if t >= critical:
        _resolve_lower_severity(db, row.equipment_id, "HIGH_TEMPERATURE", "WARNING")
        if not _has_active_alert(db, row.equipment_id, "HIGH_TEMPERATURE", "CRITICAL"):
            _create_alert(
                db, row.equipment_id, "HIGH_TEMPERATURE", "CRITICAL",
                f"Temperature {t:.1f}°C exceeds critical threshold {critical}°C.",
                row.id,
            )
            count += 1
    elif t >= warning:
        if not _has_active_alert(db, row.equipment_id, "HIGH_TEMPERATURE", "WARNING"):
            _create_alert(
                db, row.equipment_id, "HIGH_TEMPERATURE", "WARNING",
                f"Temperature {t:.1f}°C exceeds warning threshold {warning}°C.",
                row.id,
            )
            count += 1

    return count


def _check_current(
    db: Session, row: Telemetry, thresholds: dict
) -> int:
    """Check current thresholds. Returns number of new alerts created."""
    cfg      = thresholds.get("current", {})
    critical = cfg.get("critical", 5.0)
    warning  = cfg.get("warning",  3.5)
    i        = row.current_a
    count    = 0

    if i >= critical:
        _resolve_lower_severity(db, row.equipment_id, "HIGH_CURRENT", "WARNING")
        if not _has_active_alert(db, row.equipment_id, "HIGH_CURRENT", "CRITICAL"):
            _create_alert(
                db, row.equipment_id, "HIGH_CURRENT", "CRITICAL",
                f"Current {i:.3f}A exceeds critical threshold {critical}A.",
                row.id,
            )
            count += 1
    elif i >= warning:
        if not _has_active_alert(db, row.equipment_id, "HIGH_CURRENT", "WARNING"):
            _create_alert(
                db, row.equipment_id, "HIGH_CURRENT", "WARNING",
                f"Current {i:.3f}A exceeds warning threshold {warning}A.",
                row.id,
            )
            count += 1

    return count


def _check_voltage(
    db: Session, row: Telemetry, thresholds: dict
) -> int:
    """Check under-voltage thresholds. Returns number of new alerts created."""
    cfg      = thresholds.get("voltage", {})
    critical = cfg.get("critical_low", 9.0)
    warning  = cfg.get("warning_low",  10.5)
    v        = row.voltage_v
    count    = 0

    if v <= critical:
        _resolve_lower_severity(db, row.equipment_id, "LOW_VOLTAGE", "WARNING")
        if not _has_active_alert(db, row.equipment_id, "LOW_VOLTAGE", "CRITICAL"):
            _create_alert(
                db, row.equipment_id, "LOW_VOLTAGE", "CRITICAL",
                f"Voltage {v:.3f}V below critical threshold {critical}V.",
                row.id,
            )
            count += 1
    elif v <= warning:
        if not _has_active_alert(db, row.equipment_id, "LOW_VOLTAGE", "WARNING"):
            _create_alert(
                db, row.equipment_id, "LOW_VOLTAGE", "WARNING",
                f"Voltage {v:.3f}V below warning threshold {warning}V.",
                row.id,
            )
            count += 1

    return count


def _check_power(
    db: Session, row: Telemetry, thresholds: dict
) -> int:
    """Check power thresholds. Returns number of new alerts created."""
    cfg      = thresholds.get("power", {})
    critical = cfg.get("critical", 55.0)
    warning  = cfg.get("warning",  40.0)
    p        = row.power_w
    count    = 0

    if p >= critical:
        _resolve_lower_severity(db, row.equipment_id, "POWER_SPIKE", "WARNING")
        if not _has_active_alert(db, row.equipment_id, "POWER_SPIKE", "CRITICAL"):
            _create_alert(
                db, row.equipment_id, "POWER_SPIKE", "CRITICAL",
                f"Power {p:.3f}W exceeds critical threshold {critical}W.",
                row.id,
            )
            count += 1
    elif p >= warning:
        if not _has_active_alert(db, row.equipment_id, "POWER_SPIKE", "WARNING"):
            _create_alert(
                db, row.equipment_id, "POWER_SPIKE", "WARNING",
                f"Power {p:.3f}W exceeds warning threshold {warning}W.",
                row.id,
            )
            count += 1

    return count


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def check_and_create_alerts(
    db: Session,
    telemetry_row: Telemetry,
) -> int:
    """Run all threshold checks for one telemetry reading.

    Checks temperature, current, voltage, and power against thresholds.yaml.
    Creates Alert rows for any violations, avoiding duplicates.
    Commits all new alerts in a single flush.

    Args:
        db:            Database session (the caller holds the transaction).
        telemetry_row: The freshly-saved Telemetry ORM object.

    Returns:
        Number of new Alert rows created (0 if all values are normal).
    """
    total = 0
    try:
        total += _check_temperature(db, telemetry_row, _THRESHOLDS)
        total += _check_current(db, telemetry_row, _THRESHOLDS)
        total += _check_voltage(db, telemetry_row, _THRESHOLDS)
        total += _check_power(db, telemetry_row, _THRESHOLDS)

        if total > 0:
            db.commit()   # Commit all new alerts together
        return total

    except Exception as exc:
        db.rollback()
        logger.error("Alert engine error for telemetry id=%s: %s", telemetry_row.id, exc)
        return 0


def create_ai_alert(
    db: Session,
    equipment_id: str,
    alert_type: str,
    severity: str,
    message: str,
    telemetry_id: Optional[int] = None,
) -> bool:
    """Create an AI-generated alert (called from anomaly/health services).

    Args:
        db:           Database session.
        equipment_id: Equipment that triggered the alert.
        alert_type:   e.g. "AI_ANOMALY" or "HEALTH_DEGRADATION"
        severity:     "WARNING" or "CRITICAL"
        message:      Human-readable description.
        telemetry_id: Optional link to triggering telemetry row.

    Returns:
        True if a new alert was created, False if a duplicate was suppressed.
    """
    if _has_active_alert(db, equipment_id, alert_type, severity):
        return False
    try:
        _create_alert(db, equipment_id, alert_type, severity, message, telemetry_id)
        db.commit()
        return True
    except Exception as exc:
        db.rollback()
        logger.error("Failed to create AI alert: %s", exc)
        return False


# ---------------------------------------------------------------------------
# Alert Lifecycle Management (OPEN -> ACKNOWLEDGED -> RESOLVED)
# ---------------------------------------------------------------------------
_ALERT_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


class AlertTransitionError(Exception):
    """Raised when an alert lifecycle transition is invalid or alert is missing."""

    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def _get_validated_alert(db: Session, alert_id: str) -> Alert:
    if not alert_id or not _ALERT_ID_PATTERN.match(alert_id):
        raise AlertTransitionError(422, f"Invalid alert_id format: {alert_id!r}")
    alert = db.query(Alert).filter_by(alert_id=alert_id).first()
    if alert is None:
        raise AlertTransitionError(404, f"Alert '{alert_id}' not found.")
    return alert


def acknowledge_alert(db: Session, alert_id: str) -> Alert:
    """Transition an OPEN alert to ACKNOWLEDGED."""
    alert = _get_validated_alert(db, alert_id)
    if alert.status == "ACKNOWLEDGED":
        raise AlertTransitionError(409, f"Alert '{alert_id}' is already ACKNOWLEDGED.")
    if alert.status == "RESOLVED":
        raise AlertTransitionError(409, f"Cannot acknowledge RESOLVED alert '{alert_id}'.")
    if alert.status != "OPEN":
        raise AlertTransitionError(409, f"Invalid transition from {alert.status!r} to 'ACKNOWLEDGED'.")

    alert.status = "ACKNOWLEDGED"
    alert.is_active = True
    alert.acknowledged_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(alert)
    logger.info("Alert %s acknowledged (equipment=%s)", alert.alert_id, alert.equipment_id)
    return alert


def resolve_alert(db: Session, alert_id: str) -> Alert:
    """Transition an OPEN or ACKNOWLEDGED alert to RESOLVED."""
    alert = _get_validated_alert(db, alert_id)
    if alert.status == "RESOLVED":
        raise AlertTransitionError(409, f"Alert '{alert_id}' is already RESOLVED.")
    if alert.status not in ("OPEN", "ACKNOWLEDGED"):
        raise AlertTransitionError(409, f"Invalid transition from {alert.status!r} to 'RESOLVED'.")

    alert.status = "RESOLVED"
    alert.is_active = False
    alert.resolved_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(alert)
    logger.info("Alert %s resolved (equipment=%s)", alert.alert_id, alert.equipment_id)
    return alert
