"""
ai_models/common/model_loader.py
==================================
WHAT:  Reusable utility for loading and caching saved ML model files.

WHY:   Without a loader, every service would duplicate the same
       "open the file, check it exists, handle errors" logic.
       Centralising it also makes it easy to add model versioning later.

HOW:   from ai_models.common.model_loader import load_model
       model_bundle = load_model("anomaly_detection")
       # returns {"model": IsolationForest, "scaler": StandardScaler, ...}

MODEL FILE CONVENTION:
       Models are saved under:
           ai_models/<model_name>/saved_models/<filename>.joblib

       The anomaly detection model bundle is saved as:
           ai_models/anomaly_detection/saved_models/isolation_forest.joblib

       The file contains a dict with all components needed for inference.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import joblib

from backend.utils.logger import get_logger

logger = get_logger(__name__)

# Project root — two levels above this file (ai_models/common/model_loader.py)
_PROJECT_ROOT = Path(__file__).parent.parent.parent


def get_model_path(model_name: str, filename: str) -> Path:
    """Return the full path to a saved model file.

    Args:
        model_name: Subdirectory under ai_models/ (e.g. "anomaly_detection").
        filename:   File name including extension (e.g. "isolation_forest.joblib").

    Returns:
        Full Path object.
    """
    return _PROJECT_ROOT / "ai_models" / model_name / "saved_models" / filename


def load_model(model_name: str, filename: str) -> Any:
    """Load a saved model bundle from disk using joblib.

    Args:
        model_name: Subdirectory under ai_models/ (e.g. "anomaly_detection").
        filename:   File name (e.g. "isolation_forest.joblib").

    Returns:
        The deserialized object (typically a dict containing the model and
        any associated artefacts like scalers).

    Raises:
        FileNotFoundError: If the model file does not exist.
                           Callers should handle this gracefully and return
                           a "model not available" response rather than crashing.
        Exception:         Any joblib deserialization error.
    """
    path = get_model_path(model_name, filename)

    if not path.exists():
        raise FileNotFoundError(
            f"Model file not found: {path}\n"
            f"Train the model first by running:\n"
            f"  python -m ai_models.{model_name}.train"
        )

    logger.info("Loading model: %s", path)
    bundle = joblib.load(path)
    logger.info("Model loaded successfully: %s", model_name)
    return bundle


def save_model(obj: Any, model_name: str, filename: str) -> Path:
    """Save a model bundle to disk using joblib.

    Args:
        obj:        Object to save (typically a dict with model + artefacts).
        model_name: Subdirectory under ai_models/.
        filename:   Output filename.

    Returns:
        The path where the model was saved.
    """
    path = get_model_path(model_name, filename)
    path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(obj, path)
    logger.info("Model saved: %s", path)
    return path
