"""
tests/test_equipment.py
=======================
Integration tests for Industrial Equipment Management:
registration, listing, filtering, partial updates, validation,
API v1/legacy compatibility, and telemetry/alert associations.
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


@pytest.fixture(scope="module")
def equipment_test_db():
    test_url = "sqlite:///./test_equipment_mgmt.db"
    engine = create_engine(test_url, connect_args={"check_same_thread": False})
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    db = SessionLocal()
    now = datetime.now(timezone.utc)
    if not db.query(Equipment).filter_by(equipment_id="MOTOR_001").first():
        db.add(
            Equipment(
                equipment_id="MOTOR_001",
                name="DC Motor — GridGuard Prototype",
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
        os.remove("test_equipment_mgmt.db")
    except Exception:
        pass


class TestEquipmentManagement:
    def test_list_and_get_motor_001(self, equipment_test_db):
        client = TestClient(app)
        r = client.get("/api/v1/equipment")
        assert r.status_code == 200
        assert r.json()["total"] >= 1

        m = client.get("/api/v1/equipment/MOTOR_001")
        assert m.status_code == 200
        assert m.json()["equipment_id"] == "MOTOR_001"
        assert m.json()["rated_voltage"] == 12.0

    def test_register_new_equipment_and_reject_duplicate(self, equipment_test_db):
        client = TestClient(app)
        payload = {
            "equipment_id": "PUMP_002",
            "name": "DC Coolant Pump",
            "device_id": "ESP32_002",
            "equipment_type": "DC_PUMP",
            "manufacturer": "IndustrialDC",
            "model_number": "DCP-24V",
            "rated_voltage": 24.0,
            "rated_current_a": 3.0,
            "rated_power_w": 72.0,
            "min_voltage_v": 20.0,
            "max_voltage_v": 28.0,
            "max_current_a": 5.0,
            "max_temperature_c": 75.0,
            "location": "Bay 2",
            "status": "ACTIVE",
        }
        r = client.post("/api/v1/equipment", json=payload)
        assert r.status_code == 201
        body = r.json()
        assert body["equipment_id"] == "PUMP_002"
        assert body["rated_voltage"] == 24.0
        assert body["status"] == "ACTIVE"

        # Duplicate rejected with 409
        dup = client.post("/api/v1/equipment", json=payload)
        assert dup.status_code == 409

    def test_update_equipment_preserves_unspecified_fields(self, equipment_test_db):
        client = TestClient(app)
        r = client.patch(
            "/api/v1/equipment/PUMP_002",
            json={"status": "MAINTENANCE", "location": "Bay 3"},
        )
        assert r.status_code == 200
        body = r.json()
        assert body["status"] == "MAINTENANCE"
        assert body["location"] == "Bay 3"
        # Unspecified fields preserved
        assert body["name"] == "DC Coolant Pump"
        assert body["rated_voltage"] == 24.0
        assert body["min_voltage_v"] == 20.0

    def test_invalid_electrical_limits_rejected(self, equipment_test_db):
        client = TestClient(app)
        bad_create = {
            "equipment_id": "BAD_EQ_01",
            "name": "Bad Bounds",
            "rated_voltage": 12.0,
            "min_voltage_v": 15.0,
            "max_voltage_v": 10.0,
        }
        assert client.post("/api/v1/equipment", json=bad_create).status_code == 422

        # Partial update violating existing max_voltage_v=28.0 on PUMP_002
        bad_patch = {"min_voltage_v": 30.0}
        assert client.patch("/api/v1/equipment/PUMP_002", json=bad_patch).status_code == 422

    def test_missing_and_invalid_equipment_ids(self, equipment_test_db):
        client = TestClient(app)
        assert client.get("/api/v1/equipment/NONEXISTENT_99").status_code == 404
        assert client.patch("/api/v1/equipment/NONEXISTENT_99", json={"status": "INACTIVE"}).status_code == 404
        assert client.get("/api/v1/equipment/bad$id!").status_code == 422
        assert client.post("/api/v1/equipment", json={"equipment_id": "x", "name": "Too Short"}).status_code == 422

    def test_filter_and_legacy_api_compatibility(self, equipment_test_db):
        client = TestClient(app)
        filtered = client.get("/api/equipment", params={"status": "MAINTENANCE", "equipment_type": "DC_PUMP"})
        assert filtered.status_code == 200
        ids = [e["equipment_id"] for e in filtered.json()["equipment"]]
        assert "PUMP_002" in ids
        assert "MOTOR_001" not in ids

        # MOTOR_001 preserved
        m = client.get("/api/equipment/MOTOR_001")
        assert m.status_code == 200
        assert m.json()["name"] == "DC Motor — GridGuard Prototype"

    def test_telemetry_and_alert_association_per_equipment(self, equipment_test_db):
        client = TestClient(app)
        now_iso = datetime.now(timezone.utc).isoformat()
        r = client.post(
            "/api/v1/telemetry",
            json={
                "timestamp": now_iso,
                "device_id": "ESP32_002",
                "equipment_id": "PUMP_002",
                "source": "hardware",
                "voltage_v": 24.0,
                "current_a": 2.0,
                "power_w": 48.0,
                "temperature_c": 85.0,
                "energy_wh": 0.1,
                "status": "warning",
            },
        )
        assert r.status_code == 201
        assert r.json()["equipment_id"] == "PUMP_002"

        tel = client.get("/api/v1/telemetry", params={"equipment_id": "PUMP_002"}).json()
        assert len(tel) >= 1
        assert all(row["equipment_id"] == "PUMP_002" for row in tel)

        alerts = client.get("/api/v1/alerts", params={"equipment_id": "PUMP_002"}).json()["alerts"]
        assert len(alerts) >= 1
        assert all(a["equipment_id"] == "PUMP_002" for a in alerts)
