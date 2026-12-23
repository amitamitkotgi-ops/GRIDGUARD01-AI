"""
backend/api/schemas/simulator_schema.py
=========================================
Pydantic schemas for simulator configuration, lifecycle control, and status.
"""

from __future__ import annotations

import math
from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field, field_validator

from simulator.scenarios import ALL_SCENARIOS


class SimulatorConfigRequest(BaseModel):
    """Configuration payload for starting or updating the simulator."""

    scenario: str = Field(default="NORMAL")
    seed: Optional[int] = Field(default=None)
    equipment_id: str = Field(default="MOTOR_001", min_length=2, max_length=64)
    device_id: str = Field(default="ESP32_001", min_length=1, max_length=64)
    interval_seconds: float = Field(default=5.0, ge=0.5, le=3600.0)
    voltage_baseline: Optional[float] = Field(default=None, ge=0.0, le=1000.0)
    current_baseline: Optional[float] = Field(default=None, ge=0.0, le=1000.0)
    temperature_baseline: Optional[float] = Field(default=None, ge=-50.0, le=250.0)
    noise_scale: float = Field(default=1.0, ge=0.0, le=10.0)

    @field_validator("scenario", mode="before")
    @classmethod
    def validate_scenario(cls, v: object) -> str:
        if not isinstance(v, str):
            raise ValueError("scenario must be a string.")
        upper = v.strip().upper()
        if upper not in ALL_SCENARIOS:
            raise ValueError(f"Unknown scenario {v!r}. Valid: {list(ALL_SCENARIOS.keys())}")
        return upper

    @field_validator(
        "interval_seconds",
        "voltage_baseline",
        "current_baseline",
        "temperature_baseline",
        "noise_scale",
    )
    @classmethod
    def check_finite(cls, v: Optional[float]) -> Optional[float]:
        if v is not None and not math.isfinite(v):
            raise ValueError("Numeric value must be finite.")
        return v


class SimulatorStatusResponse(BaseModel):
    """Current simulator runtime state and configuration."""

    state: str
    session_id: str
    scenario: str
    seed: Optional[int] = None
    equipment_id: str
    device_id: str
    interval_seconds: float
    noise_scale: float
    voltage_baseline: Optional[float] = None
    current_baseline: Optional[float] = None
    temperature_baseline: Optional[float] = None
    sample_count: int
    step: int
    cumulative_energy_wh: float
    started_at: Optional[datetime] = None
    stopped_at: Optional[datetime] = None
    last_error: Optional[str] = None
    last_reading: Optional[dict[str, Any]] = None


class SimulatorActionResponse(BaseModel):
    """Response returned by simulator lifecycle endpoints."""

    message: str
    status: SimulatorStatusResponse
