"""Restore, migrate twice, start one local production-configured server and stop it."""
import os
import secrets
import sqlite3
import threading
import time
from pathlib import Path

import httpx
import uvicorn
from scripts.storage import check, snapshot


def counts(file):
    with sqlite3.connect(file.resolve().as_uri()+"?mode=ro",uri=True) as db:
        check(db)
        return [db.execute("select count(*) from "+table).fetchone()[0]
                for table in ("equipment","telemetry","alerts","predictions")]


def main():
    root = Path("backups")/secrets.token_hex(6)
    root.mkdir(parents=True)
    backup, restored = root/"snapshot.db",root/"restore.db"
    snapshot(Path("gridguard.db"),backup)
    snapshot(backup,restored)
    initial = counts(backup)
    assert counts(restored)==initial
    key = secrets.token_hex(32)
    os.environ.update(PRODUCTION="true",API_HOST="127.0.0.1",API_PORT="18762",
                      OPERATOR_KEY=key,DEVICE_KEY=secrets.token_hex(32),DEMO_AUTO_START="false",
                      CORS_ORIGINS="https://monitor.example.org",DATABASE_URL="sqlite:///"+restored.as_posix())
    from backend.database.init_db import init_db
    init_db()
    server = uvicorn.Server(uvicorn.Config("backend.main:app",host="127.0.0.1",port=18762,workers=1))
    worker = threading.Thread(target=server.run,daemon=True)
    worker.start()
    try:
        for _ in range(200):
            if server.started:
                break
            time.sleep(.1)
        assert server.started
        with httpx.Client(base_url="http://127.0.0.1:18762",trust_env=False) as client:
            assert client.get("/api/health").json()["database"]=="connected"
            assert client.get("/api/alerts").status_code==401
            client.headers.update({"X-API-Key":key})
            assert client.get("/api/simulator/status").json()["state"]=="STOPPED"
            for route in ("/dashboard/","/api/v1/alerts","/api/telemetry?source=simulator&offset=1&limit=5"):
                client.get(route).raise_for_status()
            assert "Secure" in client.post("/session").headers["set-cookie"]
    finally:
        server.should_exit=True
        worker.join(20)
    assert not worker.is_alive() and counts(restored)==initial
    with sqlite3.connect(restored) as db:
        print(root, initial, db.execute("select count(*) from sqlite_master where type='index'").fetchone(),
              db.execute("select version from schema_migrations").fetchall())


if __name__=="__main__":
    main()
