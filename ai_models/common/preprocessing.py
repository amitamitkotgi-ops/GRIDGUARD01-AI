"""
ai_models/common/preprocessing.py
====================================
WHAT:  Shared data preprocessing utilities used by all three AI models.

WHY:   Centralising preprocessing means every model uses identical feature
       scaling and cleaning.  If the preprocessing changes, only one file
       needs updating.

HOW:   Import the functions you need:
           from ai_models.common.preprocessing import scale_features, extract_feature_array
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.preprocessing import StandardScaler


# ---------------------------------------------------------------------------
# Feature columns used by all models
# ---------------------------------------------------------------------------
# These are the five raw sensor columns that every model is trained on.
# The order matters — it must be the same at training time and inference time.
FEATURE_COLUMNS: list[str] = [
    "voltage_v",
    "current_a",
    "power_w",
    "temperature_c",
    "energy_wh",
]


def validate_feature_columns(df: pd.DataFrame) -> None:
    """Raise ValueError if any required feature column is missing.

    Args:
        df: DataFrame to check.

    Raises:
        ValueError: With a message listing the missing columns.
    """
    missing = [col for col in FEATURE_COLUMNS if col not in df.columns]
    if missing:
        raise ValueError(
            f"DataFrame is missing required feature columns: {missing}. "
            f"Expected: {FEATURE_COLUMNS}"
        )


def extract_feature_array(df: pd.DataFrame) -> np.ndarray:
    """Extract the feature columns as a NumPy array ready for sklearn.

    Args:
        df: DataFrame that must contain all FEATURE_COLUMNS.

    Returns:
        2D NumPy array of shape (n_samples, n_features).
    """
    validate_feature_columns(df)
    return df[FEATURE_COLUMNS].values.astype(np.float64)


def fit_scaler(X: np.ndarray) -> StandardScaler:
    """Fit a StandardScaler on training data and return it.

    StandardScaler transforms each feature to zero mean and unit variance.
    This is important for Isolation Forest because the algorithm is
    sensitive to the relative scales of different features.

    Args:
        X: Training feature array of shape (n_samples, n_features).

    Returns:
        Fitted StandardScaler.
    """
    scaler = StandardScaler()
    scaler.fit(X)
    return scaler


def scale_features(X: np.ndarray, scaler: StandardScaler) -> np.ndarray:
    """Apply a pre-fitted scaler to a feature array.

    Args:
        X:      Feature array to transform.
        scaler: A previously fitted StandardScaler.

    Returns:
        Scaled feature array of the same shape.
    """
    return scaler.transform(X)


def reading_to_dataframe(reading: dict) -> pd.DataFrame:
    """Convert a single telemetry reading dict into a one-row DataFrame.

    Used at inference time to convert an incoming telemetry payload into
    the format expected by the model.

    Args:
        reading: Dict with at least the keys in FEATURE_COLUMNS.

    Returns:
        One-row DataFrame with FEATURE_COLUMNS as columns.
    """
    row = {col: [reading.get(col, 0.0)] for col in FEATURE_COLUMNS}
    return pd.DataFrame(row)
