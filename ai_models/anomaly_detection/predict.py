"""
ai_models/anomaly_detection/predict.py
=========================================
WHAT:  Inference functions for the trained Isolation Forest model.

WHY:   Separating inference from training means the backend service only
       needs to import predict.py — it never touches training code.

HOW:   from ai_models.anomaly_detection.predict import predict_anomaly
       result = predict_anomaly({"voltage_v": 12.1, "current_a": 1.5, ...})

RETURNS:
       {
           "anomaly_score":      float,   # raw score (-1 to 0, more negative = anomalous)
           "classification":     str,     # "NORMAL" or "ANOMALY"
           "severity":           str,     # "NORMAL", "WARNING", or "CRITICAL"
           "model_available":    bool,    # False if model file not found
           "note":               str,     # human-readable caveat
       }
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

# Project root two levels up from this file
import sys
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from ai_models.common.feature_engineering import add_derived_features, EXTENDED_FEATURE_COLUMNS
from ai_models.common.model_loader import load_model
from ai_models.anomaly_detection.model import interpret_score
from backend.utils.logger import get_logger

logger = get_logger(__name__)

_MODEL_NAME     = "anomaly_detection"
_MODEL_FILENAME = "isolation_forest.joblib"

# Cached bundle — loaded once on first call, reused on subsequent calls
_bundle: dict | None = None


def _get_bundle() -> dict | None:
    """Return the cached model bundle, loading from disk if needed.

    Returns:
        Model bundle dict, or None if the model file does not exist.
    """
    global _bundle
    if _bundle is not None:
        return _bundle
    try:
        candidate = load_model(_MODEL_NAME, _MODEL_FILENAME)
        if (candidate.get("feature_columns") != EXTENDED_FEATURE_COLUMNS or
                candidate.get("model_type") != "IsolationForest" or
                any(candidate[k].n_features_in_ != len(EXTENDED_FEATURE_COLUMNS)
                    for k in ("model", "scaler"))):
            raise ValueError("Incompatible model bundle")
        _bundle = candidate
        return _bundle
    except FileNotFoundError:
        logger.warning(
            "Anomaly detection model not found. "
            "Run `python -m ai_models.anomaly_detection.train` to train it."
        )
        return None
    except Exception as exc:
        logger.error("Failed to load anomaly detection model: %s", exc)
        return None


def predict_anomaly(reading: dict[str, Any]) -> dict[str, Any]:
    """Predict whether a single telemetry reading is anomalous.

    Args:
        reading: Dict containing at minimum the sensor fields:
                 voltage_v, current_a, power_w, temperature_c, energy_wh.

    Returns:
        Dict with keys:
            anomaly_score     — float, raw Isolation Forest score
            classification    — "NORMAL" or "ANOMALY"
            severity          — "NORMAL", "WARNING", or "CRITICAL"
            model_available   — bool
            note              — human-readable caveat string
    """
    bundle = _get_bundle()

    # Model not available — return a safe default rather than crashing
    if bundle is None:
        return {
            "anomaly_score":    None,
            "classification":   "UNKNOWN",
            "severity":         "NORMAL",
            "model_available":  False,
            "note": (
                "Anomaly detection model not available. "
                "Train the model first: python -m ai_models.anomaly_detection.train"
            ),
        }

    try:
        model   = bundle["model"]
        scaler  = bundle["scaler"]

        required_cols = ["voltage_v", "current_a", "power_w", "temperature_c", "energy_wh"]
        import math
        if any(reading.get(col) is None or not math.isfinite(reading[col]) for col in required_cols):
            return {
                "anomaly_score":    None,
                "classification":   "UNKNOWN",
                "severity":         "NORMAL",
                "model_available":  True,
                "note":             "Skipped anomaly detection: missing sensor value(s).",
            }

        # Build a one-row DataFrame
        row = {col: [reading[col]] for col in required_cols}
        df = pd.DataFrame(row)

        # Add derived features — same pipeline as training
        df = add_derived_features(df)

        # Extract features in the correct order
        X = df[EXTENDED_FEATURE_COLUMNS].values

        # Scale using the fitted scaler from training
        X_scaled = scaler.transform(X)

        # score_samples returns an array; extract the single value
        raw_score: float = float(model.score_samples(X_scaled)[0])

        classification, severity = interpret_score(raw_score)

        return {
            "anomaly_score":    round(raw_score, 6),
            "classification":   classification,
            "severity":         severity,
            "model_available":  True,
            "note": (
                "PROTOTYPE: Trained on synthetic data. "
                "Do not rely on this score for real industrial decisions."
            ),
        }

    except Exception as exc:
        logger.error("Anomaly prediction error: %s", exc)
        return {
            "anomaly_score":    None,
            "classification":   "UNKNOWN",
            "severity":         "NORMAL",
            "model_available":  True,
            "note":             f"Prediction failed: {exc}",
        }


def reload_model() -> None:
    """Force a reload of the model from disk on the next prediction call.

    Useful after retraining without restarting the API server.
    """
    global _bundle
    _bundle = None
    logger.info("Anomaly detection model cache cleared — will reload on next prediction.")
