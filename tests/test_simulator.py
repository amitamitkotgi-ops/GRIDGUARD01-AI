"""
tests/test_simulator.py
=========================
WHAT:  Unit tests for the telemetry simulator.
"""

from __future__ import annotations

import sys
sys.path.insert(0, '.')
import pytest


class TestScenarios:
    def test_all_six_scenarios_exist(self):
        from simulator.scenarios import ALL_SCENARIOS
        expected = {"NORMAL", "HIGH_CURRENT", "HIGH_TEMPERATURE",
                    "VOLTAGE_DROP", "POWER_SPIKE", "EQUIPMENT_DEGRADATION"}
        assert set(ALL_SCENARIOS.keys()) == expected

    def test_scenario_params_have_required_fields(self):
        from simulator.scenarios import ALL_SCENARIOS
        for name, s in ALL_SCENARIOS.items():
            assert s.voltage_mean > 0, f"{name}: voltage_mean must be positive"
            assert s.current_mean >= 0, f"{name}: current_mean must be non-negative"
            assert s.temperature_mean > 0, f"{name}: temperature_mean must be positive"

    def test_normal_scenario_voltage_near_12v(self):
        from simulator.scenarios import SCENARIO_NORMAL
        assert 11.0 <= SCENARIO_NORMAL.voltage_mean <= 13.0

    def test_degradation_has_positive_drift(self):
        from simulator.scenarios import SCENARIO_EQUIPMENT_DEGRADATION
        assert SCENARIO_EQUIPMENT_DEGRADATION.current_drift_per_step > 0
        assert SCENARIO_EQUIPMENT_DEGRADATION.temperature_drift_per_step > 0


class TestGenerateReading:
    def test_returns_valid_telemetry_dict(self):
        import random
        random.seed(42)
        from simulator.scenarios import SCENARIO_NORMAL
        from simulator.sensor_simulator import generate_reading
        reading, energy = generate_reading(SCENARIO_NORMAL, 0.0, 5.0, 0)
        assert 0 <= reading["voltage_v"] <= 30
        assert 0 <= reading["current_a"] <= 20
        assert reading["power_w"] >= 0
        assert -20 <= reading["temperature_c"] <= 150
        assert reading["energy_wh"] >= 0
        assert "timestamp" in reading
        assert "device_id" in reading
        assert "equipment_id" in reading

    def test_energy_accumulates(self):
        import random
        random.seed(0)
        from simulator.scenarios import SCENARIO_NORMAL
        from simulator.sensor_simulator import generate_reading
        _, energy1 = generate_reading(SCENARIO_NORMAL, 0.0,  5.0, 0)
        _, energy2 = generate_reading(SCENARIO_NORMAL, energy1, 5.0, 1)
        assert energy2 >= energy1   # Energy always increases

    def test_degradation_drift_increases_current(self):
        from simulator.scenarios import SCENARIO_EQUIPMENT_DEGRADATION
        # Mean current at step 0 vs step 100 should be higher at step 100
        mean_step0   = SCENARIO_EQUIPMENT_DEGRADATION.current_mean
        mean_step100 = (SCENARIO_EQUIPMENT_DEGRADATION.current_mean +
                        SCENARIO_EQUIPMENT_DEGRADATION.current_drift_per_step * 100)
        assert mean_step100 > mean_step0


    def test_generate_reading_includes_simulator_source(self):
        from simulator.sensor_simulator import generate_reading
        from simulator.scenarios import SCENARIO_NORMAL
        reading, _ = generate_reading(SCENARIO_NORMAL, 0.0, 5.0, 0)
        assert reading["source"] == "simulator"


class TestGenerateDataset:
    def test_generates_correct_number_of_rows(self, tmp_path):
        from simulator.generate_dataset import generate_dataset
        import csv
        outfile = str(tmp_path / "test_dataset.csv")
        generate_dataset(total_rows=60, output_path=outfile, seed=1)
        with open(outfile, newline="") as f:
            rows = list(csv.DictReader(f))
        assert len(rows) == 60   # 60 / 6 scenarios = 10 each

    def test_csv_has_required_columns(self, tmp_path):
        from simulator.generate_dataset import generate_dataset, CSV_COLUMNS
        import csv
        outfile = str(tmp_path / "test_cols.csv")
        generate_dataset(total_rows=12, output_path=outfile, seed=2)
        with open(outfile, newline="") as f:
            reader = csv.DictReader(f)
            header = reader.fieldnames
        for col in CSV_COLUMNS:
            assert col in header
