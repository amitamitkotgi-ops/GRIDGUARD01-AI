"""
backend/api/schemas/telemetry_schema.py
========================================
WHAT:  Pydantic models that define the shape of telemetry JSON payloads.

WHY:   FastAPI uses these models to:
         1. Validate incoming POST /api/telemetry request bodies.
         2. Document the expected JSON shape in /docs (Swagger UI).
         3. Serialise outgoing GET /api/telemetry responses.

HOW:   TelemetryCreate  — what the ESP32 / simulator sends to the API.
       TelemetryResponse — what the API returns to the caller.

TIMESTAMP FORMAT:
       All timestamps are UTC, ISO 8601, timezone-aware.
       Example: "2026-10-07T15:30:00Z"
       The ESP32 firmware and simulator must both send this format.
"""

from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, field_validator

from backend.utils.validators import (
    CURRENT_MAX,
    CURRENT_MIN,
    ENERGY_MIN,
    POWER_MAX,
    POWER_MIN,
    TEMPERATURE_MAX,
    TEMPERATURE_MIN,
    VOLTAGE_MAX,
    VOLTAGE_MIN,
)


# ---------------------------------------------------------------------------
# Request model — used for POST /api/telemetry
# ---------------------------------------------------------------------------
class TelemetryCreate(BaseModel):
    """Payload sent by the ESP32 (or simulator) to POST /api/telemetry.

    All numeric fields have generous physical-range validation so realistic
    prototype readings are never incorrectly rejected.
    """

    # ── Identity fields ───────────────────────────────────────────────────────
    timestamp: datetime = Field(
        ...,
        description="UTC timestamp of the reading (ISO 8601, timezone-aware). "
                    "Example: 2026-10-07T15:30:00Z",
    )
    device_id: str = Field(
        ...,
        min_length=1,
        max_length=64,
        description="Unique identifier of the ESP32 device. Example: ESP32_001",
    )
    equipment_id: str = Field(
        ...,
        min_length=1,
        max_length=64,
        description="Identifier of the monitored equipment. Example: MOTOR_001",
    )
    source: Literal["hardware", "simulator"] = Field(
        default="simulator",
        description="Origin of telemetry: 'hardware' (ESP32) or 'simulator'.",
    )

    # ── Sensor readings ───────────────────────────────────────────────────────
    voltage_v: float = Field(
        ...,
        ge=VOLTAGE_MIN,
        le=VOLTAGE_MAX,
        description="Bus voltage measured by INA219 (Volts). Range: 0–30 V.",
    )
    current_a: float = Field(
        ...,
        ge=CURRENT_MIN,
        le=CURRENT_MAX,
        description="Current measured by INA219 (Amperes). Range: 0–20 A.",
    )
    power_w: float = Field(
        ...,
        ge=POWER_MIN,
        le=POWER_MAX,
        description="Power measured/calculated (Watts). Range: 0–300 W.",
    )
    temperature_c: Optional[float] = Field(
        default=None,
        ge=TEMPERATURE_MIN,
        le=TEMPERATURE_MAX,
        description="Temperature measured by DS18B20 (Celsius). Range: -20–150 °C, or null if sensor disconnected.",
    )
    energy_wh: float = Field(
        ...,
        ge=ENERGY_MIN,
        description="Cumulative energy consumed since last reset (Watt-hours).",
    )

    # ── Optional status ───────────────────────────────────────────────────────
    status: Optional[str] = Field(
        default="normal",
        max_length=32,
        description="Operating status reported by the device. Default: 'normal'.",
    )

    # ── Source & numeric validators ───────────────────────────────────────────
    @field_validator("source", mode="before")
    @classmethod
    def normalise_source(cls, v: object) -> object:
        """Accept case-insensitive 'hardware' or 'simulator'."""
        if isinstance(v, str):
            return v.strip().lower()
        return v

    @field_validator("voltage_v", "current_a", "power_w", "temperature_c", "energy_wh")
    @classmethod
    def values_must_be_finite(cls, v: Optional[float]) -> Optional[float]:
        """Reject NaN or Inf values while preserving None for optional sensors."""
        if v is not None and not math.isfinite(v):
            raise ValueError("Measurement must be a finite number.")
        return v

    # ── Timestamp validator ───────────────────────────────────────────────────
    @field_validator("timestamp")
    @classmethod
    def timestamp_must_be_utc(cls, v: datetime) -> datetime:
        """Ensure the timestamp is timezone-aware and normalized to UTC."""
        if v.tzinfo is None:
            return v.replace(tzinfo=timezone.utc)
        return v.astimezone(timezone.utc)

    model_config = {
        "json_schema_extra": {
            "example": {
                "timestamp": "2026-10-07T15:30:00Z",
                "device_id": "ESP32_001",
                "equipment_id": "MOTOR_001",
                "voltage_v": 12.1,
                "current_a": 1.5,
                "power_w": 18.15,
                "temperature_c": 35.2,
                "energy_wh": 0.025,
                "status": "normal",
            }
        }
    }


# ---------------------------------------------------------------------------
# Response model — used for GET /api/telemetry and GET /api/telemetry/latest
# ---------------------------------------------------------------------------
class TelemetryResponse(BaseModel):
    """Shape of a telemetry record returned by the API.

    Includes all fields from TelemetryCreate plus the server-assigned ID
    and the server-side received_at timestamp.
    """

    id: int
    timestamp: datetime
    device_id: str
    equipment_id: str
    source: str
    voltage_v: float
    current_a: float
    power_w: float
    temperature_c: Optional[float]
    energy_wh: float
    status: str
    received_at: datetime

    # orm_mode (now called from_attributes in Pydantic v2) allows FastAPI to
    # create this model directly from a SQLAlchemy ORM object.
    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# POST response — returned after a successful telemetry submission
# ---------------------------------------------------------------------------
class TelemetrySubmitResponse(BaseModel):
    """Returned by POST /api/telemetry on success."""

    message: str
    telemetry_id: int
    equipment_id: str
    source: str = "simulator"
    alerts_generated: int = Field(
        default=0,
        description="Number of threshold alerts raised for this reading.",
    )
    data_quality: Optional[dict[str, Any]] = Field(
        default=None,
        description="Structured output from the Sensor Data Quality Engine.",
    )
