"""
tests/test_api.py
==================
WHAT:  Integration tests for all FastAPI API endpoints.

Uses an in-memory SQLite test database so tests never touch gridguard.db.
"""

from __future__ import annotations

import pytest
from conftest import AuthClient as TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.database.database import Base, get_db
from backend.database.models import Equipment
from backend.main import app
from datetime import datetime, timezone

# ---------------------------------------------------------------------------
# Test database setup
# ---------------------------------------------------------------------------
TEST_DATABASE_URL = "sqlite:///./test_gridguard.db"
test_engine = create_engine(TEST_DATABASE_URL, connect_args={"check_same_thread": False})
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


def override_get_db():
    db = TestSessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture(scope="module", autouse=True)
def setup_test_db():
    """Create tables and seed default equipment for the entire test module."""
    Base.metadata.create_all(bind=test_engine)
    db = TestSessionLocal()
    if not db.query(Equipment).filter_by(equipment_id="MOTOR_001").first():
        db.add(Equipment(
            equipment_id="MOTOR_001",
            name="Test Motor",
            device_id="ESP32_001",
            equipment_type="DC_MOTOR",
            rated_voltage=12.0,
            status="active",
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        ))
        db.commit()
    db.close()
    yield
    Base.metadata.drop_all(bind=test_engine)
    test_engine.dispose()          # release SQLite file lock before deleting
    import os
    try:
        os.remove("test_gridguard.db")
    except Exception:
        pass


app.dependency_overrides[get_db] = override_get_db
client = TestClient(app)

VALID_PAYLOAD = {
    "timestamp": "2026-01-01T00:00:00Z",
    "device_id": "ESP32_001",
    "equipment_id": "MOTOR_001",
    "voltage_v": 12.1,
    "current_a": 1.5,
    "power_w": 18.15,
    "temperature_c": 35.2,
    "energy_wh": 0.025,
    "status": "normal",
}


# ---------------------------------------------------------------------------
# Health endpoint
# ---------------------------------------------------------------------------
class TestHealth:
    def test_health_returns_200(self):
        r = client.get("/api/health")
        assert r.status_code == 200

    def test_health_response_shape(self):
        r = client.get("/api/health")
        body = r.json()
        assert body["status"] == "ok"
        assert body["database"] == "connected"
        assert "version" in body
        assert "timestamp" in body

    def test_root_returns_200(self):
        r = client.get("/")
        assert r.status_code == 200


# ---------------------------------------------------------------------------
# Equipment endpoints
# ---------------------------------------------------------------------------
class TestEquipment:
    def test_list_equipment(self):
        r = client.get("/api/equipment")
        assert r.status_code == 200
        body = r.json()
        assert body["total"] >= 1
        ids = [e["equipment_id"] for e in body["equipment"]]
        assert "MOTOR_001" in ids

    def test_get_equipment_by_id(self):
        r = client.get("/api/equipment/MOTOR_001")
        assert r.status_code == 200
        assert r.json()["equipment_id"] == "MOTOR_001"

    def test_get_equipment_not_found(self):
        r = client.get("/api/equipment/DOES_NOT_EXIST")
        assert r.status_code == 404


# ---------------------------------------------------------------------------
# Telemetry endpoints
# ---------------------------------------------------------------------------
class TestTelemetry:
    def test_get_telemetry_empty(self):
        r = client.get("/api/telemetry")
        assert r.status_code == 200
        assert isinstance(r.json(), list)

    def test_post_telemetry_valid(self):
        r = client.post("/api/telemetry", json=VALID_PAYLOAD)
        assert r.status_code == 201
        body = r.json()
        assert "telemetry_id" in body
        assert body["equipment_id"] == "MOTOR_001"

    def test_post_telemetry_invalid_voltage(self):
        bad = dict(VALID_PAYLOAD, voltage_v=-5.0)
        r = client.post("/api/telemetry", json=bad)
        assert r.status_code == 422

    def test_post_telemetry_invalid_current(self):
        bad = dict(VALID_PAYLOAD, current_a=25.0)
        r = client.post("/api/telemetry", json=bad)
        assert r.status_code == 422

    def test_post_telemetry_unknown_equipment(self):
        bad = dict(VALID_PAYLOAD, equipment_id="UNKNOWN_99")
        r = client.post("/api/telemetry", json=bad)
        assert r.status_code == 404

    def test_get_telemetry_latest(self):
        # Ensure at least one reading exists
        client.post("/api/telemetry", json=VALID_PAYLOAD)
        r = client.get("/api/telemetry/latest")
        assert r.status_code == 200
        body = r.json()
        assert "voltage_v" in body
        assert "temperature_c" in body

    def test_get_telemetry_with_equipment_filter(self):
        r = client.get("/api/telemetry", params={"equipment_id": "MOTOR_001", "limit": 5})
        assert r.status_code == 200
        for row in r.json():
            assert row["equipment_id"] == "MOTOR_001"

    def test_get_telemetry_limit(self):
        # Post several readings
        for _ in range(3):
            client.post("/api/telemetry", json=VALID_PAYLOAD)
        r = client.get("/api/telemetry", params={"limit": 2})
        assert r.status_code == 200
        assert len(r.json()) <= 2


# ---------------------------------------------------------------------------
# Alert endpoints
# ---------------------------------------------------------------------------
class TestAlerts:
    def test_get_alerts_empty_or_populated(self):
        r = client.get("/api/alerts")
        assert r.status_code == 200
        body = r.json()
        assert "total" in body
        assert "alerts" in body

    def test_alert_generated_for_high_temperature(self):
        hot_payload = dict(VALID_PAYLOAD, temperature_c=90.0, power_w=18.0)
        client.post("/api/telemetry", json=hot_payload)
        r = client.get("/api/alerts", params={"active_only": "true"})
        alert_types = {a["alert_type"] for a in r.json()["alerts"]}
        assert "HIGH_TEMPERATURE" in alert_types

    def test_alert_filter_severity(self):
        r = client.get("/api/alerts", params={"severity": "CRITICAL"})
        assert r.status_code == 200
        for a in r.json()["alerts"]:
            assert a["severity"] == "CRITICAL"


# ---------------------------------------------------------------------------
# API v1 versioning compatibility
# ---------------------------------------------------------------------------
class TestApiV1:
    def test_v1_health(self):
        r = client.get("/api/v1/health")
        assert r.status_code == 200
        assert r.json()["status"] == "ok"

    def test_v1_equipment_list(self):
        r = client.get("/api/v1/equipment")
        assert r.status_code == 200
        assert r.json()["total"] >= 1

    def test_v1_post_and_get_telemetry(self):
        r = client.post("/api/v1/telemetry", json=VALID_PAYLOAD)
        assert r.status_code == 201
        assert r.json()["equipment_id"] == "MOTOR_001"
        latest = client.get("/api/v1/telemetry/latest")
        assert latest.status_code == 200

    def test_v1_alerts_and_analytics(self):
        assert client.get("/api/v1/alerts").status_code == 200
        assert client.get("/api/v1/analytics/summary").status_code == 200
        assert client.get("/api/v1/analytics/energy").status_code == 200
        assert client.get("/api/v1/analytics/health").status_code == 200
        assert client.get("/api/v1/forecast").status_code == 200
        assert client.get("/api/v1/anomalies").status_code == 200


# ---------------------------------------------------------------------------
# Telemetry Data Contract (Task 2)
# ---------------------------------------------------------------------------
class TestTelemetryDataContract:
    def test_explicit_hardware_source_preserved(self):
        payload = dict(VALID_PAYLOAD, source="hardware", device_id="ESP32_HW_01")
        r = client.post("/api/v1/telemetry", json=payload)
        assert r.status_code == 201
        assert r.json()["source"] == "hardware"
        latest = client.get("/api/v1/telemetry/latest").json()
        assert latest["source"] == "hardware"
        assert latest["device_id"] == "ESP32_HW_01"

    def test_invalid_source_rejected(self):
        payload = dict(VALID_PAYLOAD, source="unknown_source")
        r = client.post("/api/v1/telemetry", json=payload)
        assert r.status_code == 422

    def test_null_temperature_preserved_not_zeroed(self):
        payload = dict(VALID_PAYLOAD, temperature_c=None, source="hardware")
        r = client.post("/api/v1/telemetry", json=payload)
        assert r.status_code == 201
        latest = client.get("/api/v1/telemetry/latest").json()
        assert latest["temperature_c"] is None

    def test_non_utc_timestamp_normalized_to_utc(self):
        payload = dict(VALID_PAYLOAD, timestamp="2026-10-07T21:00:00+05:30")
        r = client.post("/api/v1/telemetry", json=payload)
        assert r.status_code == 201
        latest = client.get("/api/v1/telemetry/latest").json()
        assert latest["timestamp"].startswith("2026-10-07T15:30:00")

    def test_post_telemetry_returns_data_quality_summary(self):
        now_iso = datetime.now(timezone.utc).isoformat()
        payload = dict(VALID_PAYLOAD, timestamp=now_iso, source="simulator")
        r = client.post("/api/v1/telemetry", json=payload)
        assert r.status_code == 201
        dq = r.json()["data_quality"]
        assert dq["quality_status"] == "VALID"
        assert dq["quality_score"] == 100.0
        assert dq["power_consistency_status"] == "CONSISTENT"
