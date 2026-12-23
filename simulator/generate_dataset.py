"""
simulator/generate_dataset.py
==============================
WHAT:  Generates a CSV dataset of synthetic telemetry covering all six
       operating scenarios.

WHY:   - Provides sample data for hackathon demonstrations.
       - Gives the ML models (Phase 7–9) enough data to train on without
         requiring real hardware or a long simulation run.
       - Documents what realistic sensor values look like per scenario.

HOW:   Run from the project root:
           python -m simulator.generate_dataset

       Writes to:  data/sample/sample_telemetry.csv

       Options (command-line arguments):
           --rows    Total number of rows to generate (default: 1200)
                     ~200 rows per scenario for a balanced dataset.
           --output  Output CSV path (default: data/sample/sample_telemetry.csv)
           --seed    Random seed for reproducibility (default: 42)
"""

from __future__ import annotations

import argparse
import csv
import os
import random
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from simulator.scenarios import ALL_SCENARIOS, ScenarioParams

# Default output path
DEFAULT_OUTPUT = os.path.join(
    os.path.dirname(__file__), "..", "data", "sample", "sample_telemetry.csv"
)

# CSV column order — matches the TelemetryCreate schema exactly
CSV_COLUMNS = [
    "timestamp",
    "device_id",
    "equipment_id",
    "voltage_v",
    "current_a",
    "power_w",
    "temperature_c",
    "energy_wh",
    "status",
    "scenario",    # Extra column for ML labelling (not part of the API schema)
]


def generate_rows_for_scenario(
    scenario: ScenarioParams,
    num_rows: int,
    start_time: datetime,
    interval_seconds: float = 5.0,
    device_id: str = "ESP32_001",
    equipment_id: str = "MOTOR_001",
) -> list[dict]:
    """Generate a list of telemetry row dicts for one scenario.

    Args:
        scenario:         The scenario to simulate.
        num_rows:         How many rows to generate.
        start_time:       Timestamp of the first row.
        interval_seconds: Seconds between readings.
        device_id:        Device identifier to write into the CSV.
        equipment_id:     Equipment identifier to write into the CSV.

    Returns:
        List of dicts, one per row.
    """
    rows = []
    cumulative_energy_wh = 0.0
    current_time = start_time

    for step in range(num_rows):
        # Apply drift for EQUIPMENT_DEGRADATION scenario
        current_mean = scenario.current_mean + (scenario.current_drift_per_step * step)
        temp_mean    = scenario.temperature_mean + (scenario.temperature_drift_per_step * step)

        # Cap at physical limits
        current_mean = min(current_mean, 20.0)
        temp_mean    = min(temp_mean, 150.0)

        # Gaussian noise
        voltage_v     = round(random.gauss(scenario.voltage_mean, scenario.voltage_noise / 2), 3)
        current_a     = round(random.gauss(current_mean,           scenario.current_noise / 2), 3)
        temperature_c = round(random.gauss(temp_mean,              scenario.temperature_noise / 2), 3)

        # Clamp
        voltage_v     = max(0.0, voltage_v)
        current_a     = max(0.0, current_a)
        temperature_c = max(-20.0, temperature_c)

        # Physics
        power_w             = round(voltage_v * current_a, 4)
        energy_increment_wh = round(power_w * (interval_seconds / 3600.0), 6)
        cumulative_energy_wh = round(cumulative_energy_wh + energy_increment_wh, 6)

        rows.append({
            "timestamp":     current_time.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "device_id":     device_id,
            "equipment_id":  equipment_id,
            "voltage_v":     voltage_v,
            "current_a":     current_a,
            "power_w":       power_w,
            "temperature_c": temperature_c,
            "energy_wh":     cumulative_energy_wh,
            "status":        scenario.label,
            "scenario":      scenario.name,
        })

        current_time += timedelta(seconds=interval_seconds)

    return rows


def generate_dataset(
    total_rows: int = 1200,
    output_path: str = DEFAULT_OUTPUT,
    seed: int = 42,
) -> str:
    """Generate the full sample dataset and write it to a CSV file.

    Rows are distributed evenly across all six scenarios and sorted by
    timestamp so the file looks like a real time-series recording.

    Args:
        total_rows:  Total number of rows across all scenarios.
        output_path: Path to write the CSV to.
        seed:        Random seed for reproducibility.

    Returns:
        The absolute path of the written file.
    """
    random.seed(seed)

    rows_per_scenario = total_rows // len(ALL_SCENARIOS)
    all_rows: list[dict] = []

    # Each scenario starts at a different point in time so the dataset
    # looks like a time-series recording that changes operating conditions.
    base_time = datetime(2026, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
    interval  = 5.0  # seconds between readings

    for i, (name, scenario) in enumerate(ALL_SCENARIOS.items()):
        # Start each scenario at consecutive time slots
        scenario_start = base_time + timedelta(
            seconds=i * rows_per_scenario * interval
        )
        rows = generate_rows_for_scenario(
            scenario=scenario,
            num_rows=rows_per_scenario,
            start_time=scenario_start,
            interval_seconds=interval,
        )
        all_rows.extend(rows)
        print(f"  Generated {len(rows):4d} rows for scenario: {name}")

    # Sort by timestamp
    all_rows.sort(key=lambda r: r["timestamp"])

    # Write CSV
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    with open(output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        writer.writerows(all_rows)

    abs_path = os.path.abspath(output_path)
    print(f"\nDataset written: {abs_path}")
    print(f"Total rows     : {len(all_rows)}")
    print(f"Scenarios      : {len(ALL_SCENARIOS)}")
    return abs_path


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Generate a synthetic telemetry CSV dataset for GridGuard AI."
    )
    parser.add_argument(
        "--rows",
        type=int,
        default=1200,
        help="Total number of rows to generate (default: 1200, ~200 per scenario).",
    )
    parser.add_argument(
        "--output",
        type=str,
        default=DEFAULT_OUTPUT,
        help="Output CSV path (default: data/sample/sample_telemetry.csv).",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Random seed for reproducibility (default: 42).",
    )
    args = parser.parse_args()

    print("GridGuard AI — Generating sample dataset")
    print(f"  Rows    : {args.rows}")
    print(f"  Output  : {args.output}")
    print(f"  Seed    : {args.seed}")
    print()

    generate_dataset(
        total_rows=args.rows,
        output_path=args.output,
        seed=args.seed,
    )
