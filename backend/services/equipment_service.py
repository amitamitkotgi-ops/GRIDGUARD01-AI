"""
backend/services/equipment_service.py
=======================================
WHAT:  Business logic for registering, querying, validating, and updating
       DC industrial equipment records.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.api.schemas.equipment_schema import (
    EQUIPMENT_ID_PATTERN,
    EquipmentCreate,
    EquipmentUpdate,
)
from backend.database.models import Equipment
from backend.utils.logger import get_logger

logger = get_logger(__name__)


class EquipmentServiceError(Exception):
    """Domain error raised by equipment service operations."""

    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def validate_equipment_id_format(equipment_id: str) -> str:
    """Validate equipment_id format and return stripped string."""
    cleaned = equipment_id.strip() if equipment_id else ""
    if not EQUIPMENT_ID_PATTERN.match(cleaned):
        raise EquipmentServiceError(
            422,
            f"Invalid equipment_id {equipment_id!r}. Must be 2–64 chars (letters, digits, '-', '_').",
        )
    return cleaned


def get_all_equipment(db: Session) -> list[Equipment]:
    """Return all equipment rows ordered by creation date."""
    return db.query(Equipment).order_by(Equipment.created_at).all()


def list_equipment(
    db: Session,
    status: Optional[str] = None,
    equipment_type: Optional[str] = None,
    limit: int = 100,
    offset: int = 0,
) -> tuple[list[Equipment], int]:
    """Return filtered, paginated equipment list and total matching count."""
    query = db.query(Equipment)

    if status:
        query = query.filter(func.upper(Equipment.status) == status.strip().upper())
    if equipment_type:
        query = query.filter(func.upper(Equipment.equipment_type) == equipment_type.strip().upper())

    total = query.count()
    items = query.order_by(Equipment.created_at).offset(offset).limit(limit).all()
    return items, total


def get_equipment_by_id(db: Session, equipment_id: str) -> Equipment | None:
    """Return a single Equipment row by its string equipment_id."""
    return db.query(Equipment).filter_by(equipment_id=equipment_id).first()


def equipment_exists(db: Session, equipment_id: str) -> bool:
    """Return True if an equipment record with this ID exists."""
    return db.query(Equipment).filter_by(equipment_id=equipment_id).first() is not None


def register_equipment(db: Session, payload: EquipmentCreate) -> Equipment:
    """Register a new equipment record, rejecting duplicate IDs with 409."""
    if equipment_exists(db, payload.equipment_id):
        raise EquipmentServiceError(
            409, f"Equipment '{payload.equipment_id}' already exists."
        )

    now = datetime.now(timezone.utc)
    equipment = Equipment(
        equipment_id=payload.equipment_id,
        name=payload.name,
        device_id=payload.device_id,
        equipment_type=payload.equipment_type,
        description=payload.description,
        manufacturer=payload.manufacturer,
        model_number=payload.model_number,
        rated_voltage=payload.rated_voltage,
        rated_current_a=payload.rated_current_a,
        rated_power_w=payload.rated_power_w,
        min_voltage_v=payload.min_voltage_v,
        max_voltage_v=payload.max_voltage_v,
        max_current_a=payload.max_current_a,
        max_temperature_c=payload.max_temperature_c,
        location=payload.location,
        installation_date=payload.installation_date,
        status=payload.status,
        created_at=now,
        updated_at=now,
    )
    try:
        db.add(equipment)
        db.commit()
        db.refresh(equipment)
        logger.info("Registered equipment: %s (%s)", equipment.equipment_id, equipment.equipment_type)
        return equipment
    except Exception as exc:
        db.rollback()
        logger.error("Failed to register equipment %s: %s", payload.equipment_id, exc)
        raise EquipmentServiceError(500, "Failed to register equipment.")


def update_equipment(
    db: Session,
    equipment_id: str,
    payload: EquipmentUpdate,
) -> Equipment:
    """Update permitted fields on an existing equipment record."""
    cleaned_id = validate_equipment_id_format(equipment_id)
    equipment = get_equipment_by_id(db, cleaned_id)
    if equipment is None:
        raise EquipmentServiceError(404, f"Equipment '{cleaned_id}' not found.")

    updates = payload.model_dump(exclude_unset=True)

    # Validate merged voltage limits before applying
    new_min_v = updates.get("min_voltage_v", equipment.min_voltage_v)
    new_max_v = updates.get("max_voltage_v", equipment.max_voltage_v)
    if new_min_v is not None and new_max_v is not None and new_min_v > new_max_v:
        raise EquipmentServiceError(422, "min_voltage_v cannot exceed max_voltage_v.")

    for field, value in updates.items():
        setattr(equipment, field, value)

    equipment.updated_at = datetime.now(timezone.utc)

    try:
        db.commit()
        db.refresh(equipment)
        logger.info("Updated equipment: %s (fields=%s)", equipment.equipment_id, list(updates.keys()))
        return equipment
    except Exception as exc:
        db.rollback()
        logger.error("Failed to update equipment %s: %s", cleaned_id, exc)
        raise EquipmentServiceError(500, "Failed to update equipment.")
