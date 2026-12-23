"""
ai_models/common/feature_engineering.py
==========================================
WHAT:  Derived features that give the ML models additional signal beyond
       the five raw sensor readings.

WHY:   Raw sensor values alone may not capture subtle patterns.  For example,
       power_per_degree shows the relationship between electrical load and
       heat.  These derived features are computed from the raw ones, so no
       extra sensors are needed.

HOW:   add_derived_features() takes a DataFrame and adds columns in-place.
       Call it after loading raw data and before passing to the model.

NOTE:  Keep this simple.  Overly complex features on synthetic data can
       cause the model to overfit to the simulation rather than learning
       real motor behaviour.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def add_derived_features(df: pd.DataFrame) -> pd.DataFrame:
    """Add derived feature columns to a telemetry DataFrame.

    New columns added (all are safe to compute — division by zero is guarded):
        power_factor     — power_w / (voltage_v × current_a + epsilon)
                           Ideally 1.0 for a pure resistive DC load.
                           Deviates when readings are inconsistent.
        temp_per_watt    — temperature_c / (power_w + epsilon)
                           Thermal resistance proxy.  Rises when the motor
                           runs hotter than expected for the load.

    Args:
        df: DataFrame with at minimum voltage_v, current_a, power_w,
            temperature_c columns.

    Returns:
        The same DataFrame with new columns appended (modifies in-place
        and also returns it for method-chaining convenience).
    """
    epsilon = 1e-6   # Prevents division by zero

    # Power factor: how close is measured power to V×I ?
    vi_product = df["voltage_v"] * df["current_a"] + epsilon
    df["power_factor"] = (df["power_w"] / vi_product).clip(0.0, 2.0)

    # Thermal resistance proxy: temperature per watt of power
    df["temp_per_watt"] = df["temperature_c"] / (df["power_w"] + epsilon)

    return df


# ---------------------------------------------------------------------------
# Extended feature columns (raw + derived)
# ---------------------------------------------------------------------------
# Used by model training when derived features are included.
EXTENDED_FEATURE_COLUMNS: list[str] = [
    "voltage_v",
    "current_a",
    "power_w",
    "temperature_c",
    "energy_wh",
    "power_factor",
    "temp_per_watt",
]
