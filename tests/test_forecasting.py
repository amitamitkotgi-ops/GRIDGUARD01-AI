"""
tests/test_forecasting.py
==========================
WHAT:  Unit tests for the energy forecasting module.
"""

from __future__ import annotations

import pytest
import sys
sys.path.insert(0, '.')


class TestEWMAModel:
    def test_compute_ewma_single_value(self):
        from ai_models.energy_forecasting.model import compute_ewma
        assert compute_ewma([0.025]) == pytest.approx(0.025)

    def test_compute_ewma_multiple_values(self):
        from ai_models.energy_forecasting.model import compute_ewma
        # With alpha=1.0, result should be the last value
        result = compute_ewma([0.020, 0.025, 0.030], alpha=1.0)
        assert result == pytest.approx(0.030)

    def test_compute_ewma_empty(self):
        from ai_models.energy_forecasting.model import compute_ewma
        assert compute_ewma([]) == 0.0

    def test_forecast_next_hour_insufficient_data(self):
        from ai_models.energy_forecasting.model import forecast_next_hour_wh
        assert forecast_next_hour_wh([0.025]) is None   # only 1 value, need 3

    def test_forecast_next_hour_realistic(self):
        from ai_models.energy_forecasting.model import forecast_next_hour_wh
        # 18W at 5s interval → 18 × (5/3600) = 0.025 Wh per reading
        # × 720 steps/hour = 18 Wh
        increments = [0.025] * 10
        result = forecast_next_hour_wh(increments)
        assert result is not None
        assert result == pytest.approx(18.0, rel=0.01)


class TestForecastEnergy:
    def test_insufficient_readings(self):
        from ai_models.energy_forecasting.predict import forecast_energy
        result = forecast_energy([])
        assert result["predicted_energy_wh"] is None
        assert "Insufficient" in result["confidence_note"]

    def test_sufficient_readings_returns_forecast(self):
        from ai_models.energy_forecasting.predict import forecast_energy
        readings = [{"power_w": 18.0, "energy_wh": float(i) * 0.025} for i in range(10)]
        result = forecast_energy(readings)
        assert result["predicted_energy_wh"] is not None
        assert result["predicted_energy_wh"] > 0
        assert result["readings_used"] == 10
        assert "forecast_timestamp" in result

    def test_result_has_all_required_keys(self):
        from ai_models.energy_forecasting.predict import forecast_energy
        readings = [{"power_w": 20.0, "energy_wh": 0.1}] * 5
        result = forecast_energy(readings)
        for key in ["forecast_timestamp", "predicted_energy_wh",
                    "confidence_note", "readings_used", "method", "prototype_note"]:
            assert key in result
