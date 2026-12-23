"""
backend/utils/validators.py
============================
WHAT:  Reusable validation helpers used by Pydantic schemas and services.

WHY:   Centralising validation logic means the same rules apply whether
       telemetry arrives via the REST API, the simulator, or future ESP32.

HOW:   Import individual functions where needed:
           from backend.utils.validators import validate_telemetry_values
"""

from __future__ import annotations

from typing import Any


# ---------------------------------------------------------------------------
# Physical range constants
# ---------------------------------------------------------------------------
# These are the widest physically plausible ranges for the prototype motor.
# They are intentionally generous — we don't want to reject real readings.
# Threshold-based *alerts* use the tighter values in config/thresholds.yaml.

VOLTAGE_MIN: float = 0.0
VOLTAGE_MAX: float = 30.0      # Well above the 12V motor rating

CURRENT_MIN: float = 0.0
CURRENT_MAX: float = 20.0      # Generous upper bound for a small DC motor

POWER_MIN: float = 0.0
POWER_MAX: float = 300.0       # V_max × I_max = 30 × 20 = 600, use 300 for safety

TEMPERATURE_MIN: float = -20.0  # Cold storage / winter environment
TEMPERATURE_MAX: float = 150.0  # Upper sensor limit of DS18B20

ENERGY_MIN: float = 0.0
ENERGY_MAX: float = 1_000_000.0  # Wh — very large to allow long cumulative runs


def validate_telemetry_values(data: dict[str, Any]) -> list[str]:
    """Check that all numeric telemetry fields are within physical limits.

    Args:
        data: Dictionary of telemetry field names to values.

    Returns:
        A list of human-readable error strings.
        An empty list means all values are valid.

    Example:
        errors = validate_telemetry_values({"voltage_v": -1.0, ...})
        # errors == ["voltage_v must be >= 0.0, got -1.0"]
    """
    errors: list[str] = []

    checks = [
        ("voltage_v",     data.get("voltage_v"),     VOLTAGE_MIN,     VOLTAGE_MAX),
        ("current_a",     data.get("current_a"),     CURRENT_MIN,     CURRENT_MAX),
        ("power_w",       data.get("power_w"),       POWER_MIN,       POWER_MAX),
        ("temperature_c", data.get("temperature_c"), TEMPERATURE_MIN, TEMPERATURE_MAX),
        ("energy_wh",     data.get("energy_wh"),     ENERGY_MIN,      ENERGY_MAX),
    ]

    for field, value, min_val, max_val in checks:
        if value is None:
            continue  # Missing fields are handled by Pydantic required-field validation
        if not isinstance(value, (int, float)):
            errors.append(f"{field} must be a number, got {type(value).__name__!r}")
            continue
        if value < min_val:
            errors.append(f"{field} must be >= {min_val}, got {value}")
        if value > max_val:
            errors.append(f"{field} must be <= {max_val}, got {value}")

    return errors
