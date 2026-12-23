"""scripts/check_database.py
========================
Verify SQLite database connectivity and schema availability without mutating data.
"""

from __future__ import annotations

import sys
from pathlib import Path

from sqlalchemy import inspect, text

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

EXPECTED_TABLES = {"equipment", "telemetry", "alerts", "predictions"}


def main() -> int:
    print("=== GRIDGUARD AI — Database Check ===")
    from config.settings import settings
    from backend.database.database import engine

    print(f"[INFO] DATABASE_URL           {settings.DATABASE_URL}")

    if settings.DATABASE_URL.startswith("sqlite:///./"):
        db_rel = settings.DATABASE_URL.replace("sqlite:///./", "", 1)
        db_path = PROJECT_ROOT / db_rel
        if not db_path.exists():
            print(f"[WARN] SQLite file            {db_path} does not exist yet (created on first backend startup)")
            return 0

    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        print("[PASS] Database connection    SELECT 1 succeeded")
    except Exception as exc:
        print(f"[FAIL] Database connection    {exc}")
        return 1

    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    missing = EXPECTED_TABLES - tables
    if missing:
        print(f"[WARN] Schema tables          Missing tables: {sorted(missing)}")
    else:
        print(f"[PASS] Schema tables          All expected tables present: {sorted(EXPECTED_TABLES)}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
