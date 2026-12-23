"""
ai_models/energy_forecasting/predict.py
=========================================
WHAT:  Inference function for next-hour energy consumption forecasting.

HOW:   from ai_models.energy_forecasting.predict import forecast_energy
       result = forecast_energy(recent_readings)

INPUT:
       recent_readings — list of dicts with at least: power_w, energy_wh
       Needs at least 3 readings. More is better (up to ~24 readings).

OUTPUT:
       {
           "forecast_timestamp":   str (ISO 8601 UTC),
           "predicted_energy_wh":  float or None,
           "confidence_note":      str,
           "readings_used":        int,
           "method":               str,
           "prototype_note":       str,
       }
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from ai_models.energy_forecasting.model import (
    MIN_READINGS_FOR_FORECAST,
    SAMPLE_INTERVAL_SECONDS,
    forecast_next_hour_wh,
)
from backend.utils.logger import get_logger

logger = get_logger(__name__)

_PROTOTYPE_NOTE = (
    "PROTOTYPE: EWMA baseline forecast on SYNTHETIC data. "
    "Accuracy is unknown. Do not use for operational planning."
)

# Maximum readings to use for forecast (keeps it responsive)
MAX_FORECAST_WINDOW = 24   # ~2 minutes at 5-second intervals


def forecast_energy(recent_readings: list[dict[str, Any]]) -> dict[str, Any]:
    """Forecast next-hour energy consumption from recent telemetry.

    Args:
        recent_readings: List of telemetry dicts with power_w and energy_wh.
                         Ordered oldest to newest.

    Returns:
        Forecast result dict (see module docstring).
    """
    n = len(recent_readings)

    if n < MIN_READINGS_FOR_FORECAST:
        return _insufficient_data_response(n)

    # Take the most recent window
    window = recent_readings[-MAX_FORECAST_WINDOW:]
    n_used = len(window)

    # Compute per-reading energy increments from power values
    # E_increment = P × (interval / 3600)
    increments = [
        r.get("power_w", 0.0) * (SAMPLE_INTERVAL_SECONDS / 3600.0)
        for r in window
    ]

    predicted_wh = forecast_next_hour_wh(increments)

    if predicted_wh is None:
        return _insufficient_data_response(n_used)

    forecast_ts = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()

    confidence = _confidence_note(n_used)

    logger.debug(
        "Forecast: predicted_wh=%.4f  readings=%d",
        predicted_wh, n_used,
    )

    return {
        "forecast_timestamp":  forecast_ts,
        "predicted_energy_wh": predicted_wh,
        "confidence_note":     confidence,
        "readings_used":       n_used,
        "method":              "EWMA (exponentially weighted moving average)",
        "prototype_note":      _PROTOTYPE_NOTE,
    }


def _confidence_note(n: int) -> str:
    if n < 6:
        return f"Low confidence — only {n} readings available. Accumulate more data."
    elif n < 12:
        return f"Moderate confidence — {n} readings used. Continue monitoring."
    else:
        return f"Reasonable estimate — {n} readings used (~{n * 5}s window)."


def _insufficient_data_response(n: int) -> dict[str, Any]:
    return {
        "forecast_timestamp":  None,
        "predicted_energy_wh": None,
        "confidence_note": (
            f"Insufficient data — {n} readings available, "
            f"need at least {MIN_READINGS_FOR_FORECAST}."
        ),
        "readings_used":  n,
        "method":         "EWMA",
        "prototype_note": _PROTOTYPE_NOTE,
    }
