"""
tests/test_websocket.py
=======================
Automated tests for WebSocket connection management, heartbeats,
multi-client broadcast, stale telemetry detection, and cleanup.
"""

from __future__ import annotations

import asyncio
import os
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock

import pytest
from conftest import AuthClient as TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.api.routes.websocket import ConnectionManager, manager
from backend.database.database import Base, get_db
from backend.database.models import Equipment
from backend.main import app
from config.settings import settings
from tests.test_api import VALID_PAYLOAD


@pytest.fixture(scope="module", autouse=True)
def setup_ws_test_db():
    """Provide an isolated SQLite DB for WebSocket broadcast tests."""
    test_url = "sqlite:///./test_ws_gridguard.db"
    ws_engine = create_engine(test_url, connect_args={"check_same_thread": False})
    WsSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=ws_engine)

    Base.metadata.create_all(bind=ws_engine)
    db = WsSessionLocal()
    if not db.query(Equipment).filter_by(equipment_id="MOTOR_001").first():
        db.add(
            Equipment(
                equipment_id="MOTOR_001",
                name="WS Test Motor",
                device_id="ESP32_001",
                equipment_type="DC_MOTOR",
                rated_voltage=12.0,
                status="active",
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
            )
        )
        db.commit()
    db.close()

    def _override_get_db():
        s = WsSessionLocal()
        try:
            yield s
        finally:
            s.close()

    prev_override = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = _override_get_db
    yield
    if prev_override is not None:
        app.dependency_overrides[get_db] = prev_override
    else:
        app.dependency_overrides.pop(get_db, None)
    Base.metadata.drop_all(bind=ws_engine)
    ws_engine.dispose()
    try:
        os.remove("test_ws_gridguard.db")
    except Exception:
        pass


@pytest.fixture(autouse=True)
def reset_ws_manager():
    """Ensure clean ConnectionManager state before and after each test."""
    manager.active_connections.clear()
    manager.client_info.clear()
    manager.last_telemetry_at = None
    manager.last_equipment_id = None
    manager.last_device_id = None
    manager.last_source = None
    yield
    manager.active_connections.clear()
    manager.client_info.clear()
    manager.last_telemetry_at = None


class TestWebSocketEndpoint:
    def test_connect_and_welcome_message(self):
        client = TestClient(app)
        with client.websocket_connect("/ws/telemetry") as ws:
            msg = ws.receive_json()
            assert msg["type"] == "connected"
            assert "client_id" in msg
            assert msg["telemetry_status"]["ws_connected"] is True
            assert msg["telemetry_status"]["telemetry_state"] == "NO_DATA"

    def test_ping_pong_heartbeat_and_cleanup_on_disconnect(self):
        client = TestClient(app)
        with client.websocket_connect("/ws/telemetry") as ws:
            _ = ws.receive_json()  # connected
            ws.send_json({"type": "ping"})
            pong = ws.receive_json()
            assert pong["type"] == "pong"
            assert "timestamp" in pong
            assert pong["telemetry_status"]["ws_connected"] is True
            assert len(manager.active_connections) == 1

        # After context exit, client is cleaned up
        assert len(manager.active_connections) == 0
        assert len(manager.client_info) == 0

    def test_multiple_clients_receive_telemetry_broadcast(self):
        client = TestClient(app)
        with client.websocket_connect("/ws/telemetry") as ws1:
            _ = ws1.receive_json()
            with client.websocket_connect("/ws/telemetry") as ws2:
                _ = ws2.receive_json()
                assert len(manager.active_connections) == 2

                payload = dict(
                    VALID_PAYLOAD,
                    timestamp=datetime.now(timezone.utc).isoformat(),
                    source="hardware",
                    device_id="ESP32_WS_01",
                )
                r = client.post("/api/v1/telemetry", json=payload)
                assert r.status_code == 201

                m1 = ws1.receive_json()
                m2 = ws2.receive_json()

                for msg in (m1, m2):
                    assert msg["type"] == "telemetry"
                    data = msg["data"]
                    assert data["device_id"] == "ESP32_WS_01"
                    assert data["equipment_id"] == "MOTOR_001"
                    assert data["source"] == "hardware"
                    assert "timestamp" in data
                    assert data["voltage_v"] == 12.1
                    assert data["current_a"] == 1.5
                    assert data["power_w"] == 18.15
                    assert data["temperature_c"] == 35.2
                    assert "data_quality" in data
                    assert "alerts" in data

    def test_server_heartbeat_and_stale_notification(self, monkeypatch):
        monkeypatch.setattr(settings, "WS_HEARTBEAT_INTERVAL_SECONDS", 0.05)
        monkeypatch.setattr(settings, "WS_TELEMETRY_STALE_SECONDS", 0.01)
        monkeypatch.setattr(settings, "WS_INACTIVE_TIMEOUT_SECONDS", 60.0)

        # Simulate old telemetry so freshness is STALE
        manager.last_telemetry_at = datetime.now(timezone.utc) - timedelta(seconds=10)

        client = TestClient(app)
        with client.websocket_connect("/ws/telemetry") as ws:
            _ = ws.receive_json()  # connected
            hb = ws.receive_json()
            assert hb["type"] == "heartbeat"
            assert hb["telemetry_status"]["telemetry_state"] == "STALE"

            status_msg = ws.receive_json()
            assert status_msg["type"] == "telemetry_status"
            assert status_msg["is_stale"] is True
            assert status_msg["telemetry_state"] == "STALE"


class TestConnectionManagerUnit:
    def test_telemetry_freshness_distinguishes_live_stale_disconnected(self):
        mgr = ConnectionManager()
        now = datetime.now(timezone.utc)

        # No data yet
        assert mgr.get_telemetry_freshness(now)["telemetry_state"] == "NO_DATA"

        # Live telemetry
        mgr.record_telemetry({"equipment_id": "MOTOR_001", "device_id": "ESP32_001", "source": "simulator"}, now=now)
        live = mgr.get_telemetry_freshness(now + timedelta(seconds=5))
        assert live["telemetry_state"] == "LIVE"
        assert live["is_stale"] is False

        # Stale telemetry (>20s, <=90s)
        stale = mgr.get_telemetry_freshness(now + timedelta(seconds=30))
        assert stale["telemetry_state"] == "STALE"
        assert stale["is_stale"] is True

        # Device disconnected (>90s)
        disc = mgr.get_telemetry_freshness(now + timedelta(seconds=120))
        assert disc["telemetry_state"] == "DISCONNECTED"
        assert disc["is_stale"] is True

    def test_inactive_client_cleanup_and_broken_client_broadcast(self):
        async def _run():
            mgr = ConnectionManager()
            good_ws = AsyncMock()
            broken_ws = AsyncMock()
            broken_ws.send_json.side_effect = RuntimeError("socket closed")

            await mgr.connect(good_ws)
            await mgr.connect(broken_ws)
            assert len(mgr.active_connections) == 2

            # Broadcast removes broken_ws safely
            await mgr.broadcast({"type": "heartbeat"})
            assert len(mgr.active_connections) == 1
            assert good_ws in mgr.active_connections

            # Mark good_ws as inactive beyond timeout
            old = datetime.now(timezone.utc) - timedelta(seconds=settings.WS_INACTIVE_TIMEOUT_SECONDS + 10)
            mgr.client_info[good_ws]["last_seen"] = old
            removed = await mgr.cleanup_inactive_clients()
            assert removed == 1
            assert len(mgr.active_connections) == 0

        asyncio.run(_run())
