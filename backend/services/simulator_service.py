"""
backend/services/simulator_service.py
======================================
Thread-safe in-process simulator lifecycle manager.

Supports:
  - start / stop / pause / resume / reset / configure / status
  - Duplicate worker prevention via threading.Lock
  - Deterministic seeded generation via SimulatorEngine
  - Explicit source="simulator" ingestion (never mixed with hardware)
"""

from __future__ import annotations

import asyncio
import threading
import uuid
from datetime import datetime, timezone
from typing import Any, Callable, Optional

from sqlalchemy.orm import Session

from backend.api.routes.websocket import broadcast_telemetry
from backend.api.schemas.simulator_schema import SimulatorConfigRequest
from backend.api.schemas.telemetry_schema import TelemetryCreate
from backend.database.database import SessionLocal
from backend.database.models import Telemetry
from backend.services.alert_engine import check_and_create_alerts
from backend.services.anomaly_service import run_anomaly_detection
from backend.services.data_processor import prepare_telemetry_record
from backend.services.data_quality import evaluate_telemetry_quality
from backend.services.equipment_service import equipment_exists
from backend.services.prediction_service import run_health_assessment
from backend.utils.logger import get_logger
from simulator.sensor_simulator import SimulatorConfig, SimulatorEngine

logger = get_logger(__name__)


class SimulatorControlError(Exception):
    """Raised on invalid simulator state transitions or configuration errors."""

    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def _ingest_reading_to_db(
    reading: dict[str, Any],
    session_factory: Callable[[], Session] = SessionLocal,
    event_loop: Optional[asyncio.AbstractEventLoop] = None,
) -> None:
    """Persist one simulator reading through the standard validation & quality pipeline."""
    payload = TelemetryCreate(**reading)
    db = session_factory()
    try:
        if not equipment_exists(db, payload.equipment_id):
            raise SimulatorControlError(
                404, f"Equipment '{payload.equipment_id}' not found."
            )
        record_data = prepare_telemetry_record(payload)
        quality = evaluate_telemetry_quality(record_data, db=db)

        row = Telemetry(**record_data)
        db.add(row)
        db.commit()
        db.refresh(row)

        alerts_generated = check_and_create_alerts(db, row)
        if quality.quality_status != "INVALID":
            run_anomaly_detection(db, row)
            run_health_assessment(db, row.equipment_id, row.id, source=row.source)

        ws_payload = {
            "id":            row.id,
            "device_id":     row.device_id,
            "equipment_id":  row.equipment_id,
            "source":        row.source,
            "timestamp":     row.timestamp.isoformat(),
            "voltage_v":     row.voltage_v,
            "current_a":     row.current_a,
            "power_w":       row.power_w,
            "temperature_c": row.temperature_c,
            "energy_wh":     row.energy_wh,
            "status":        row.status,
            "alerts":        alerts_generated,
            "data_quality":  quality.to_dict(),
        }
        if event_loop is not None and event_loop.is_running():
            asyncio.run_coroutine_threadsafe(broadcast_telemetry(ws_payload), event_loop)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


class SimulatorManager:
    """Manages a single background simulator worker with deterministic state."""

    def __init__(self, session_factory: Callable[[], Session] = SessionLocal) -> None:
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._worker: Optional[threading.Thread] = None
        self._session_factory = session_factory
        self._event_loop: Optional[asyncio.AbstractEventLoop] = None

        self._config = SimulatorConfig()
        self._engine = SimulatorEngine(self._config)
        self._state = "STOPPED"  # STOPPED | RUNNING | PAUSED
        self._started_at: Optional[datetime] = None
        self._stopped_at: Optional[datetime] = None
        self._last_error: Optional[str] = None
        self._last_reading: Optional[dict[str, Any]] = None

    def _to_engine_config(self, req: SimulatorConfigRequest) -> SimulatorConfig:
        return SimulatorConfig(
            scenario=req.scenario,
            seed=req.seed,
            equipment_id=req.equipment_id,
            device_id=req.device_id,
            interval_seconds=req.interval_seconds,
            voltage_baseline=req.voltage_baseline,
            current_baseline=req.current_baseline,
            temperature_baseline=req.temperature_baseline,
            noise_scale=req.noise_scale,
        )

    def configure(self, req: SimulatorConfigRequest) -> dict[str, Any]:
        with self._lock:
            new_cfg = self._to_engine_config(req)
            self._config = new_cfg
            self._engine.reset(new_cfg)
            self._last_error = None
            logger.info(
                "Simulator configured | session=%s equipment=%s scenario=%s seed=%s interval=%.1fs",
                self._engine.session_id,
                new_cfg.equipment_id,
                new_cfg.scenario,
                new_cfg.seed,
                new_cfg.interval_seconds,
            )
            return self._status_dict_unlocked()

    def start(
        self,
        req: Optional[SimulatorConfigRequest] = None,
        db: Optional[Session] = None,
        spawn_worker: bool = True,
    ) -> dict[str, Any]:
        with self._lock:
            if self._state in ("RUNNING", "PAUSED") or (self._worker and self._worker.is_alive()):
                raise SimulatorControlError(
                    409,
                    f"Simulator is already {self._state}. Stop it before starting a new worker.",
                )

            if req is not None:
                self._config = self._to_engine_config(req)

            if db is not None and not equipment_exists(db, self._config.equipment_id):
                raise SimulatorControlError(
                    404,
                    f"Equipment '{self._config.equipment_id}' not found. Register it first.",
                )

            self._engine = SimulatorEngine(self._config)
            self._engine.session_id = f"sim-{uuid.uuid4().hex[:8]}"
            self._stop_event.clear()
            self._state = "RUNNING"
            self._started_at = datetime.now(timezone.utc)
            self._stopped_at = None
            self._last_error = None
            self._last_reading = None

            logger.info(
                "Simulator started | session=%s equipment=%s scenario=%s seed=%s",
                self._engine.session_id,
                self._config.equipment_id,
                self._config.scenario,
                self._config.seed,
            )

            if spawn_worker:
                self._worker = threading.Thread(
                    target=self._run_loop,
                    name=f"gridguard-sim-{self._engine.session_id}",
                    daemon=True,
                )
                self._worker.start()

            return self._status_dict_unlocked()

    def set_event_loop(self, loop: Optional[asyncio.AbstractEventLoop]) -> None:
        """Store the FastAPI asyncio event loop for thread-safe WebSocket broadcasts."""
        self._event_loop = loop

    def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            with self._lock:
                state = self._state
                interval = self._config.interval_seconds

            if state == "RUNNING":
                try:
                    reading = self.step_once()
                    _ingest_reading_to_db(reading, self._session_factory, self._event_loop)
                except Exception as exc:
                    with self._lock:
                        self._last_error = "Simulator processing failed"
                    logger.error(
                        "Simulator error | session=%s error=%s",
                        self._engine.session_id,
                        exc,
                    )

            self._stop_event.wait(timeout=interval)

    def step_once(self) -> dict[str, Any]:
        """Generate one deterministic reading under the lock (useful for worker & tests)."""
        with self._lock:
            reading = self._engine.next_reading()
            self._last_reading = reading
            return reading

    def pause(self) -> dict[str, Any]:
        with self._lock:
            if self._state != "RUNNING":
                raise SimulatorControlError(
                    409, f"Cannot pause simulator in state {self._state}."
                )
            self._state = "PAUSED"
            logger.info("Simulator paused | session=%s samples=%d", self._engine.session_id, self._engine.sample_count)
            return self._status_dict_unlocked()

    def resume(self) -> dict[str, Any]:
        with self._lock:
            if self._state != "PAUSED":
                raise SimulatorControlError(
                    409, f"Cannot resume simulator in state {self._state}."
                )
            self._state = "RUNNING"
            logger.info("Simulator resumed | session=%s", self._engine.session_id)
            return self._status_dict_unlocked()

    def stop(self) -> dict[str, Any]:
        worker: Optional[threading.Thread] = None
        with self._lock:
            if self._state == "STOPPED":
                raise SimulatorControlError(409, "Simulator is already STOPPED.")
            self._state = "STOPPED"
            self._stopped_at = datetime.now(timezone.utc)
            self._stop_event.set()
            worker = self._worker
            logger.info(
                "Simulator stopped | session=%s samples=%d",
                self._engine.session_id,
                self._engine.sample_count,
            )

        if worker is not None and worker.is_alive():
            worker.join(timeout=10.0)
            if worker.is_alive():
                logger.error("Simulator shutdown timeout, restart blocked until worker exits")

        with self._lock:
            return self._status_dict_unlocked()

    def reset(self) -> dict[str, Any]:
        with self._lock:
            self._engine.reset()
            self._last_reading = None
            self._last_error = None
            logger.info(
                "Simulator reset | session=%s scenario=%s seed=%s",
                self._engine.session_id,
                self._config.scenario,
                self._config.seed,
            )
            return self._status_dict_unlocked()

    def get_status(self) -> dict[str, Any]:
        with self._lock:
            return self._status_dict_unlocked()

    def _status_dict_unlocked(self) -> dict[str, Any]:
        return {
            "state": self._state,
            "session_id": self._engine.session_id,
            "scenario": self._config.scenario,
            "seed": self._config.seed,
            "equipment_id": self._config.equipment_id,
            "device_id": self._config.device_id,
            "interval_seconds": self._config.interval_seconds,
            "noise_scale": self._config.noise_scale,
            "voltage_baseline": self._config.voltage_baseline,
            "current_baseline": self._config.current_baseline,
            "temperature_baseline": self._config.temperature_baseline,
            "sample_count": self._engine.sample_count,
            "step": self._engine.step,
            "cumulative_energy_wh": self._engine.cumulative_energy_wh,
            "started_at": self._started_at,
            "stopped_at": self._stopped_at,
            "last_error": self._last_error,
            "last_reading": self._last_reading,
        }


simulator_manager = SimulatorManager()
