"""
tests/test_data_quality.py
==========================
Unit and integration tests for the Sensor Data Quality Engine.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.database.database import Base
from backend.database.models import Equipment, Telemetry
from backend.services.data_quality import evaluate_telemetry_quality


def _base_reading(now: datetime, **overrides) -> dict:
    data = {
        "timestamp": now,
        "device_id": "ESP32_001",
        "equipment_id": "MOTOR_001",
        "source": "hardware",
        "voltage_v": 12.0,
        "current_a": 1.5,
        "power_w": 18.0,
        "temperature_c": 35.0,
        "energy_wh": 0.05,
    }
    data.update(overrides)
    return data


class TestDataQualityEngine:
    def test_valid_reading(self):
        now = datetime.now(timezone.utc)
        res = evaluate_telemetry_quality(_base_reading(now), now=now)
        assert res.quality_status == "VALID"
        assert res.quality_score == 100.0
        assert res.quality_flags == []
        assert res.missing_fields == []
        assert res.invalid_fields == []
        assert res.stale_status == "FRESH"
        assert res.power_consistency_status == "CONSISTENT"
        assert res.source == "hardware"

    def test_zero_current_is_valid_not_missing(self):
        now = datetime.now(timezone.utc)
        res = evaluate_telemetry_quality(
            _base_reading(now, current_a=0.0, power_w=0.0),
            now=now,
        )
        assert res.quality_status == "VALID"
        assert res.missing_fields == []
        assert res.power_consistency_status == "CONSISTENT"

    def test_missing_temperature_is_warning_not_zeroed(self):
        now = datetime.now(timezone.utc)
        res = evaluate_telemetry_quality(
            _base_reading(now, temperature_c=None),
            now=now,
        )
        assert res.quality_status == "WARNING"
        assert "temperature_c" in res.missing_fields
        assert "MISSING_TEMPERATURE_C" in res.quality_flags
        assert res.power_consistency_status == "CONSISTENT"

    def test_missing_voltage_is_invalid_and_skips_power_check(self):
        now = datetime.now(timezone.utc)
        res = evaluate_telemetry_quality(
            _base_reading(now, voltage_v=None),
            now=now,
        )
        assert res.quality_status == "INVALID"
        assert "voltage_v" in res.missing_fields
        assert "MISSING_VOLTAGE_V" in res.quality_flags
        assert res.power_consistency_status == "SKIPPED_MISSING_INPUTS"

    def test_negative_and_out_of_range_values(self):
        now = datetime.now(timezone.utc)
        res = evaluate_telemetry_quality(
            _base_reading(now, voltage_v=-1.0, current_a=25.0),
            now=now,
        )
        assert res.quality_status == "INVALID"
        assert "voltage_v" in res.invalid_fields
        assert "current_a" in res.invalid_fields
        assert "OUT_OF_RANGE_VOLTAGE_V" in res.quality_flags
        assert "OUT_OF_RANGE_CURRENT_A" in res.quality_flags
        assert res.power_consistency_status == "INVALID_INPUTS"

    def test_disconnected_ds18b20_sentinel_flagged(self):
        now = datetime.now(timezone.utc)
        res = evaluate_telemetry_quality(
            _base_reading(now, temperature_c=-127.0),
            now=now,
        )
        assert res.quality_status == "INVALID"
        assert "temperature_c" in res.invalid_fields
        assert "DISCONNECTED_SENSOR_TEMPERATURE" in res.quality_flags

    def test_nan_and_infinity_rejected(self):
        now = datetime.now(timezone.utc)
        res = evaluate_telemetry_quality(
            _base_reading(now, voltage_v=float("nan"), current_a=float("inf")),
            now=now,
        )
        assert res.quality_status == "INVALID"
        assert "NON_FINITE_VOLTAGE_V" in res.quality_flags
        assert "NON_FINITE_CURRENT_A" in res.quality_flags

    def test_stale_timestamp(self):
        now = datetime.now(timezone.utc)
        old_ts = now - timedelta(minutes=5)
        res = evaluate_telemetry_quality(_base_reading(now, timestamp=old_ts), now=now)
        assert res.quality_status == "WARNING"
        assert res.stale_status == "STALE"
        assert "STALE_TIMESTAMP" in res.quality_flags

    def test_future_timestamp(self):
        now = datetime.now(timezone.utc)
        future_ts = now + timedelta(minutes=5)
        res = evaluate_telemetry_quality(_base_reading(now, timestamp=future_ts), now=now)
        assert res.quality_status == "WARNING"
        assert res.stale_status == "FUTURE"
        assert "FUTURE_TIMESTAMP" in res.quality_flags

    def test_duplicate_reading_detection(self):
        engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
        Base.metadata.create_all(bind=engine)
        SessionLocal = sessionmaker(bind=engine)
        db = SessionLocal()
        try:
            now = datetime.now(timezone.utc)
            db.add(Equipment(equipment_id="MOTOR_001", name="Test Motor", created_at=now, updated_at=now))
            db.commit()

            first = evaluate_telemetry_quality(_base_reading(now), db=db, now=now)
            assert first.duplicate_status == "UNIQUE"

            db.add(
                Telemetry(
                    timestamp=now,
                    device_id="ESP32_001",
                    equipment_id="MOTOR_001",
                    source="hardware",
                    voltage_v=12.0,
                    current_a=1.5,
                    power_w=18.0,
                    temperature_c=35.0,
                    energy_wh=0.05,
                    status="normal",
                    received_at=now,
                )
            )
            db.commit()

            dup = evaluate_telemetry_quality(_base_reading(now), db=db, now=now)
            assert dup.duplicate_status == "DUPLICATE"
            assert evaluate_telemetry_quality(_base_reading(now, source="simulator"), db=db, now=now).duplicate_status == "UNIQUE"
            assert "DUPLICATE_TIMESTAMP" in dup.quality_flags
            assert dup.quality_status == "WARNING"
        finally:
            db.close()
            engine.dispose()

    def test_incorrect_reported_power_flagged(self):
        now = datetime.now(timezone.utc)
        # Expected 12.0 * 1.5 = 18.0 W, reported 40.0 W
        res = evaluate_telemetry_quality(_base_reading(now, power_w=40.0), now=now)
        assert res.quality_status == "WARNING"
        assert res.power_consistency_status == "INCONSISTENT"
        assert "POWER_INCONSISTENCY" in res.quality_flags

    def test_simulator_vs_hardware_source_preserved(self):
        now = datetime.now(timezone.utc)
        hw = evaluate_telemetry_quality(_base_reading(now, source="hardware"), now=now)
        sim = evaluate_telemetry_quality(_base_reading(now, source="simulator"), now=now)
        assert hw.source == "hardware"
        assert sim.source == "simulator"
