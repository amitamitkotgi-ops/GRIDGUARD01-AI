"""
backend/database/migrations.py
==============================
WHAT:  Safe, idempotent, versioned SQLite schema migration system.

WHY:   SQLAlchemy's create_all() only creates missing tables — it never adds
       new columns or alters nullability on existing tables. This module
       compares the live SQLite schema against expected columns, backs up
       file-based databases before applying pending migrations, records
       applied versions in `schema_migrations`, and verifies integrity.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

from backend.utils.logger import get_logger

logger = get_logger(__name__)


class MigrationError(RuntimeError):
    """Raised when a database migration or integrity check fails."""


@dataclass(frozen=True)
class Migration:
    version: str
    description: str
    upgrade: Callable[[Engine], None]


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _get_table_columns(engine: Engine, table_name: str) -> dict[str, dict]:
    """Return {col_name: {type, notnull, dflt_value}} from PRAGMA table_info."""
    with engine.connect() as conn:
        rows = conn.execute(text(f'PRAGMA table_info("{table_name}")')).fetchall()
    return {
        row[1]: {"type": row[2], "notnull": bool(row[3]), "dflt_value": row[4]}
        for row in rows
    }


def _add_missing_columns(
    engine: Engine,
    table_name: str,
    columns: list[tuple[str, str]],
) -> list[str]:
    """Safely ADD COLUMN for any column not already present in `table_name`."""
    inspector = inspect(engine)
    if not inspector.has_table(table_name):
        return []

    existing = _get_table_columns(engine, table_name)
    added: list[str] = []
    with engine.begin() as conn:
        for col_name, col_def in columns:
            if col_name not in existing:
                conn.execute(text(f'ALTER TABLE "{table_name}" ADD COLUMN "{col_name}" {col_def}'))
                added.append(col_name)
    return added


# ---------------------------------------------------------------------------
# Versioned Migrations
# ---------------------------------------------------------------------------

def _migrate_v001_telemetry_source_and_nullable_temp(engine: Engine) -> None:
    inspector = inspect(engine)
    if not inspector.has_table("telemetry"):
        return

    added = _add_missing_columns(
        engine,
        "telemetry",
        [("source", "VARCHAR(16) NOT NULL DEFAULT 'simulator'")],
    )
    if added:
        logger.info("Migration v001: added telemetry columns %s", added)

    with engine.begin() as conn:
        conn.execute(text('CREATE INDEX IF NOT EXISTS "ix_telemetry_source" ON "telemetry" ("source")'))

    # Make temperature_c nullable if an older schema defined it NOT NULL
    cols = _get_table_columns(engine, "telemetry")
    if "temperature_c" in cols and cols["temperature_c"]["notnull"]:
        logger.info("Migration v001: rebuilding telemetry table to make temperature_c nullable")
        with engine.begin() as conn:
            conn.execute(text("PRAGMA foreign_keys=OFF"))
            conn.execute(text("""
                CREATE TABLE "telemetry_new" (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp DATETIME NOT NULL,
                    device_id VARCHAR(64) NOT NULL,
                    equipment_id VARCHAR(64) NOT NULL REFERENCES equipment(equipment_id),
                    source VARCHAR(16) NOT NULL DEFAULT 'simulator',
                    voltage_v FLOAT NOT NULL,
                    current_a FLOAT NOT NULL,
                    power_w FLOAT NOT NULL,
                    temperature_c FLOAT,
                    energy_wh FLOAT NOT NULL,
                    status VARCHAR(32) NOT NULL DEFAULT 'normal',
                    received_at DATETIME NOT NULL
                )
            """))
            conn.execute(text("""
                INSERT INTO "telemetry_new" (
                    id, timestamp, device_id, equipment_id, source,
                    voltage_v, current_a, power_w, temperature_c,
                    energy_wh, status, received_at
                )
                SELECT
                    id, timestamp, device_id, equipment_id, COALESCE(source, 'simulator'),
                    voltage_v, current_a, power_w, temperature_c,
                    energy_wh, status, received_at
                FROM "telemetry"
            """))
            conn.execute(text('DROP TABLE "telemetry"'))
            conn.execute(text('ALTER TABLE "telemetry_new" RENAME TO "telemetry"'))
            conn.execute(text('CREATE INDEX IF NOT EXISTS "ix_telemetry_timestamp" ON "telemetry" ("timestamp")'))
            conn.execute(text('CREATE INDEX IF NOT EXISTS "ix_telemetry_device_id" ON "telemetry" ("device_id")'))
            conn.execute(text('CREATE INDEX IF NOT EXISTS "ix_telemetry_equipment_id" ON "telemetry" ("equipment_id")'))
            conn.execute(text('CREATE INDEX IF NOT EXISTS "ix_telemetry_source" ON "telemetry" ("source")'))
            conn.execute(text("PRAGMA foreign_keys=ON"))


def _migrate_v002_alerts_lifecycle_timestamps(engine: Engine) -> None:
    added = _add_missing_columns(
        engine,
        "alerts",
        [
            ("acknowledged_at", "DATETIME"),
            ("resolved_at", "DATETIME"),
        ],
    )
    if added:
        logger.info("Migration v002: added alerts columns %s", added)


def _migrate_v003_equipment_extended_specs(engine: Engine) -> None:
    added = _add_missing_columns(
        engine,
        "equipment",
        [
            ("description", "TEXT"),
            ("manufacturer", "VARCHAR(128)"),
            ("model_number", "VARCHAR(128)"),
            ("rated_current_a", "FLOAT"),
            ("rated_power_w", "FLOAT"),
            ("min_voltage_v", "FLOAT"),
            ("max_voltage_v", "FLOAT"),
            ("max_current_a", "FLOAT"),
            ("max_temperature_c", "FLOAT"),
            ("location", "VARCHAR(128)"),
            ("installation_date", "DATETIME"),
        ],
    )
    if added:
        logger.info("Migration v003: added equipment columns %s", added)


def _indexes(engine):
    with engine.begin() as conn:
        for table, columns in (("telemetry","source,equipment_id,timestamp"),
                               ("telemetry","source,timestamp"),
                               ("alerts","status,timestamp"),
                               ("alerts","telemetry_id,timestamp")):
            name = "gg_" + table + "_" + columns.replace(",", "_")
            conn.execute(text(f"CREATE INDEX IF NOT EXISTS {name} ON {table} ({columns})"))


MIGRATIONS: list[Migration] = [
    Migration(
        version="001_telemetry_source_nullable_temp",
        description="Add telemetry.source and make telemetry.temperature_c nullable",
        upgrade=_migrate_v001_telemetry_source_and_nullable_temp,
    ),
    Migration(
        version="002_alerts_lifecycle_timestamps",
        description="Add alerts.acknowledged_at and alerts.resolved_at",
        upgrade=_migrate_v002_alerts_lifecycle_timestamps,
    ),
    Migration(
        version="003_equipment_extended_specs",
        description="Add optional equipment specs, limits, and location columns",
        upgrade=_migrate_v003_equipment_extended_specs,
    ),
    Migration(version="004_source_indexes", description="Source and alert indexes", upgrade=_indexes),
]


# ---------------------------------------------------------------------------
# Backup & Runner
# ---------------------------------------------------------------------------

def backup_sqlite_db(db_path: Path, backup_dir: Path | None = None) -> Path | None:
    """Create a safe online SQLite backup before running pending migrations."""
    if not db_path.exists():
        return None
    target_dir = backup_dir or (db_path.parent / "backups")
    target_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup_path = target_dir / f"{db_path.stem}_{stamp}{db_path.suffix}"

    src = sqlite3.connect(str(db_path))
    dst = sqlite3.connect(str(backup_path))
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()

    logger.info("Created SQLite backup at %s", backup_path)
    return backup_path


def _ensure_migrations_table(engine: Engine) -> None:
    with engine.begin() as conn:
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version     VARCHAR(128) PRIMARY KEY,
                description TEXT NOT NULL,
                applied_at  VARCHAR(64) NOT NULL
            )
        """))


def get_applied_migrations(engine: Engine) -> list[str]:
    _ensure_migrations_table(engine)
    with engine.connect() as conn:
        rows = conn.execute(text("SELECT version FROM schema_migrations ORDER BY version")).fetchall()
    return [r[0] for r in rows]


def run_migrations(
    engine: Engine,
    migrations: list[Migration] | None = None,
    backup_dir: Path | None = None,
) -> list[str]:
    """Run all pending migrations safely and return newly applied version IDs."""
    migration_list = migrations if migrations is not None else MIGRATIONS
    _ensure_migrations_table(engine)
    applied = set(get_applied_migrations(engine))
    pending = [m for m in migration_list if m.version not in applied]

    if not pending:
        return []

    # Back up file-based SQLite DB before applying pending migrations
    db_file = engine.url.database
    if db_file and db_file != ":memory:":
        backup_sqlite_db(Path(db_file), backup_dir=backup_dir)

    newly_applied: list[str] = []
    for mig in pending:
        try:
            logger.info("Applying migration %s: %s", mig.version, mig.description)
            mig.upgrade(engine)
            with engine.begin() as conn:
                conn.execute(
                    text(
                        "INSERT INTO schema_migrations (version, description, applied_at) "
                        "VALUES (:v, :d, :t)"
                    ),
                    {"v": mig.version, "d": mig.description, "t": _utcnow_iso()},
                )
            newly_applied.append(mig.version)
            logger.info("Migration %s applied successfully.", mig.version)
        except Exception as exc:
            logger.error("Migration %s failed: %s", mig.version, exc)
            raise MigrationError(f"Migration {mig.version} failed: {exc}") from exc

    return newly_applied


def verify_database_integrity(engine: Engine) -> dict[str, object]:
    """Verify foreign keys, required tables/columns, unique equipment IDs, and migration state."""
    inspector = inspect(engine)
    required_tables = {"equipment", "telemetry", "alerts", "predictions", "schema_migrations"}
    existing_tables = set(inspector.get_table_names())
    missing_tables = sorted(required_tables - existing_tables)
    if missing_tables:
        raise MigrationError(f"Missing required database tables: {missing_tables}")

    required_columns = {
        "equipment": {"equipment_id", "name", "rated_voltage", "status"},
        "telemetry": {"equipment_id", "source", "voltage_v", "current_a", "power_w", "temperature_c"},
        "alerts":    {"alert_id", "equipment_id", "status", "acknowledged_at", "resolved_at"},
    }
    for tbl, req_cols in required_columns.items():
        actual_cols = set(_get_table_columns(engine, tbl).keys())
        missing_cols = sorted(req_cols - actual_cols)
        if missing_cols:
            raise MigrationError(f"Table '{tbl}' missing required columns: {missing_cols}")

    with engine.connect() as conn:
        if conn.execute(text("PRAGMA quick_check")).scalar() != "ok":
            raise MigrationError("SQLite check failed")
        fk_violations = conn.execute(text("PRAGMA foreign_key_check")).fetchall()
        if fk_violations:
            raise MigrationError(f"Foreign key integrity violations detected: {len(fk_violations)}")

        dup_eq = conn.execute(
            text(
                "SELECT equipment_id, COUNT(*) FROM equipment "
                "GROUP BY equipment_id HAVING COUNT(*) > 1"
            )
        ).fetchall()
        if dup_eq:
            raise MigrationError(f"Duplicate equipment_id rows detected: {[r[0] for r in dup_eq]}")

    applied = get_applied_migrations(engine)
    return {
        "status": "ok",
        "tables": sorted(existing_tables),
        "applied_migrations": applied,
        "foreign_key_violations": 0,
    }
