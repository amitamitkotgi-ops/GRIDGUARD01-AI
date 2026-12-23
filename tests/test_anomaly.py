"""
tests/test_anomaly.py
======================
WHAT:  Unit tests for anomaly detection model and service.
"""

from __future__ import annotations

import pytest
import sys
sys.path.insert(0, '.')


class TestAnomalyModel:
    def test_interpret_score_normal(self):
        from ai_models.anomaly_detection.model import interpret_score
        cls, sev = interpret_score(-0.40)  # above warning threshold
        assert cls == "NORMAL"
        assert sev == "NORMAL"

    def test_interpret_score_warning(self):
        from ai_models.anomaly_detection.model import interpret_score
        cls, sev = interpret_score(-0.65)
        assert cls == "ANOMALY"
        assert sev == "WARNING"

    def test_interpret_score_critical(self):
        from ai_models.anomaly_detection.model import interpret_score
        cls, sev = interpret_score(-0.75)
        assert cls == "ANOMALY"
        assert sev == "CRITICAL"

    def test_build_model_returns_isolation_forest(self):
        from ai_models.anomaly_detection.model import build_model
        from sklearn.ensemble import IsolationForest
        model = build_model()
        assert isinstance(model, IsolationForest)


class TestAnomalyPredict:
    def test_predict_returns_dict_with_required_keys(self):
        import ai_models.anomaly_detection.predict as ap
        ap._bundle = None  # force fresh load
        from ai_models.anomaly_detection.predict import predict_anomaly
        result = predict_anomaly({
            "voltage_v": 12.0, "current_a": 1.5,
            "power_w": 18.0, "temperature_c": 35.0, "energy_wh": 0.025
        })
        assert "anomaly_score" in result
        assert "classification" in result
        assert "severity" in result
        assert "model_available" in result

    def test_predict_normal_reading(self):
        import ai_models.anomaly_detection.predict as ap
        ap._bundle = None
        from ai_models.anomaly_detection.predict import predict_anomaly
        result = predict_anomaly({
            "voltage_v": 12.0, "current_a": 1.5,
            "power_w": 18.0, "temperature_c": 35.0, "energy_wh": 0.025
        })
        assert result["model_available"] is True
        assert result["classification"] == "NORMAL"

    def test_predict_extreme_reading_is_anomaly(self):
        import ai_models.anomaly_detection.predict as ap
        ap._bundle = None
        from ai_models.anomaly_detection.predict import predict_anomaly
        result = predict_anomaly({
            "voltage_v": 5.0, "current_a": 18.0,
            "power_w": 90.0, "temperature_c": 140.0, "energy_wh": 100.0
        })
        assert result["classification"] == "ANOMALY"
