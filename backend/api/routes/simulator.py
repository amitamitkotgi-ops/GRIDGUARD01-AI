"""
backend/api/routes/simulator.py
================================
Simulator lifecycle and configuration endpoints (mounted under /api/v1 and /api).
"""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.api.schemas.simulator_schema import (
    SimulatorActionResponse,
    SimulatorConfigRequest,
    SimulatorStatusResponse,
)
from backend.database.database import get_db
from backend.services.simulator_service import SimulatorControlError, simulator_manager

router = APIRouter(tags=["Simulator"])


@router.get("/simulator/status", response_model=SimulatorStatusResponse)
def get_simulator_status() -> SimulatorStatusResponse:
    return SimulatorStatusResponse(**simulator_manager.get_status())


@router.post("/simulator/start", response_model=SimulatorActionResponse)
def start_simulator(
    payload: Optional[SimulatorConfigRequest] = None,
    db: Session = Depends(get_db),
) -> SimulatorActionResponse:
    try:
        st = simulator_manager.start(payload, db=db)
        return SimulatorActionResponse(
            message="Simulator started.",
            status=SimulatorStatusResponse(**st),
        )
    except SimulatorControlError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail)


@router.post("/simulator/stop", response_model=SimulatorActionResponse)
def stop_simulator() -> SimulatorActionResponse:
    try:
        st = simulator_manager.stop()
        return SimulatorActionResponse(
            message="Simulator stopped.",
            status=SimulatorStatusResponse(**st),
        )
    except SimulatorControlError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail)


@router.post("/simulator/pause", response_model=SimulatorActionResponse)
def pause_simulator() -> SimulatorActionResponse:
    try:
        st = simulator_manager.pause()
        return SimulatorActionResponse(
            message="Simulator paused.",
            status=SimulatorStatusResponse(**st),
        )
    except SimulatorControlError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail)


@router.post("/simulator/resume", response_model=SimulatorActionResponse)
def resume_simulator() -> SimulatorActionResponse:
    try:
        st = simulator_manager.resume()
        return SimulatorActionResponse(
            message="Simulator resumed.",
            status=SimulatorStatusResponse(**st),
        )
    except SimulatorControlError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail)


@router.post("/simulator/reset", response_model=SimulatorActionResponse)
def reset_simulator() -> SimulatorActionResponse:
    st = simulator_manager.reset()
    return SimulatorActionResponse(
        message="Simulator reset.",
        status=SimulatorStatusResponse(**st),
    )


@router.put("/simulator/config", response_model=SimulatorActionResponse)
@router.post("/simulator/config", response_model=SimulatorActionResponse)
def configure_simulator(payload: SimulatorConfigRequest) -> SimulatorActionResponse:
    st = simulator_manager.configure(payload)
    return SimulatorActionResponse(
        message="Simulator configuration updated.",
        status=SimulatorStatusResponse(**st),
    )
