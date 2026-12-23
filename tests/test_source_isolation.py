"""
tests/test_source_isolation.py
==============================
Integration tests for strict database-level and WebSocket source isolation
between DEMO MODE (source="simulator") and REAL HARDWARE MODE (source="hardware").
"""

from __future__ import annotations

import os
from datetime import datetime, timezone

import pytest
from conftest import AuthClient as TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.api.routes.websocket import manager
from backend.database.database import Base, get_db
from backend.database.models import Alert, Equipment
from backend.main import app


@pytest.fixture(scope="module")
def isolation_db():
    test_url = "sqlite:///./test_source_isolation.db"
    engine = create_engine(test_url, connect_args={"check_same_thread": False})
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    db = SessionLocal()
    now = datetime.now(timezone.utc)
    if not db.query(Equipment).filter_by(equipment_id="MOTOR_001").first():
        db.add(
            Equipment(
                equipment_id="MOTOR_001",
                name="Isolation Test Motor",
                device_id="ESP32_001",
                equipment_type="DC_MOTOR",
                rated_voltage=12.0,
                status="active",
                created_at=now,
                updated_at=now,
            )
        )
        db.commit()
    # Add an orphan alert (telemetry_id=None) to verify safe handling
    db.add(
        Alert(
            alert_id="ALT-ORPHAN-01",
            equipment_id="MOTOR_001",
            timestamp=now,
            alert_type="HIGH_TEMPERATURE",
            severity="WARNING",
            message="Orphan alert without telemetry_id",
            status="OPEN",
            is_active=True,
            telemetry_id=None,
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
        os.remove("test_source_isolation.db")
    except Exception:
        pass


@pytest.fixture(autouse=True)
def reset_ws():
    manager.active_connections.clear()
    manager.client_info.clear()
    yield
    manager.active_connections.clear()
    manager.client_info.clear()


class TestSourceIsolation:
    def test_hardware_404_when_only_simulator_exists(self, isolation_db):
        client = TestClient(app)
        now_iso = datetime.now(timezone.utc).isoformat()
        r = client.post(
            "/api/v1/telemetry",
            json={
                "timestamp": now_iso,
                "device_id": "ESP32_001",
                "equipment_id": "MOTOR_001",
                "source": "simulator",
                "voltage_v": 12.0,
                "current_a": 1.5,
                "power_w": 18.0,
                "temperature_c": 35.0,
                "energy_wh": 0.05,
            },
        )
        assert r.status_code == 201

        # Hardware mode must NOT see simulator readings
        assert client.get("/api/v1/telemetry/latest?source=hardware").status_code == 404
        assert client.get("/api/v1/telemetry?source=hardware").json() == []
        assert client.get("/api/v1/telemetry?source=simulator").json()[0]["source"] == "simulator"
        assert client.get("/api/v1/telemetry?source=invalid").status_code == 422

    def test_telemetry_alerts_and_analytics_isolated_by_source(self, isolation_db):
        client = TestClient(app)
        now_iso = datetime.now(timezone.utc).isoformat()

        # Post high-temp simulator reading (triggers simulator alert)
        client.post(
            "/api/v1/telemetry",
            json={
                "timestamp": now_iso,
                "device_id": "ESP32_001",
                "equipment_id": "MOTOR_001",
                "source": "simulator",
                "voltage_v": 12.0,
                "current_a": 1.5,
                "power_w": 18.0,
                "temperature_c": 85.0,
                "energy_wh": 0.1,
            },
        )
        # Post normal hardware reading with null temp
        client.post(
            "/api/v1/telemetry",
            json={
                "timestamp": now_iso,
                "device_id": "ESP32_HW_01",
                "equipment_id": "MOTOR_001",
                "source": "hardware",
                "voltage_v": 12.4,
                "current_a": 1.2,
                "power_w": 14.88,
                "temperature_c": None,
                "energy_wh": 0.02,
            },
        )

        # Telemetry latest per source
        hw_lat = client.get("/api/v1/telemetry/latest?source=hardware").json()
        sim_lat = client.get("/api/v1/telemetry/latest?source=simulator").json()
        assert hw_lat["source"] == "hardware"
        assert hw_lat["temperature_c"] is None
        assert sim_lat["source"] == "simulator"
        assert sim_lat["temperature_c"] == 85.0

        # Alerts isolated; orphan alert safely excluded when source is specified
        hw_alerts = client.get("/api/v1/alerts?source=hardware").json()["alerts"]
        sim_alerts = client.get("/api/v1/alerts?source=simulator").json()["alerts"]
        all_alerts = client.get("/api/v1/alerts").json()["alerts"]
        assert len(hw_alerts) == 0
        assert len(sim_alerts) >= 1
        assert any(a["alert_id"] == "ALT-ORPHAN-01" for a in all_alerts)

        # Analytics summary isolated
        hw_sum = client.get("/api/v1/analytics/summary?source=hardware").json()
        sim_sum = client.get("/api/v1/analytics/summary?source=simulator").json()
        assert hw_sum["total_telemetry_readings"] == 1
        assert hw_sum["latest_voltage_v"] == 12.4
        assert sim_sum["total_telemetry_readings"] >= 2
        assert sim_sum["latest_voltage_v"] == 12.0

        # Energy, health, forecast, anomalies isolated
        assert client.get("/api/v1/analytics/energy?source=hardware").json()["period_readings"] == 1
        assert client.get("/api/v1/analytics/health?source=hardware").status_code == 200
        assert client.get("/api/v1/forecast?source=hardware").json()["readings_used"] == 1
        assert client.get("/api/v1/anomalies?source=hardware").status_code == 200

    def test_websocket_server_side_source_isolation(self, isolation_db):
        client = TestClient(app)
        now_iso = datetime.now(timezone.utc).isoformat()

        with client.websocket_connect("/ws/telemetry?source=hardware") as hw_ws:
            _ = hw_ws.receive_json()  # connected
            with client.websocket_connect("/ws/telemetry?source=simulator") as sim_ws:
                _ = sim_ws.receive_json()  # connected

                # Post simulator telemetry -> only sim_ws receives it
                client.post(
                    "/api/v1/telemetry",
                    json={
                        "timestamp": now_iso,
                        "device_id": "ESP32_001",
                        "equipment_id": "MOTOR_001",
                        "source": "simulator",
                        "voltage_v": 12.0,
                        "current_a": 1.5,
                        "power_w": 18.0,
                        "temperature_c": 35.0,
                        "energy_wh": 0.2,
                    },
                )
                sim_msg = sim_ws.receive_json()
                assert sim_msg["type"] == "telemetry"
                assert sim_msg["data"]["source"] == "simulator"

                # Switch hw_ws subscription to simulator -> receives subscribed ack
                hw_ws.send_json({"type": "subscribe", "source": "simulator"})
                sub_ack = hw_ws.receive_json()
                assert sub_ack["type"] == "subscribed"
                assert sub_ack["source"] == "simulator"
