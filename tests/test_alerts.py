"""
tests/test_alerts.py
====================
Integration tests for alert lifecycle management (OPEN -> ACKNOWLEDGED -> RESOLVED),
API v1 + legacy compatibility, invalid transitions, duplicate suppression, and WebSocket events.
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
def alert_test_db():
    test_url = "sqlite:///./test_alerts_lifecycle.db"
    engine = create_engine(test_url, connect_args={"check_same_thread": False})
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    db = SessionLocal()
    now = datetime.now(timezone.utc)
    if not db.query(Equipment).filter_by(equipment_id="MOTOR_001").first():
        db.add(
            Equipment(
                equipment_id="MOTOR_001",
                name="Alert Test Motor",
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
    yield SessionLocal
    if prev is not None:
        app.dependency_overrides[get_db] = prev
    else:
        app.dependency_overrides.pop(get_db, None)
    Base.metadata.drop_all(bind=engine)
    engine.dispose()
    try:
        os.remove("test_alerts_lifecycle.db")
    except Exception:
        pass


@pytest.fixture(autouse=True)
def reset_ws():
    manager.active_connections.clear()
    manager.client_info.clear()
    yield
    manager.active_connections.clear()
    manager.client_info.clear()


def _create_open_alert(SessionLocal, alert_id: str = "ALT-TEST0001") -> str:
    db = SessionLocal()
    try:
        existing = db.query(Alert).filter_by(alert_id=alert_id).first()
        if existing:
            db.delete(existing)
            db.commit()
        db.add(
            Alert(
                alert_id=alert_id,
                equipment_id="MOTOR_001",
                timestamp=datetime.now(timezone.utc),
                alert_type="HIGH_TEMPERATURE",
                severity="WARNING",
                message="Test warning alert",
                status="OPEN",
                is_active=True,
            )
        )
        db.commit()
        return alert_id
    finally:
        db.close()


class TestAlertLifecycle:
    def test_list_alerts_v1(self, alert_test_db):
        _create_open_alert(alert_test_db, "ALT-LIST001")
        client = TestClient(app)
        r = client.get("/api/v1/alerts")
        assert r.status_code == 200
        ids = [a["alert_id"] for a in r.json()["alerts"]]
        assert "ALT-LIST001" in ids

    def test_acknowledge_then_resolve_v1(self, alert_test_db):
        aid = _create_open_alert(alert_test_db, "ALT-LIFE001")
        client = TestClient(app)

        # Acknowledge OPEN -> ACKNOWLEDGED
        ack = client.patch(f"/api/v1/alerts/{aid}/acknowledge")
        assert ack.status_code == 200
        body = ack.json()
        assert body["alert"]["status"] == "ACKNOWLEDGED"
        assert body["alert"]["is_active"] is True
        assert body["alert"]["acknowledged_at"] is not None
        assert body["alert"]["resolved_at"] is None

        # Duplicate acknowledge -> 409
        dup_ack = client.patch(f"/api/v1/alerts/{aid}/acknowledge")
        assert dup_ack.status_code == 409

        # Resolve ACKNOWLEDGED -> RESOLVED
        res = client.patch(f"/api/v1/alerts/{aid}/resolve")
        assert res.status_code == 200
        rbody = res.json()
        assert rbody["alert"]["status"] == "RESOLVED"
        assert rbody["alert"]["is_active"] is False
        assert rbody["alert"]["resolved_at"] is not None

        # Duplicate resolve -> 409
        dup_res = client.patch(f"/api/v1/alerts/{aid}/resolve")
        assert dup_res.status_code == 409

        # Acknowledge RESOLVED -> 409
        bad_ack = client.patch(f"/api/v1/alerts/{aid}/acknowledge")
        assert bad_ack.status_code == 409

    def test_legacy_api_routes_compatible(self, alert_test_db):
        aid = _create_open_alert(alert_test_db, "ALT-LEGACY01")
        client = TestClient(app)
        assert client.patch(f"/api/alerts/{aid}/acknowledge").status_code == 200
        assert client.patch(f"/api/alerts/{aid}/resolve").status_code == 200

    def test_nonexistent_and_invalid_alert_ids(self, alert_test_db):
        client = TestClient(app)
        assert client.patch("/api/v1/alerts/ALT-DOESNOTEXIST/acknowledge").status_code == 404
        assert client.patch("/api/v1/alerts/ALT-DOESNOTEXIST/resolve").status_code == 404
        assert client.patch("/api/v1/alerts/bad$id!/acknowledge").status_code == 422

    def test_acknowledged_alert_prevents_duplicate_open_alert(self, alert_test_db):
        aid = _create_open_alert(alert_test_db, "ALT-DUPACK01")
        client = TestClient(app)
        assert client.patch(f"/api/v1/alerts/{aid}/acknowledge").status_code == 200

        # Trigger another WARNING HIGH_TEMPERATURE telemetry reading
        r = client.post(
            "/api/v1/telemetry",
            json={
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "device_id": "ESP32_001",
                "equipment_id": "MOTOR_001",
                "source": "simulator",
                "voltage_v": 12.0,
                "current_a": 1.5,
                "power_w": 18.0,
                "temperature_c": 70.0,
                "energy_wh": 0.05,
                "status": "warning",
            },
        )
        assert r.status_code == 201
        assert r.json()["alerts_generated"] == 0

    def test_websocket_broadcasts_alert_lifecycle_events(self, alert_test_db):
        aid = _create_open_alert(alert_test_db, "ALT-WS0001")
        client = TestClient(app)
        with client.websocket_connect("/ws/telemetry") as ws:
            _ = ws.receive_json()  # connected

            assert client.patch(f"/api/v1/alerts/{aid}/acknowledge").status_code == 200
            ev1 = ws.receive_json()
            assert ev1["type"] == "alert_event"
            assert ev1["event"] == "alert_acknowledged"
            assert ev1["data"]["alert_id"] == aid
            assert ev1["data"]["status"] == "ACKNOWLEDGED"

            assert client.patch(f"/api/v1/alerts/{aid}/resolve").status_code == 200
            ev2 = ws.receive_json()
            assert ev2["type"] == "alert_event"
            assert ev2["event"] == "alert_resolved"
            assert ev2["data"]["alert_id"] == aid
            assert ev2["data"]["status"] == "RESOLVED"
