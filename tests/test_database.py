"""
tests/test_database.py
========================
WHAT:  Unit tests for the database layer — models, init_db, and CRUD.
"""

from __future__ import annotations

import pytest
from datetime import datetime, timezone
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import sessionmaker

from backend.database.database import Base
from backend.database.models import Alert, Equipment, Prediction, Telemetry

TEST_URL = "sqlite:///./test_db_layer.db"
engine = create_engine(TEST_URL, connect_args={"check_same_thread": False})
Session = sessionmaker(bind=engine)


@pytest.fixture(scope="module", autouse=True)
def create_tables():
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)
    engine.dispose()               # release SQLite file lock before deleting
    import os
    try:
        os.remove("test_db_layer.db")
    except Exception:
        pass


@pytest.fixture
def db():
    session = Session()
    yield session
    session.rollback()
    session.close()


def _now():
    return datetime.now(timezone.utc)


class TestTablesExist:
    def test_all_tables_created(self):
        inspector = inspect(engine)
        tables = set(inspector.get_table_names())
        assert {"equipment", "telemetry", "alerts", "predictions"}.issubset(tables)


class TestEquipmentModel:
    def test_insert_and_query(self, db):
        eq = Equipment(
            equipment_id="TEST_EQ_1",
            name="Test Motor",
            device_id="ESP32_T1",
            equipment_type="DC_MOTOR",
            rated_voltage=12.0,
            status="active",
            created_at=_now(),
            updated_at=_now(),
        )
        db.add(eq)
        db.commit()
        result = db.query(Equipment).filter_by(equipment_id="TEST_EQ_1").first()
        assert result is not None
        assert result.name == "Test Motor"
        assert result.rated_voltage == 12.0

    def test_defaults(self, db):
        eq = Equipment(
            equipment_id="TEST_EQ_DEFAULTS",
            name="Default Motor",
            created_at=_now(),
            updated_at=_now(),
        )
        db.add(eq)
        db.commit()
        result = db.query(Equipment).filter_by(equipment_id="TEST_EQ_DEFAULTS").first()
        assert result.status == "active"
        assert result.equipment_type == "DC_MOTOR"


class TestTelemetryModel:
    def test_insert_and_query(self, db):
        # Ensure equipment exists
        if not db.query(Equipment).filter_by(equipment_id="TEL_EQ").first():
            db.add(Equipment(equipment_id="TEL_EQ", name="T", created_at=_now(), updated_at=_now()))
            db.commit()

        tel = Telemetry(
            timestamp=_now(),
            device_id="ESP32_T",
            equipment_id="TEL_EQ",
            voltage_v=12.0,
            current_a=1.5,
            power_w=18.0,
            temperature_c=35.0,
            energy_wh=0.025,
            status="normal",
            received_at=_now(),
        )
        db.add(tel)
        db.commit()
        result = db.query(Telemetry).filter_by(equipment_id="TEL_EQ").first()
        assert result is not None
        assert result.voltage_v == 12.0
        assert result.status == "normal"


class TestAlertModel:
    def test_insert_and_query(self, db):
        if not db.query(Equipment).filter_by(equipment_id="ALT_EQ").first():
            db.add(Equipment(equipment_id="ALT_EQ", name="A", created_at=_now(), updated_at=_now()))
            db.commit()

        alert = Alert(
            alert_id="TEST-ALERT-001",
            equipment_id="ALT_EQ",
            timestamp=_now(),
            alert_type="HIGH_TEMPERATURE",
            severity="WARNING",
            message="Test alert",
            status="OPEN",
            is_active=True,
        )
        db.add(alert)
        db.commit()
        result = db.query(Alert).filter_by(alert_id="TEST-ALERT-001").first()
        assert result is not None
        assert result.severity == "WARNING"
        assert result.is_active is True
