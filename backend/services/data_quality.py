"""
backend/services/data_quality.py
================================
WHAT:  Modular Sensor Data Quality Engine for DC telemetry.

WHY:   Industrial telemetry must never silently convert missing or faulty
       sensor readings into zeros or pass corrupted measurements into AI
       models. This engine evaluates every reading across five dimensions:
         1. Missing data (distinguishing None from genuine 0.0)
         2. Sensor faults (NaN/Inf, type errors, out-of-range, DS18B20 -127°C)
         3. Stale / future timestamps (UTC-normalized)
         4. Duplicate (equipment_id, timestamp) detection
         5. DC power consistency (reported power_w vs voltage_v * current_a)

ASSUMPTIONS & CONFIG:
       Physical bounds are imported from backend.utils.validators (single
       source of truth). Stale/future windows and power tolerances are read
       from config.settings:
         - TELEMETRY_STALE_MAX_AGE_SECONDS = 60.0s (12x nominal 5s interval)
         - TELEMETRY_FUTURE_TOLERANCE_SECONDS = 30.0s (minor clock skew allowance)
         - POWER_TOLERANCE_ABS_W = 1.0 W, POWER_TOLERANCE_REL = 0.10 (10%)
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy.orm import Session

from backend.database.models import Telemetry
from backend.utils.validators import (
    CURRENT_MAX,
    CURRENT_MIN,
    ENERGY_MAX,
    ENERGY_MIN,
    POWER_MAX,
    POWER_MIN,
    TEMPERATURE_MAX,
    TEMPERATURE_MIN,
    VOLTAGE_MAX,
    VOLTAGE_MIN,
)
from config.settings import settings

# DS18B20 OneWire disconnected sentinel (-127.0 °C)
DS18B20_DISCONNECTED_TEMP_C = -126.0

_CORE_ELECTRICAL_FIELDS = ("voltage_v", "current_a", "power_w")
_ALL_SENSOR_FIELDS = ("voltage_v", "current_a", "power_w", "temperature_c")

_FIELD_LIMITS: dict[str, tuple[float, float]] = {
    "voltage_v":     (VOLTAGE_MIN, VOLTAGE_MAX),
    "current_a":     (CURRENT_MIN, CURRENT_MAX),
    "power_w":       (POWER_MIN, POWER_MAX),
    "temperature_c": (TEMPERATURE_MIN, TEMPERATURE_MAX),
    "energy_wh":     (ENERGY_MIN, ENERGY_MAX),
}


@dataclass
class DataQualityResult:
    """Structured output from the Sensor Data Quality Engine."""

    quality_status: str
    quality_score: float
    quality_flags: list[str] = field(default_factory=list)
    missing_fields: list[str] = field(default_factory=list)
    invalid_fields: list[str] = field(default_factory=list)
    stale_status: str = "UNKNOWN"
    duplicate_status: str = "UNKNOWN"
    power_consistency_status: str = "SKIPPED_MISSING_INPUTS"
    source: str = "unknown"

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable dictionary representation."""
        return asdict(self)


def _parse_utc_timestamp(raw_ts: Any) -> Optional[datetime]:
    """Parse an ISO-8601 string or datetime into a UTC-aware datetime."""
    if raw_ts is None:
        return None
    if isinstance(raw_ts, datetime):
        dt = raw_ts
    elif isinstance(raw_ts, str):
        try:
            dt = datetime.fromisoformat(raw_ts.replace("Z", "+00:00"))
        except ValueError:
            return None
    else:
        return None

    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _is_valid_number(value: Any) -> bool:
    """Return True if value is a finite int/float (excluding bool)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return math.isfinite(float(value))


def evaluate_telemetry_quality(
    reading: dict[str, Any],
    db: Optional[Session] = None,
    now: Optional[datetime] = None,
) -> DataQualityResult:
    """Evaluate telemetry data quality without mutating or fabricating values.

    Args:
        reading: Dictionary containing telemetry fields.
        db:      Optional SQLAlchemy session for duplicate timestamp lookup.
        now:     Optional UTC reference time (defaults to current UTC time).

    Returns:
        DataQualityResult with status, score (0-100), flags, and sub-statuses.
    """
    flags: list[str] = []
    missing_fields: list[str] = []
    invalid_fields: list[str] = []
    score = 100.0
    has_invalid = False
    has_warning = False

    source = str(reading.get("source") or "unknown").strip().lower()
    if source not in ("hardware", "simulator"):
        source = "unknown"

    # ── 1. Missing Data & 2. Sensor Faults ────────────────────────────────────
    numeric_values: dict[str, float] = {}

    for field_name in (*_ALL_SENSOR_FIELDS, "energy_wh"):
        val = reading.get(field_name)

        if val is None:
            if field_name in _ALL_SENSOR_FIELDS:
                missing_fields.append(field_name)
                flags.append(f"MISSING_{field_name.upper()}")
                if field_name in _CORE_ELECTRICAL_FIELDS:
                    has_invalid = True
                    score -= 30.0
                else:
                    # Optional sensor (e.g., disconnected DS18B20 temperature)
                    has_warning = True
                    score -= 15.0
            continue

        if not _is_valid_number(val):
            invalid_fields.append(field_name)
            if isinstance(val, (int, float)) and not isinstance(val, bool) and not math.isfinite(float(val)):
                flags.append(f"NON_FINITE_{field_name.upper()}")
            else:
                flags.append(f"INVALID_TYPE_{field_name.upper()}")
            has_invalid = True
            score -= 35.0
            continue

        num = float(val)
        min_val, max_val = _FIELD_LIMITS[field_name]

        if field_name == "temperature_c" and num <= DS18B20_DISCONNECTED_TEMP_C:
            invalid_fields.append(field_name)
            flags.append("DISCONNECTED_SENSOR_TEMPERATURE")
            has_invalid = True
            score -= 30.0
            continue

        if num < min_val or num > max_val:
            invalid_fields.append(field_name)
            flags.append(f"OUT_OF_RANGE_{field_name.upper()}")
            has_invalid = True
            score -= 30.0
            continue

        numeric_values[field_name] = num

    # ── 3. Stale / Future Telemetry ───────────────────────────────────────────
    ref_now = now or datetime.now(timezone.utc)
    if ref_now.tzinfo is None:
        ref_now = ref_now.replace(tzinfo=timezone.utc)

    ts = _parse_utc_timestamp(reading.get("timestamp"))
    if ts is None:
        stale_status = "UNKNOWN"
        flags.append("INVALID_TIMESTAMP")
        has_invalid = True
        score -= 25.0
    else:
        age_seconds = (ref_now - ts).total_seconds()
        if age_seconds > settings.TELEMETRY_STALE_MAX_AGE_SECONDS:
            stale_status = "STALE"
            flags.append("STALE_TIMESTAMP")
            has_warning = True
            score -= 10.0
        elif age_seconds < -settings.TELEMETRY_FUTURE_TOLERANCE_SECONDS:
            stale_status = "FUTURE"
            flags.append("FUTURE_TIMESTAMP")
            has_warning = True
            score -= 15.0
        else:
            stale_status = "FRESH"

    # ── 4. Duplicate Detection ────────────────────────────────────────────────
    equipment_id = reading.get("equipment_id")
    if db is not None and equipment_id and ts is not None:
        existing = (
            db.query(Telemetry.id)
            .filter(
                Telemetry.equipment_id == equipment_id,
                Telemetry.timestamp == ts,
                Telemetry.source == source,
            )
            .first()
        )
        if existing is not None:
            duplicate_status = "DUPLICATE"
            flags.append("DUPLICATE_TIMESTAMP")
            has_warning = True
            score -= 10.0
        else:
            duplicate_status = "UNIQUE"
    else:
        duplicate_status = "UNKNOWN"

    # ── 5. DC Power Consistency (P = V × I) ───────────────────────────────────
    if any(f in invalid_fields for f in _CORE_ELECTRICAL_FIELDS):
        power_consistency_status = "INVALID_INPUTS"
    elif any(f in missing_fields for f in _CORE_ELECTRICAL_FIELDS):
        power_consistency_status = "SKIPPED_MISSING_INPUTS"
    else:
        expected_power = numeric_values["voltage_v"] * numeric_values["current_a"]
        reported_power = numeric_values["power_w"]
        allowed_diff = max(
            settings.POWER_TOLERANCE_ABS_W,
            settings.POWER_TOLERANCE_REL * max(expected_power, 0.0),
        )
        if abs(reported_power - expected_power) <= allowed_diff:
            power_consistency_status = "CONSISTENT"
        else:
            power_consistency_status = "INCONSISTENT"
            flags.append("POWER_INCONSISTENCY")
            has_warning = True
            score -= 15.0

    # ── Final Status & Clamped Score ──────────────────────────────────────────
    clamped_score = round(max(0.0, min(100.0, score)), 2)

    if has_invalid:
        quality_status = "INVALID"
    elif has_warning:
        quality_status = "WARNING"
    else:
        quality_status = "VALID"

    return DataQualityResult(
        quality_status=quality_status,
        quality_score=clamped_score,
        quality_flags=flags,
        missing_fields=missing_fields,
        invalid_fields=invalid_fields,
        stale_status=stale_status,
        duplicate_status=duplicate_status,
        power_consistency_status=power_consistency_status,
        source=source,
    )
