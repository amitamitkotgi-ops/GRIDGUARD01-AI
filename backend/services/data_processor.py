"""
backend/services/data_processor.py
=====================================
WHAT:  Utility functions for processing raw telemetry data before it is
       stored or passed to AI services.

WHY:   Keeps calculation logic out of route handlers.  Routes should only
       receive a request, call a service, and return a response.

HOW:   Routes and other services import individual functions:
           from backend.services.data_processor import calculate_power, calculate_energy_increment

FUNCTIONS:
    calculate_power            — derive P from V and I (P = V × I)
    calculate_energy_increment — derive Wh for a short time window
    sanitise_status            — normalise the status field string
    prepare_telemetry_record   — turn a TelemetryCreate schema into a dict
                                 ready to be passed to the ORM model
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from backend.utils.logger import get_logger

logger = get_logger(__name__)


# ---------------------------------------------------------------------------
# Power calculation
# ---------------------------------------------------------------------------
def calculate_power(voltage_v: float, current_a: float) -> float:
    """Calculate electrical power using P = V × I.

    Args:
        voltage_v: Bus voltage in Volts.
        current_a: Current in Amperes.

    Returns:
        Power in Watts, rounded to 4 decimal places.

    Note:
        The INA219 sensor provides a direct power reading too.
        This function is useful as a cross-check or when the sensor
        does not report power directly.
    """
    return round(voltage_v * current_a, 4)


# ---------------------------------------------------------------------------
# Energy increment calculation
# ---------------------------------------------------------------------------
def calculate_energy_increment(power_w: float, interval_seconds: float) -> float:
    """Calculate the energy consumed in a short time window.

    Uses the simple formula:
        energy_wh = power_w × (interval_seconds / 3600)

    Args:
        power_w:          Average power during the interval (Watts).
        interval_seconds: Duration of the interval in seconds.

    Returns:
        Energy in Watt-hours, rounded to 6 decimal places.
    """
    if interval_seconds <= 0:
        return 0.0
    return round(power_w * (interval_seconds / 3600.0), 6)


# ---------------------------------------------------------------------------
# Status normalisation
# ---------------------------------------------------------------------------
_VALID_STATUSES = {"normal", "warning", "critical", "maintenance", "offline"}


def sanitise_status(status: str | None) -> str:
    """Normalise the device status string to a known value.

    Args:
        status: Raw status string from the device payload.

    Returns:
        A lowercase status string.  Falls back to "normal" if the value
        is missing or unrecognised.
    """
    if not status:
        return "normal"
    cleaned = status.strip().lower()
    if cleaned not in _VALID_STATUSES:
        logger.warning("Unknown status value %r — defaulting to 'normal'", status)
        return "normal"
    return cleaned


# ---------------------------------------------------------------------------
# Prepare a telemetry dict for ORM insertion
# ---------------------------------------------------------------------------
def prepare_telemetry_record(payload: Any) -> dict[str, Any]:
    """Convert a TelemetryCreate Pydantic model into a plain dict for the ORM.

    This is where any server-side derivation happens:
    - status is sanitised
    - received_at is set to now (server clock)

    Args:
        payload: A TelemetryCreate instance (Pydantic model).

    Returns:
        A dict with all fields needed to create a Telemetry ORM object.
    """
    return {
        "timestamp":     payload.timestamp,
        "device_id":     payload.device_id,
        "equipment_id":  payload.equipment_id,
        "source":        payload.source,
        "voltage_v":     round(float(payload.voltage_v), 4),
        "current_a":     round(float(payload.current_a), 4),
        "power_w":       round(float(payload.power_w), 4),
        "temperature_c": round(float(payload.temperature_c), 4) if payload.temperature_c is not None else None,
        "energy_wh":     round(float(payload.energy_wh), 6),
        "status":        sanitise_status(payload.status),
        "received_at":   datetime.now(timezone.utc),
    }
