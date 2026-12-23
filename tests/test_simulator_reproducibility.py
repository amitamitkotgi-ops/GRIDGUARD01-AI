"""
tests/test_simulator_reproducibility.py
========================================
Deterministic simulation, scenario validation, lifecycle control API,
duplicate worker prevention, and source separation tests.
"""

from __future__ import annotations

import os
from datetime import datetime, timezone

import pytest
from conftest import AuthClient as TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.database.database import Base, get_db
from backend.database.models import Equipment
from backend.main import app
from backend.services.data_quality import evaluate_telemetry_quality
from backend.services.simulator_service import simulator_manager
from simulator.sensor_simulator import SimulatorConfig, SimulatorEngine


@pytest.fixture(scope="module")
def sim_test_db():
    test_url = "sqlite:///./test_sim_control.db"
    engine = create_engine(test_url, connect_args={"check_same_thread": False})
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    db = SessionLocal()
    now = datetime.now(timezone.utc)
    if not db.query(Equipment).filter_by(equipment_id="MOTOR_001").first():
        db.add(
            Equipment(
                equipment_id="MOTOR_001",
                name="Sim Test Motor",
                device_id="ESP32_001",
                equipment_type="DC_MOTOR",
                rated_voltage=12.0,
                status="active",
                created_at=now,
                updated_at=now,
            )
        )
        db.commit()
    db.close()

    def _override_get_db():
        s = SessionLocal()
        try:
            yield s
        finally:
            s.close()

    prev = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = _override_get_db
    yield
    if prev is not None:
        app.dependency_overrides[get_db] = prev
    else:
        app.dependency_overrides.pop(get_db, None)
    Base.metadata.drop_all(bind=engine)
    engine.dispose()
    try:
        os.remove("test_sim_control.db")
    except Exception:
        pass


@pytest.fixture(autouse=True)
def reset_sim_manager():
    if simulator_manager.get_status()["state"] != "STOPPED":
        simulator_manager.stop()
    simulator_manager.reset()
    yield
    if simulator_manager.get_status()["state"] != "STOPPED":
        simulator_manager.stop()


class TestDeterministicSimulator:
    def test_same_seed_produces_identical_sequence(self):
        t0 = datetime(2026, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
        cfg1 = SimulatorConfig(scenario="NORMAL", seed=42, start_time=t0)
        cfg2 = SimulatorConfig(scenario="NORMAL", seed=42, start_time=t0)
        e1 = SimulatorEngine(cfg1)
        e2 = SimulatorEngine(cfg2)

        seq1 = [e1.next_reading() for _ in range(5)]
        seq2 = [e2.next_reading() for _ in range(5)]
        assert seq1 == seq2
        assert all(r["source"] == "simulator" for r in seq1)

    def test_different_seeds_produce_different_sequences(self):
        t0 = datetime(2026, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
        e1 = SimulatorEngine(SimulatorConfig(scenario="NORMAL", seed=42, start_time=t0))
        e2 = SimulatorEngine(SimulatorConfig(scenario="NORMAL", seed=99, start_time=t0))

        seq1 = [e1.next_reading() for _ in range(5)]
        seq2 = [e2.next_reading() for _ in range(5)]
        assert [r["voltage_v"] for r in seq1] != [r["voltage_v"] for r in seq2]

    def test_reset_reproduces_initial_sequence(self):
        t0 = datetime(2026, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
        eng = SimulatorEngine(SimulatorConfig(scenario="HIGH_CURRENT", seed=123, start_time=t0))
        first_run = [eng.next_reading() for _ in range(4)]

        eng.reset()
        second_run = [eng.next_reading() for _ in range(4)]
        assert first_run == second_run

    def test_all_six_scenarios_behave_and_pass_data_quality(self):
        now = datetime.now(timezone.utc)
        readings = {}
        for name in (
            "NORMAL",
            "HIGH_CURRENT",
            "HIGH_TEMPERATURE",
            "VOLTAGE_DROP",
            "POWER_SPIKE",
            "EQUIPMENT_DEGRADATION",
        ):
            eng = SimulatorEngine(SimulatorConfig(scenario=name, seed=7, start_time=now))
            r = eng.next_reading()
            readings[name] = r
            assert r["source"] == "simulator"
            dq = evaluate_telemetry_quality(r, now=now)
            assert dq.quality_status == "VALID"
            assert dq.power_consistency_status == "CONSISTENT"

        assert readings["HIGH_CURRENT"]["current_a"] > readings["NORMAL"]["current_a"]
        assert readings["HIGH_TEMPERATURE"]["temperature_c"] > readings["NORMAL"]["temperature_c"]
        assert readings["VOLTAGE_DROP"]["voltage_v"] < readings["NORMAL"]["voltage_v"]
        assert readings["POWER_SPIKE"]["power_w"] > readings["NORMAL"]["power_w"]

        # Degradation drifts upward across steps
        deg = SimulatorEngine(SimulatorConfig(scenario="EQUIPMENT_DEGRADATION", seed=7, start_time=now))
        first = deg.next_reading()
        for _ in range(40):
            last = deg.next_reading()
        assert last["current_a"] > first["current_a"]
        assert last["temperature_c"] > first["temperature_c"]

    def test_invalid_config_rejected(self, sim_test_db):
        with pytest.raises(ValueError):
            SimulatorConfig(scenario="DOES_NOT_EXIST")
        with pytest.raises(ValueError):
            SimulatorConfig(interval_seconds=0.1)

        client = TestClient(app)
        assert client.put("/api/v1/simulator/config", json={"scenario": "INVALID"}).status_code == 422
        assert client.put("/api/v1/simulator/config", json={"interval_seconds": -5}).status_code == 422


class TestSimulatorControlAPI:
    def test_start_pause_resume_stop_and_duplicate_prevention(self, sim_test_db, monkeypatch):
        # Avoid spawning a real background loop sleeping during unit tests
        monkeypatch.setattr(simulator_manager, "_run_loop", lambda: None)

        client = TestClient(app)
        assert client.get("/api/v1/simulator/status").json()["state"] == "STOPPED"

        # Start
        r = client.post(
            "/api/v1/simulator/start",
            json={"scenario": "NORMAL", "seed": 42, "interval_seconds": 5.0},
        )
        assert r.status_code == 200
        assert r.json()["status"]["state"] == "RUNNING"
        assert r.json()["status"]["seed"] == 42

        # Duplicate start -> 409
        dup = client.post("/api/v1/simulator/start")
        assert dup.status_code == 409

        # Pause
        p = client.post("/api/v1/simulator/pause")
        assert p.status_code == 200
        assert p.json()["status"]["state"] == "PAUSED"

        # Pause again -> 409
        assert client.post("/api/v1/simulator/pause").status_code == 409

        # Resume
        res = client.post("/api/v1/simulator/resume")
        assert res.status_code == 200
        assert res.json()["status"]["state"] == "RUNNING"

        # Stop
        st = client.post("/api/v1/simulator/stop")
        assert st.status_code == 200
        assert st.json()["status"]["state"] == "STOPPED"

        # Stop again -> 409
        assert client.post("/api/v1/simulator/stop").status_code == 409

    def test_legacy_api_and_hardware_source_separation(self, sim_test_db):
        client = TestClient(app)
        # Legacy /api/simulator/status works
        assert client.get("/api/simulator/status").status_code == 200

        # Hardware telemetry remains separate from simulator
        hw_r = client.post(
            "/api/v1/telemetry",
            json={
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "device_id": "ESP32_HW_99",
                "equipment_id": "MOTOR_001",
                "source": "hardware",
                "voltage_v": 12.2,
                "current_a": 1.4,
                "power_w": 17.08,
                "temperature_c": 34.0,
                "energy_wh": 0.05,
            },
        )
        assert hw_r.status_code == 201
        assert hw_r.json()["source"] == "hardware"
