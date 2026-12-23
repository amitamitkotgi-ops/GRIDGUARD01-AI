"""
backend/api/routes/equipment.py
================================
WHAT:  Equipment registry endpoints (mounted under /api/v1 and /api).

       GET   /equipment                  — list equipment (filter + pagination)
       GET   /equipment/{equipment_id}   — get one equipment record
       POST  /equipment                  — register new equipment
       PATCH /equipment/{equipment_id}   — update existing equipment
"""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from backend.api.schemas.equipment_schema import (
    EquipmentCreate,
    EquipmentListResponse,
    EquipmentResponse,
    EquipmentUpdate,
)
from backend.database.database import get_db
from backend.services.equipment_service import (
    EquipmentServiceError,
    get_equipment_by_id,
    list_equipment,
    register_equipment,
    update_equipment,
    validate_equipment_id_format,
)
from backend.utils.logger import get_logger

logger = get_logger(__name__)

router = APIRouter(tags=["Equipment"])


@router.get(
    "/equipment",
    response_model=EquipmentListResponse,
    summary="List equipment",
    description="Returns monitored equipment records with optional filtering and pagination.",
)
def get_equipment_list(
    status_filter: Optional[str] = Query(
        default=None,
        alias="status",
        description="Filter by administrative status: ACTIVE, INACTIVE, MAINTENANCE.",
    ),
    equipment_type: Optional[str] = Query(
        default=None,
        description="Filter by equipment type (e.g. DC_MOTOR).",
    ),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> EquipmentListResponse:
    items, total = list_equipment(
        db,
        status=status_filter,
        equipment_type=equipment_type,
        limit=limit,
        offset=offset,
    )
    return EquipmentListResponse(total=total, equipment=items)


@router.get(
    "/equipment/{equipment_id}",
    response_model=EquipmentResponse,
    summary="Get equipment by ID",
)
def get_equipment(
    equipment_id: str,
    db: Session = Depends(get_db),
) -> EquipmentResponse:
    try:
        cleaned_id = validate_equipment_id_format(equipment_id)
    except EquipmentServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail)

    equipment = get_equipment_by_id(db, cleaned_id)
    if equipment is None:
        logger.warning("Equipment not found: %r", cleaned_id)
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Equipment '{cleaned_id}' not found.",
        )
    return equipment


@router.post(
    "/equipment",
    response_model=EquipmentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register new equipment",
)
def create_equipment(
    payload: EquipmentCreate,
    db: Session = Depends(get_db),
) -> EquipmentResponse:
    try:
        return register_equipment(db, payload)
    except EquipmentServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail)


@router.patch(
    "/equipment/{equipment_id}",
    response_model=EquipmentResponse,
    summary="Update equipment",
)
def patch_equipment(
    equipment_id: str,
    payload: EquipmentUpdate,
    db: Session = Depends(get_db),
) -> EquipmentResponse:
    try:
        return update_equipment(db, equipment_id, payload)
    except EquipmentServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail)
