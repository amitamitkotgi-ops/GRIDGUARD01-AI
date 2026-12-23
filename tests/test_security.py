import sqlite3
import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from backend.main import app
from backend.security import settings, sessions
from backend.database.init_db import init_db
from sqlalchemy import create_engine
from scripts.storage import snapshot, retain


def test_auth():
    client = TestClient(app)
    device = {"X-API-Key": settings.DEVICE_KEY}
    for url in ("/api/equipment","/api/v1/simulator/start","/api/alerts/1/resolve"):
        send = client.patch if url.endswith("resolve") else client.post
        assert send(url).status_code == 401
        assert send(url,headers=device).status_code == 403
    assert client.get("/api/alerts", headers={"X-API-Key":"invalid"}).status_code == 401
    with pytest.raises(WebSocketDisconnect), client.websocket_connect("/ws/telemetry"):
        pass
    assert client.options("/api/alerts",headers={"Origin":"null","Access-Control-Request-Method":"GET"}).status_code == 400
    assert client.post("/session",headers={"X-API-Key":settings.OPERATOR_KEY}).is_success
    with client.websocket_connect("/ws/telemetry") as ws:
        assert ws.receive_json()["type"] == "connected"
    sessions[client.cookies["gg"]] = 0
    assert client.get("/api/alerts").status_code == 401


def test_shutdown(monkeypatch):
    from backend.services.simulator_service import simulator_manager
    from backend import main
    monkeypatch.setattr(main,"init_db",lambda:None)
    from backend.services import simulator_service
    import threading
    observed = threading.Event()
    monkeypatch.setattr(simulator_service,"_ingest_reading_to_db",lambda *args:observed.set())
    with TestClient(app) as client:
        assert simulator_manager._event_loop
        simulator_manager.start()
        worker = simulator_manager._worker
        assert observed.wait(3)
        from backend import security
        def fail(*args):
            raise RuntimeError("private")
        monkeypatch.setattr(security,"operator",fail)
        assert client.get("/api/alerts").json()=={"detail":"Internal server error"}
    assert simulator_manager._event_loop is None
    assert not worker.is_alive()


def test_storage(tmp_path):
    src, archive, restored = [tmp_path/name for name in ("db","archive","restored")]
    engine = create_engine("sqlite:///"+str(src))
    init_db(engine)
    init_db(engine)
    engine.dispose()
    with sqlite3.connect(src) as db:
        assert len([r for r in db.execute("pragma index_list(telemetry)") if r[1].startswith("gg_")])==2
        for source in ("simulator","hardware"):
            db.execute("""INSERT INTO telemetry(timestamp,device_id,equipment_id,source,voltage_v,current_a,power_w,temperature_c,energy_wh,status,received_at)
            VALUES ('2000-01-01','test','MOTOR_001',?,12,1,12,20,1,'NORMAL','2000-01-01')""",(source,))
    assert retain(src,archive,1,1)=={"hardware":1,"simulator":1}
    assert not archive.exists()
    retain(src,archive,1,1,True)
    assert db.execute("select source from telemetry").fetchall()==[("hardware",)]
    db.close()
    snapshot(archive,restored)
    with pytest.raises(FileExistsError):
        snapshot(archive,src)
    with sqlite3.connect(restored) as copy:
        assert copy.execute("select count(*) from telemetry").fetchone()[0]==2
    copy.close()

def test_source_credentials():
    from datetime import datetime, timezone
    data = dict(timestamp=datetime.now(timezone.utc).isoformat(), device_id="TEST",
                equipment_id="MOTOR_001", voltage_v=12, current_a=1, power_w=12,
                temperature_c=35, energy_wh=.02, status="normal")
    client = TestClient(app)
    for source,key in [("hardware",settings.OPERATOR_KEY),("simulator",settings.DEVICE_KEY)]:
        response = client.post("/api/telemetry", json=dict(data,source=source),headers={"X-API-Key":key})
        assert response.status_code == 403


def test_production(monkeypatch):
    from backend.security import validate
    monkeypatch.setattr(settings,"PRODUCTION",True)
    monkeypatch.setattr(settings,"API_HOST","127.0.0.1")
    monkeypatch.setattr(settings,"CORS_ORIGINS","https://monitor.example.org")
    validate()
    for bad in ["null","*","http://localhost","https://monitor.example.org,null"]:
        monkeypatch.setattr(settings,"CORS_ORIGINS",bad)
        with pytest.raises(RuntimeError):
            validate()
