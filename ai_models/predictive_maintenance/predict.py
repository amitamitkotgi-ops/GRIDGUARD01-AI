"""
ai_models/predictive_maintenance/predict.py
============================================
WHAT:  Computes the equipment health score from a window of recent readings.

WHY:   Separating the scoring logic from the backend service keeps the
       AI layer independent from FastAPI and SQLAlchemy.

HOW:   Called by backend/services/prediction_service.py:
           from ai_models.predictive_maintenance.predict import predict_health
           result = predict_health(recent_readings)

INPUT:
       recent_readings — list of dicts, each with:
           voltage_v, current_a, power_w, temperature_c, energy_wh

       Minimum 1 reading required.  Recommended: last 12 readings (~1 minute).

OUTPUT:
       {
           "health_score":    float,   # 0–100 (100 = perfect)
           "risk_level":      str,     # "LOW", "MEDIUM", "HIGH", "CRITICAL"
           "risk_factors":    list,    # List of human-readable factor strings
           "recommendation":  str,     # Action advice
           "readings_used":   int,     # How many readings were analysed
           "prototype_note":  str,     # Disclaimer
       }
"""

from __future__ import annotations

import statistics
from typing import Any

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from ai_models.predictive_maintenance.model import (
    PENALTY_RULES,
    RECOMMENDATIONS,
    get_risk_level,
)
from backend.utils.logger import get_logger

logger = get_logger(__name__)

# Minimum readings needed before we attempt scoring
MIN_READINGS = 1

# Use at most this many recent readings (keep window manageable)
MAX_WINDOW = 20

_PROTOTYPE_NOTE = (
    "PROTOTYPE: Health score computed from rule-based heuristics on SYNTHETIC data. "
    "Not validated against real motor failure data. "
    "Do not use for safety-critical decisions."
)


def predict_health(recent_readings: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute equipment health score from a window of recent telemetry.

    Algorithm:
        1. Take up to MAX_WINDOW most recent readings.
        2. Compute the MEAN of each sensor field across the window.
        3. Apply PENALTY_RULES — deduct points for each violated rule.
        4. Clamp final score to [0, 100].
        5. Determine risk level and recommendation.

    Args:
        recent_readings: List of telemetry dicts (newest last is fine —
                         order doesn't matter for mean-based scoring).

    Returns:
        Health result dict (see module docstring for full schema).
    """
    if not recent_readings:
        return _insufficient_data_response(0)

    # Take the most recent window
    window = recent_readings[-MAX_WINDOW:]
    n = len(window)

    if n < MIN_READINGS:
        return _insufficient_data_response(n)

    # ── Compute mean values ────────────────────────────────────────────────────
    fields = ["voltage_v", "current_a", "power_w", "temperature_c", "energy_wh"]
    means: dict[str, float] = {}
    for field in fields:
        values = [r.get(field, 0.0) for r in window if r.get(field) is not None]
        means[field] = statistics.mean(values) if values else 0.0

    # ── Apply penalty rules ────────────────────────────────────────────────────
    health_score = 100.0
    risk_factors: list[str] = []
    applied_rules: set[str] = set()  # Track which fields already penalised

    # Sort rules by penalty descending so we apply the largest penalty first
    sorted_rules = sorted(PENALTY_RULES, key=lambda r: r.penalty, reverse=True)

    for rule in sorted_rules:
        mean_val = means.get(rule.field, 0.0)
        violated = (
            (rule.comparison == "gt" and mean_val > rule.threshold) or
            (rule.comparison == "lt" and mean_val < rule.threshold)
        )
        if violated:
            # Only apply the most severe penalty per field
            if rule.field not in applied_rules:
                health_score -= rule.penalty
                risk_factors.append(f"{rule.description} (mean {mean_val:.2f}, -{rule.penalty:g} points)")
                applied_rules.add(rule.field)

    # Clamp to valid range
    health_score = max(0.0, min(100.0, health_score))
    health_score = round(health_score, 1)

    risk_level     = get_risk_level(health_score)
    recommendation = "Heuristic estimate, no lifetime prediction. " + RECOMMENDATIONS[risk_level]
    if any(r.get("temperature_c") is None for r in window):
        recommendation += " Incomplete temperature history reduces confidence. Inspect sensor."
    elif len(window) >= 6:
        temperatures = [r["temperature_c"] for r in window]
        if statistics.mean(temperatures[-3:]) - statistics.mean(temperatures[:3]) > 5:
            recommendation += " Rising temperature. Check cooling and load."

    logger.debug(
        "Health score: %.1f  risk=%s  factors=%d  readings=%d",
        health_score, risk_level, len(risk_factors), n,
    )

    return {
        "health_score":   health_score,
        "risk_level":     risk_level,
        "risk_factors":   risk_factors,
        "recommendation": recommendation,
        "readings_used":  n,
        "prototype_note": _PROTOTYPE_NOTE,
    }


def _insufficient_data_response(n: int) -> dict[str, Any]:
    """Return a safe default when there are not enough readings."""
    return {
        "health_score":   None,
        "risk_level":     "UNKNOWN",
        "risk_factors":   [],
        "recommendation": (
            f"Insufficient data for health assessment ({n} readings available). "
            "Collect more readings from this source."
        ),
        "readings_used":  n,
        "prototype_note": _PROTOTYPE_NOTE,
    }
