"""
backend/api/routes/telemetry.py
=================================
WHAT:  Telemetry ingestion and retrieval endpoints.

       POST /api/telemetry          — receive one telemetry reading
       GET  /api/telemetry/latest   — return the most recent reading
       GET  /api/telemetry          — query historical readings (with filters)

WHY:   This is the core data pipeline endpoint.  Every telemetry message
       from the ESP32 (or simulator) flows through POST /api/telemetry.

HOW:
       POST /api/telemetry:
           1. Pydantic validates the request body (TelemetryCreate).
           2. equipment_id is checked against the database.
           3. data_processor prepares the record dict.
           4. The Telemetry ORM object is created and saved.
           5. (Phases 6–9 will add alert/AI processing here.)
           6. TelemetrySubmitResponse is returned.

       GET /api/telemetry:
           Supports query parameters:
               equipment_id  — filter by equipment
               limit         — max records to return (default 100, max 1000)
               start_time    — ISO 8601 UTC lower bound
               end_time      — ISO 8601 UTC upper bound
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional

from fastapi import Request, APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from backend.database.database import get_db
from backend.database.models import Telemetry
from backend.api.schemas.telemetry_schema import (
    TelemetryCreate,
    TelemetryResponse,
    TelemetrySubmitResponse,
)
from backend.services.data_processor import prepare_telemetry_record
from backend.services.data_quality import evaluate_telemetry_quality
from backend.services.equipment_service import equipment_exists
from backend.services.alert_engine import check_and_create_alerts
from backend.services.anomaly_service import run_anomaly_detection
from backend.services.prediction_service import run_health_assessment
from backend.api.routes.websocket import broadcast_telemetry
from backend.utils.logger import get_logger

logger = get_logger(__name__)

router = APIRouter(tags=["Telemetry"])


# ---------------------------------------------------------------------------
# POST /api/telemetry
# ---------------------------------------------------------------------------
@router.post(
    "/telemetry",
    response_model=TelemetrySubmitResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Submit telemetry",
    description=(
        "Receive a single telemetry reading from an ESP32 device or the simulator. "
        "Validates the payload, stores it in the database, and runs alert checks."
    ),
)
async def submit_telemetry(
    request: Request,
    payload: TelemetryCreate,
    db: Session = Depends(get_db),
) -> TelemetrySubmitResponse:
    """Store one telemetry reading and run processing pipeline.

    Args:
        payload: Validated TelemetryCreate from the request body.
        db:      Database session (injected by FastAPI).

    Returns:
        TelemetrySubmitResponse with the new record ID and alert count.

    Raises:
        422 Unprocessable Entity — Pydantic validation failure (auto).
        404 Not Found            — equipment_id does not exist in the database.
        500 Internal Server Error — unexpected database error.
    """
    # ── Step 1: Verify the equipment exists ───────────────────────────────────
    if (request.state.role == "device") != (payload.source == "hardware"):
        raise HTTPException(403, "Source forbidden")
    if not equipment_exists(db, payload.equipment_id):
        logger.warning(
            "Telemetry rejected — unknown equipment_id: %r", payload.equipment_id
        )
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=(
                f"Equipment '{payload.equipment_id}' not found. "
                "Register the equipment first or check the equipment_id."
            ),
        )

    # ── Step 2: Prepare record & evaluate data quality ────────────────────────
    record_data = prepare_telemetry_record(payload)
    quality = evaluate_telemetry_quality(record_data, db=db)

    if quality.quality_flags:
        logger.warning(
            "Telemetry data quality [%s] score=%.1f flags=%s",
            quality.quality_status,
            quality.quality_score,
            quality.quality_flags,
        )

    # ── Step 3: Insert into database ──────────────────────────────────────────
    try:
        telemetry_row = Telemetry(**record_data)
        db.add(telemetry_row)
        db.commit()
        db.refresh(telemetry_row)
    except Exception as exc:
        db.rollback()
        logger.error("Database error saving telemetry: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to save telemetry. Please try again.",
        )

    temp_str = f"{telemetry_row.temperature_c:.1f}°C" if telemetry_row.temperature_c is not None else "null"
    logger.info(
        "Telemetry saved | id=%d equipment=%s source=%s V=%.2f A=%.2f W=%.2f T=%s",
        telemetry_row.id,
        telemetry_row.equipment_id,
        telemetry_row.source,
        telemetry_row.voltage_v,
        telemetry_row.current_a,
        telemetry_row.power_w,
        temp_str,
    )

    # ── Step 4: Run threshold alert checks ───────────────────────────────────
    alerts_generated = check_and_create_alerts(db, telemetry_row)

    # ── Step 5 & 6: Run AI predictions only when data quality is not INVALID ─
    if quality.quality_status != "INVALID":
        run_anomaly_detection(db, telemetry_row)
        run_health_assessment(
            db,
            telemetry_row.equipment_id,
            telemetry_row.id,
            source=telemetry_row.source,
        )
    else:
        logger.warning(
            "Skipping AI predictions for telemetry id=%d due to INVALID data quality: %s",
            telemetry_row.id,
            quality.quality_flags,
        )

    # ── Step 7: Broadcast to WebSocket clients (if any connected) ────────────
    await broadcast_telemetry({
        "id":            telemetry_row.id,
        "device_id":     telemetry_row.device_id,
        "equipment_id":  telemetry_row.equipment_id,
        "source":        telemetry_row.source,
        "timestamp":     telemetry_row.timestamp.isoformat(),
        "voltage_v":     telemetry_row.voltage_v,
        "current_a":     telemetry_row.current_a,
        "power_w":       telemetry_row.power_w,
        "temperature_c": telemetry_row.temperature_c,
        "energy_wh":     telemetry_row.energy_wh,
        "status":        telemetry_row.status,
        "alerts":        alerts_generated,
        "data_quality":  quality.to_dict(),
    })

    return TelemetrySubmitResponse(
        message="Telemetry received and stored successfully.",
        telemetry_id=telemetry_row.id,
        equipment_id=telemetry_row.equipment_id,
        source=telemetry_row.source,
        alerts_generated=alerts_generated,
        data_quality=quality.to_dict(),
    )


# ---------------------------------------------------------------------------
# GET /api/telemetry/latest
# ---------------------------------------------------------------------------
@router.get(
    "/telemetry/latest",
    response_model=TelemetryResponse,
    summary="Get latest telemetry",
    description="Returns the single most recent telemetry record. "
                "Optionally filter by equipment_id.",
)
def get_latest_telemetry(
    equipment_id: Optional[str] = Query(
        default=None,
        description="Filter by equipment ID (e.g. MOTOR_001).",
    ),
    source: Optional[Literal["hardware", "simulator"]] = Query(
        default=None,
        description="Filter by telemetry source: 'hardware' or 'simulator'.",
    ),
    db: Session = Depends(get_db),
) -> TelemetryResponse:
    """Return the most recent telemetry row.

    Args:
        equipment_id: Optional filter.
        source:       Optional source filter.
        db:           Database session.

    Returns:
        The most recent TelemetryResponse.

    Raises:
        404 if no telemetry records exist yet.
    """
    query = db.query(Telemetry)
    if equipment_id:
        query = query.filter(Telemetry.equipment_id == equipment_id)
    if source:
        query = query.filter(Telemetry.source == source)

    row = query.order_by(Telemetry.timestamp.desc()).first()

    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No telemetry records found. Start the simulator or submit a reading.",
        )
    return row


# ---------------------------------------------------------------------------
# GET /api/telemetry
# ---------------------------------------------------------------------------
@router.get(
    "/telemetry",
    response_model=list[TelemetryResponse],
    summary="Query telemetry history",
    description=(
        "Returns a list of telemetry records. "
        "Supports filtering by equipment_id, time range, and result limit."
    ),
)
def get_telemetry(
    equipment_id: Optional[str] = Query(
        default=None,
        description="Filter by equipment ID.",
    ),
    source: Optional[Literal["hardware", "simulator"]] = Query(
        default=None,
        description="Filter by telemetry source: 'hardware' or 'simulator'.",
    ),
    offset: int = Query(0, ge=0),
    limit: int = Query(
        default=100,
        ge=1,
        le=1000,
        description="Maximum number of records to return (1–1000). Default: 100.",
    ),
    start_time: Optional[datetime] = Query(
        default=None,
        description="Return records at or after this UTC timestamp (ISO 8601).",
    ),
    end_time: Optional[datetime] = Query(
        default=None,
        description="Return records at or before this UTC timestamp (ISO 8601).",
    ),
    db: Session = Depends(get_db),
) -> list[TelemetryResponse]:
    """Return a filtered list of telemetry records.

    Records are returned newest-first (descending timestamp).

    Args:
        equipment_id: Optional equipment filter.
        source:       Optional source filter ('hardware' or 'simulator').
        limit:        Max records to return.
        start_time:   Optional lower time bound.
        end_time:     Optional upper time bound.
        db:           Database session.

    Returns:
        List of TelemetryResponse objects (may be empty).
    """
    query = db.query(Telemetry)

    if equipment_id:
        query = query.filter(Telemetry.equipment_id == equipment_id)
    if source:
        query = query.filter(Telemetry.source == source)
    if start_time:
        query = query.filter(Telemetry.timestamp >= start_time)
    if end_time:
        query = query.filter(Telemetry.timestamp <= end_time)

    rows = query.order_by(Telemetry.timestamp.desc(), Telemetry.id.desc()).offset(offset).limit(limit).all()
    return rows
