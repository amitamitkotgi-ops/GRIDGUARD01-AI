"""
backend/api/schemas/equipment_schema.py
=========================================
WHAT:  Pydantic models for equipment registration, updates, and API responses.
"""

from __future__ import annotations

import math
import re
from datetime import datetime, timezone
from typing import Literal, Optional

from pydantic import AliasChoices, BaseModel, Field, field_validator, model_validator

EQUIPMENT_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{2,64}$")
VALID_EQUIPMENT_STATUSES = ("ACTIVE", "INACTIVE", "MAINTENANCE")


def _check_finite(v: Optional[float]) -> Optional[float]:
    if v is not None and not math.isfinite(v):
        raise ValueError("Value must be a finite number.")
    return v


def _normalise_status(v: object) -> object:
    if isinstance(v, str):
        upper = v.strip().upper()
        if upper in VALID_EQUIPMENT_STATUSES:
            return upper
    return v


class EquipmentCreate(BaseModel):
    """Payload for POST /equipment."""

    equipment_id: str = Field(..., min_length=2, max_length=64)
    name: str = Field(
        ...,
        min_length=1,
        max_length=128,
        validation_alias=AliasChoices("name", "equipment_name"),
    )
    device_id: Optional[str] = Field(default=None, max_length=64)
    equipment_type: str = Field(default="DC_MOTOR", min_length=1, max_length=64)
    description: Optional[str] = Field(default=None, max_length=1000)
    manufacturer: Optional[str] = Field(default=None, max_length=128)
    model_number: Optional[str] = Field(default=None, max_length=128)

    rated_voltage: float = Field(
        default=12.0,
        gt=0.0,
        le=1000.0,
        validation_alias=AliasChoices("rated_voltage", "rated_voltage_v"),
    )
    rated_current_a: Optional[float] = Field(default=None, ge=0.0, le=1000.0)
    rated_power_w: Optional[float] = Field(default=None, ge=0.0, le=100000.0)

    min_voltage_v: Optional[float] = Field(default=None, ge=0.0, le=1000.0)
    max_voltage_v: Optional[float] = Field(default=None, ge=0.0, le=1000.0)
    max_current_a: Optional[float] = Field(default=None, ge=0.0, le=1000.0)
    max_temperature_c: Optional[float] = Field(default=None, ge=-50.0, le=250.0)

    location: Optional[str] = Field(default=None, max_length=128)
    installation_date: Optional[datetime] = None
    status: Literal["ACTIVE", "INACTIVE", "MAINTENANCE"] = "ACTIVE"

    @field_validator("equipment_id")
    @classmethod
    def validate_equipment_id(cls, v: str) -> str:
        cleaned = v.strip()
        if not EQUIPMENT_ID_PATTERN.match(cleaned):
            raise ValueError(
                "equipment_id must be 2–64 characters using letters, digits, '-' or '_'."
            )
        return cleaned

    @field_validator("status", mode="before")
    @classmethod
    def normalise_status(cls, v: object) -> object:
        return _normalise_status(v)

    @field_validator(
        "rated_voltage",
        "rated_current_a",
        "rated_power_w",
        "min_voltage_v",
        "max_voltage_v",
        "max_current_a",
        "max_temperature_c",
    )
    @classmethod
    def finite_numbers(cls, v: Optional[float]) -> Optional[float]:
        return _check_finite(v)

    @field_validator("installation_date")
    @classmethod
    def utc_installation_date(cls, v: Optional[datetime]) -> Optional[datetime]:
        if v is None:
            return None
        if v.tzinfo is None:
            return v.replace(tzinfo=timezone.utc)
        return v.astimezone(timezone.utc)

    @model_validator(mode="after")
    def validate_voltage_bounds(self) -> "EquipmentCreate":
        if (
            self.min_voltage_v is not None
            and self.max_voltage_v is not None
            and self.min_voltage_v > self.max_voltage_v
        ):
            raise ValueError("min_voltage_v cannot exceed max_voltage_v.")
        return self


class EquipmentUpdate(BaseModel):
    """Payload for PATCH /equipment/{equipment_id}."""

    name: Optional[str] = Field(
        default=None,
        min_length=1,
        max_length=128,
        validation_alias=AliasChoices("name", "equipment_name"),
    )
    device_id: Optional[str] = Field(default=None, max_length=64)
    equipment_type: Optional[str] = Field(default=None, min_length=1, max_length=64)
    description: Optional[str] = Field(default=None, max_length=1000)
    manufacturer: Optional[str] = Field(default=None, max_length=128)
    model_number: Optional[str] = Field(default=None, max_length=128)

    rated_voltage: Optional[float] = Field(
        default=None,
        gt=0.0,
        le=1000.0,
        validation_alias=AliasChoices("rated_voltage", "rated_voltage_v"),
    )
    rated_current_a: Optional[float] = Field(default=None, ge=0.0, le=1000.0)
    rated_power_w: Optional[float] = Field(default=None, ge=0.0, le=100000.0)

    min_voltage_v: Optional[float] = Field(default=None, ge=0.0, le=1000.0)
    max_voltage_v: Optional[float] = Field(default=None, ge=0.0, le=1000.0)
    max_current_a: Optional[float] = Field(default=None, ge=0.0, le=1000.0)
    max_temperature_c: Optional[float] = Field(default=None, ge=-50.0, le=250.0)

    location: Optional[str] = Field(default=None, max_length=128)
    installation_date: Optional[datetime] = None
    status: Optional[Literal["ACTIVE", "INACTIVE", "MAINTENANCE"]] = None

    @field_validator("status", mode="before")
    @classmethod
    def normalise_status(cls, v: object) -> object:
        if v is None:
            return None
        return _normalise_status(v)

    @field_validator(
        "rated_voltage",
        "rated_current_a",
        "rated_power_w",
        "min_voltage_v",
        "max_voltage_v",
        "max_current_a",
        "max_temperature_c",
    )
    @classmethod
    def finite_numbers(cls, v: Optional[float]) -> Optional[float]:
        return _check_finite(v)

    @field_validator("installation_date")
    @classmethod
    def utc_installation_date(cls, v: Optional[datetime]) -> Optional[datetime]:
        if v is None:
            return None
        if v.tzinfo is None:
            return v.replace(tzinfo=timezone.utc)
        return v.astimezone(timezone.utc)

    @model_validator(mode="after")
    def validate_voltage_bounds(self) -> "EquipmentUpdate":
        if (
            self.min_voltage_v is not None
            and self.max_voltage_v is not None
            and self.min_voltage_v > self.max_voltage_v
        ):
            raise ValueError("min_voltage_v cannot exceed max_voltage_v.")
        return self


class EquipmentResponse(BaseModel):
    """Shape of an equipment record returned by the API."""

    id: int
    equipment_id: str
    name: str
    device_id: Optional[str] = None
    equipment_type: str
    description: Optional[str] = None
    manufacturer: Optional[str] = None
    model_number: Optional[str] = None
    rated_voltage: float
    rated_current_a: Optional[float] = None
    rated_power_w: Optional[float] = None
    min_voltage_v: Optional[float] = None
    max_voltage_v: Optional[float] = None
    max_current_a: Optional[float] = None
    max_temperature_c: Optional[float] = None
    location: Optional[str] = None
    installation_date: Optional[datetime] = None
    status: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class EquipmentListResponse(BaseModel):
    """Wrapper for a list of equipment records."""

    total: int = Field(description="Total number of matching equipment records.")
    equipment: list[EquipmentResponse]
