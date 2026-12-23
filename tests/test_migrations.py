"""
tests/test_migrations.py
========================
Tests for safe, idempotent SQLite migrations, backup creation,
data preservation, nullable temperature migration, foreign keys,
and failure handling using isolated temporary databases.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text

from backend.database.init_db import init_db
from backend.database.migrations import (
    MIGRATIONS,
    Migration,
    MigrationError,
    get_applied_migrations,
    run_migrations,
    verify_database_integrity,
)


def _create_legacy_sqlite_db(db_path: Path) -> None:
    """Create a pre-Phase 2 SQLite database with legacy schema and sample rows."""
    conn = sqlite3.connect(str(db_path))
    try:
        conn.executescript("""
            PRAGMA foreign_keys=ON;
            CREATE TABLE equipment (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                equipment_id VARCHAR(64) NOT NULL UNIQUE,
                name VARCHAR(128) NOT NULL,
                device_id VARCHAR(64),
                equipment_type VARCHAR(64) NOT NULL,
                rated_voltage FLOAT NOT NULL,
                status VARCHAR(32) NOT NULL,
                created_at DATETIME NOT NULL,
                updated_at DATETIME NOT NULL
            );
            CREATE TABLE telemetry (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp DATETIME NOT NULL,
                device_id VARCHAR(64) NOT NULL,
                equipment_id VARCHAR(64) NOT NULL REFERENCES equipment(equipment_id),
                voltage_v FLOAT NOT NULL,
                current_a FLOAT NOT NULL,
                power_w FLOAT NOT NULL,
                temperature_c FLOAT NOT NULL,
                energy_wh FLOAT NOT NULL,
                status VARCHAR(32) NOT NULL,
                received_at DATETIME NOT NULL
            );
            CREATE TABLE alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                alert_id VARCHAR(64) NOT NULL UNIQUE,
                equipment_id VARCHAR(64) NOT NULL REFERENCES equipment(equipment_id),
                timestamp DATETIME NOT NULL,
                alert_type VARCHAR(64) NOT NULL,
                severity VARCHAR(16) NOT NULL,
                message TEXT NOT NULL,
                status VARCHAR(16) NOT NULL,
                is_active BOOLEAN NOT NULL,
                telemetry_id INTEGER REFERENCES telemetry(id)
            );
            CREATE TABLE predictions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                equipment_id VARCHAR(64) NOT NULL REFERENCES equipment(equipment_id),
                timestamp DATETIME NOT NULL,
                prediction_type VARCHAR(32) NOT NULL
            );

            INSERT INTO equipment (equipment_id, name, device_id, equipment_type, rated_voltage, status, created_at, updated_at)
            VALUES ('MOTOR_001', 'Legacy DC Motor', 'ESP32_001', 'DC_MOTOR', 12.0, 'active', '2026-01-01 00:00:00', '2026-01-01 00:00:00');

            INSERT INTO telemetry (timestamp, device_id, equipment_id, voltage_v, current_a, power_w, temperature_c, energy_wh, status, received_at)
            VALUES ('2026-01-01 00:00:00', 'ESP32_001', 'MOTOR_001', 12.1, 1.5, 18.15, 35.2, 0.025, 'normal', '2026-01-01 00:00:01');

            INSERT INTO alerts (alert_id, equipment_id, timestamp, alert_type, severity, message, status, is_active, telemetry_id)
            VALUES ('ALT-LEGACY-01', 'MOTOR_001', '2026-01-01 00:00:01', 'HIGH_TEMPERATURE', 'WARNING', 'Legacy alert', 'OPEN', 1, 1);
        """)
        conn.commit()
    finally:
        conn.close()


class TestSafeMigrations:
    def test_migrate_legacy_schema_preserves_data_and_creates_backup(self, tmp_path):
        db_path = tmp_path / "legacy.db"
        _create_legacy_sqlite_db(db_path)

        engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
        try:
            applied = run_migrations(engine, backup_dir=tmp_path / "backups")
            assert len(applied) == len(MIGRATIONS)

            # Backup created
            backups = list((tmp_path / "backups").glob("legacy_*.db"))
            assert len(backups) == 1

            # Verify MOTOR_001, telemetry, and alerts preserved
            with engine.connect() as conn:
                eq = conn.execute(text("SELECT equipment_id, name FROM equipment")).fetchall()
                assert eq == [("MOTOR_001", "Legacy DC Motor")]

                tel = conn.execute(text("SELECT voltage_v, source, temperature_c FROM telemetry")).fetchall()
                assert tel == [(12.1, "simulator", 35.2)]

                al = conn.execute(text("SELECT alert_id, status, acknowledged_at FROM alerts")).fetchall()
                assert al == [("ALT-LEGACY-01", "OPEN", None)]

                # Nullable temperature_c works after rebuild
                conn.execute(text(
                    "INSERT INTO telemetry (timestamp, device_id, equipment_id, source, voltage_v, current_a, power_w, temperature_c, energy_wh, status, received_at) "
                    "VALUES ('2026-01-01 00:05:00', 'ESP32_001', 'MOTOR_001', 'hardware', 12.0, 1.0, 12.0, NULL, 0.03, 'normal', '2026-01-01 00:05:01')"
                ))
                conn.commit()

            integrity = verify_database_integrity(engine)
            assert integrity["status"] == "ok"
            assert integrity["foreign_key_violations"] == 0
        finally:
            engine.dispose()

    def test_idempotent_rerun_and_current_schema(self, tmp_path):
        db_path = tmp_path / "current.db"
        engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
        try:
            init_db(target_engine=engine)
            versions_first = get_applied_migrations(engine)
            assert versions_first == [m.version for m in MIGRATIONS]

            # Running migrations a second time is a no-op
            second = run_migrations(engine)
            assert second == []
        finally:
            engine.dispose()

    def test_foreign_keys_enabled_on_sqlite_connection(self, tmp_path):
        db_path = tmp_path / "fk_check.db"
        engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
        try:
            init_db(target_engine=engine)
            with engine.connect() as conn:
                fk_on = conn.execute(text("PRAGMA foreign_keys")).scalar()
                assert fk_on == 1
        finally:
            engine.dispose()

    def test_migration_failure_raises_and_does_not_record_version(self, tmp_path):
        db_path = tmp_path / "fail.db"
        engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
        try:
            def _bad_upgrade(_eng):
                raise RuntimeError("simulated migration failure")

            bad_mig = Migration(
                version="999_broken",
                description="Broken migration",
                upgrade=_bad_upgrade,
            )
            with pytest.raises(MigrationError, match="999_broken"):
                run_migrations(engine, migrations=[bad_mig])

            assert "999_broken" not in get_applied_migrations(engine)
        finally:
            engine.dispose()
