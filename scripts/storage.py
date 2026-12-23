"""SQLite snapshot, new-file restore and conservative retention."""
import argparse
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone, timedelta
from pathlib import Path


def check(db):
    if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)] or db.execute("PRAGMA foreign_key_check").fetchone():
        raise ValueError("Integrity failure")
    for table in ("equipment", "telemetry", "alerts", "predictions", "schema_migrations"):
        db.execute(f"SELECT 1 FROM {table} LIMIT 1")


def snapshot(src, dest):
    with closing(sqlite3.connect(src.resolve().as_uri()+"?mode=ro", uri=True)) as db:
        check(db)
        dest.touch(exist_ok=False)
        with closing(sqlite3.connect(dest)) as copy:
            db.backup(copy)
            check(copy)


def retain(src, archive, simulator_days=0, hardware_days=0, apply=False):
    if min(simulator_days, hardware_days) < 0:
        raise ValueError("Negative retention")
    with closing(sqlite3.connect(src.resolve().as_uri()+"?mode=rw", uri=True)) as db:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("BEGIN IMMEDIATE" if apply else "BEGIN")
        check(db)
        counts = {}
        for source, days in (("hardware", hardware_days), ("simulator", simulator_days)):
            cutoff = (datetime.now(timezone.utc)-timedelta(days=days)).isoformat()
            where = "source=? AND julianday(timestamp)<julianday(?) AND ?>0"
            args = (source, cutoff, days)
            if source == "simulator":
                where += " AND NOT EXISTS(SELECT 1 FROM alerts WHERE telemetry_id=telemetry.id)"
            if source == "simulator":
                simulator_filter, simulator_params = where, args
            counts[source] = db.execute("SELECT count(*) FROM telemetry WHERE "+where,args).fetchone()[0]
        if apply and any(counts.values()):
            snapshot(src, archive)
            where, args = simulator_filter, simulator_params
            db.execute("DELETE FROM predictions WHERE telemetry_id IN (SELECT id FROM telemetry WHERE "+where+")",args)
            db.execute("DELETE FROM telemetry WHERE "+where,args)
            check(db)
            db.commit()
        print(json.dumps(dict(apply=apply, archive=str(archive), candidates=counts, hardware_deleted=0)))
        return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["backup","restore","retain"])
    parser.add_argument("source",type=Path)
    parser.add_argument("destination",type=Path)
    parser.add_argument("--simulator-days", type=int, default=0)
    parser.add_argument("--hardware-days", type=int, default=0)
    parser.add_argument("--apply",action="store_true")
    a = parser.parse_args()
    if a.action == "retain":
        retain(a.source,a.destination,a.simulator_days,a.hardware_days,a.apply)
    else:
        snapshot(a.source,a.destination)
