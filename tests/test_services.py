"""
tests/test_services.py
=======================
WHAT:  Unit tests for backend services (alert engine, data processor, health).
"""

from __future__ import annotations

import sys
sys.path.insert(0, '.')
import pytest


class TestDataProcessor:
    def test_calculate_power(self):
        from backend.services.data_processor import calculate_power
        assert calculate_power(12.0, 1.5) == pytest.approx(18.0)
        assert calculate_power(0.0, 5.0) == pytest.approx(0.0)

    def test_calculate_energy_increment(self):
        from backend.services.data_processor import calculate_energy_increment
        # 18W × 5s / 3600 = 0.025 Wh
        result = calculate_energy_increment(18.0, 5.0)
        assert result == pytest.approx(0.025, rel=0.01)

    def test_calculate_energy_zero_interval(self):
        from backend.services.data_processor import calculate_energy_increment
        assert calculate_energy_increment(100.0, 0) == 0.0

    def test_sanitise_status_normal(self):
        from backend.services.data_processor import sanitise_status
        assert sanitise_status("normal") == "normal"
        assert sanitise_status("NORMAL") == "normal"
        assert sanitise_status(None) == "normal"
        assert sanitise_status("garbage") == "normal"

    def test_sanitise_status_warning(self):
        from backend.services.data_processor import sanitise_status
        assert sanitise_status("warning") == "warning"
        assert sanitise_status("WARNING") == "warning"


class TestAlertEngine:
    def test_thresholds_loaded(self):
        from backend.services.alert_engine import _THRESHOLDS
        assert "temperature" in _THRESHOLDS
        assert "current" in _THRESHOLDS
        assert "voltage" in _THRESHOLDS
        assert "power" in _THRESHOLDS

    def test_make_alert_id_unique(self):
        from backend.services.alert_engine import _make_alert_id
        ids = {_make_alert_id() for _ in range(20)}
        assert len(ids) == 20   # All unique


class TestHealthScoring:
    def test_healthy_score_is_100(self):
        from ai_models.predictive_maintenance.predict import predict_health
        readings = [{"voltage_v": 12.0, "current_a": 1.5,
                     "power_w": 18.0, "temperature_c": 35.0, "energy_wh": 0.1}] * 5
        result = predict_health(readings)
        assert result["health_score"] == 100.0
        assert result["risk_level"] == "LOW"
        assert result["risk_factors"] == []

    def test_high_temp_reduces_score(self):
        from ai_models.predictive_maintenance.predict import predict_health
        readings = [{"voltage_v": 12.0, "current_a": 1.5,
                     "power_w": 18.0, "temperature_c": 80.0, "energy_wh": 0.1}] * 5
        result = predict_health(readings)
        assert result["health_score"] < 100.0
        assert len(result["risk_factors"]) > 0

    def test_get_risk_level(self):
        from ai_models.predictive_maintenance.model import get_risk_level
        assert get_risk_level(95) == "LOW"
        assert get_risk_level(70) == "MEDIUM"
        assert get_risk_level(50) == "HIGH"
        assert get_risk_level(30) == "CRITICAL"

    def test_empty_readings_returns_unknown(self):
        from ai_models.predictive_maintenance.predict import predict_health
        result = predict_health([])
        assert result["risk_level"] == "UNKNOWN"
        assert result["health_score"] is None
