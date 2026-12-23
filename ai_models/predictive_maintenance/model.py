"""
ai_models/predictive_maintenance/model.py
==========================================
WHAT:  Health/risk scoring rules for the prototype predictive maintenance module.

WHY:   Real equipment failure data is NOT available for this prototype.
       Instead, we use a rule-based approach that penalises health score
       based on recent sensor behaviour.

       This is CLEARLY a prototype heuristic, NOT a validated ML model.

HOW:   predict.py calls score_health() with a list of recent telemetry readings.
       The function returns a health score (0-100), risk level, risk factors,
       and a recommendation.

SCORING RULES:
       Health starts at 100.
       Penalties are applied for:
         - High temperature readings
         - High current readings
         - Low voltage readings
         - High power readings
         - Recent anomaly detections
         - Sensor reading variance (instability)

       Each rule deducts points from the base score.
       The final score is clamped to [0, 100].

RISK LEVELS:
       >= 80   : LOW    — normal operation
       60-79   : MEDIUM — monitor closely
       40-59   : HIGH   — maintenance recommended
       < 40    : CRITICAL — immediate attention required

IMPORTANT DISCLAIMER:
       This prototype was built with SYNTHETIC simulator data.
       It has NOT been validated against real motor failure events.
       Do NOT use this for safety-critical decisions.
       Retrain/revalidate with real failure data before production use.
"""

from __future__ import annotations

from dataclasses import dataclass, field


# ---------------------------------------------------------------------------
# Risk level thresholds
# ---------------------------------------------------------------------------
RISK_THRESHOLDS = {
    "LOW":      80,   # health_score >= 80
    "MEDIUM":   60,   # 60 <= health_score < 80
    "HIGH":     40,   # 40 <= health_score < 60
    "CRITICAL":  0,   # health_score < 40
}


def get_risk_level(health_score: float) -> str:
    """Map a numeric health score to a risk level string.

    Args:
        health_score: Float in range [0, 100].

    Returns:
        One of: "LOW", "MEDIUM", "HIGH", "CRITICAL".
    """
    if health_score >= RISK_THRESHOLDS["LOW"]:
        return "LOW"
    elif health_score >= RISK_THRESHOLDS["MEDIUM"]:
        return "MEDIUM"
    elif health_score >= RISK_THRESHOLDS["HIGH"]:
        return "HIGH"
    else:
        return "CRITICAL"


# ---------------------------------------------------------------------------
# Penalty rules
# ---------------------------------------------------------------------------
# Each entry: (field, comparison, threshold, penalty_points, description)
# comparison: "gt" (greater than) or "lt" (less than)

@dataclass
class PenaltyRule:
    """One penalty rule applied to the mean value of a sensor field."""
    field: str           # Column name in the reading dict
    comparison: str      # "gt" or "lt"
    threshold: float     # Value to compare against
    penalty: float       # Points to deduct from health score
    description: str     # Human-readable risk factor description


PENALTY_RULES: list[PenaltyRule] = [
    # Temperature penalties
    PenaltyRule("temperature_c", "gt", 75.0, 30.0,
                "Critical temperature: mean temperature above 75°C"),
    PenaltyRule("temperature_c", "gt", 65.0, 15.0,
                "Elevated temperature: mean temperature above 65°C"),
    PenaltyRule("temperature_c", "gt", 55.0,  8.0,
                "Warm temperature: mean temperature above 55°C"),

    # Current penalties
    PenaltyRule("current_a",    "gt",  4.5,  25.0,
                "Critical overcurrent: mean current above 4.5A"),
    PenaltyRule("current_a",    "gt",  3.0,  12.0,
                "Elevated current: mean current above 3.0A"),
    PenaltyRule("current_a",    "gt",  2.0,   5.0,
                "Slightly elevated current: mean current above 2.0A"),

    # Voltage drop penalties
    PenaltyRule("voltage_v",    "lt",  9.5,  20.0,
                "Severe undervoltage: mean voltage below 9.5V"),
    PenaltyRule("voltage_v",    "lt", 10.5,  10.0,
                "Undervoltage: mean voltage below 10.5V"),

    # Power penalties
    PenaltyRule("power_w",      "gt", 50.0,  15.0,
                "High power consumption: mean power above 50W"),
    PenaltyRule("power_w",      "gt", 35.0,   7.0,
                "Elevated power consumption: mean power above 35W"),
]


# ---------------------------------------------------------------------------
# Recommendations by risk level
# ---------------------------------------------------------------------------
RECOMMENDATIONS: dict[str, str] = {
    "LOW": (
        "Equipment operating within expected prototype limits. "
        "No immediate action required. Continue routine monitoring."
    ),
    "MEDIUM": (
        "Equipment showing mild signs of stress. "
        "Monitor sensor trends closely. Schedule inspection if condition persists."
    ),
    "HIGH": (
        "Equipment health degraded. Elevated risk of failure. "
        "Reduce load if possible. Schedule maintenance soon."
    ),
    "CRITICAL": (
        "CRITICAL: Equipment health severely degraded. "
        "Immediate inspection and maintenance strongly recommended. "
        "Consider shutting down to prevent damage."
    ),
}
