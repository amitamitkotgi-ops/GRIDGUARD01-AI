"""
ai_models/anomaly_detection/train.py
=======================================
WHAT:  Training script for the Isolation Forest anomaly detection model.

WHY:   The model must be trained before it can make predictions.
       Training is a separate, explicit step — not automatic at API startup.
       This keeps startup fast and makes the training process transparent.

HOW:   Run from the project root:
           python -m ai_models.anomaly_detection.train

       What it does:
           1. Loads data/sample/sample_telemetry.csv
           2. Adds derived features (power_factor, temp_per_watt)
           3. Scales features with StandardScaler
           4. Trains an Isolation Forest
           5. Saves the model bundle to:
              ai_models/anomaly_detection/saved_models/isolation_forest.joblib

PROTOTYPE NOTE:
       Training uses SYNTHETIC data from the simulator.
       The model will flag readings that differ from the synthetic "normal"
       distribution.  Results on real hardware may differ significantly.
       Retrain with real data once hardware is available.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

# Ensure project root is on the path so imports work correctly
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from ai_models.common.feature_engineering import add_derived_features, EXTENDED_FEATURE_COLUMNS
from ai_models.common.preprocessing import fit_scaler
from ai_models.common.model_loader import save_model
from ai_models.anomaly_detection.model import build_model
from backend.utils.logger import get_logger

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
_PROJECT_ROOT   = Path(__file__).parent.parent.parent
_TRAINING_DATA  = _PROJECT_ROOT / "data" / "sample" / "sample_telemetry.csv"
_MODEL_NAME     = "anomaly_detection"
_MODEL_FILENAME = "isolation_forest.joblib"

# Minimum rows needed to attempt training
MIN_TRAINING_ROWS = 50


def train(data_path: Path = _TRAINING_DATA) -> None:
    """Load data, train Isolation Forest, and save the model bundle.

    Args:
        data_path: Path to the training CSV file.
                   Defaults to data/sample/sample_telemetry.csv.

    Raises:
        FileNotFoundError: If the CSV does not exist.
        ValueError:        If the CSV has too few rows or is missing columns.
    """
    # ── Step 1: Load data ─────────────────────────────────────────────────────
    if not data_path.exists():
        raise FileNotFoundError(
            f"Training data not found at {data_path}.\n"
            "Run `python -m simulator.generate_dataset` first."
        )

    logger.info("Loading training data from %s", data_path)
    df = pd.read_csv(data_path)
    logger.info("Loaded %d rows, %d columns", len(df), len(df.columns))

    # Use only NORMAL scenario rows for training if the 'scenario' column exists.
    # Isolation Forest is an unsupervised method — when trained only on NORMAL
    # data, it learns what "normal" looks like and flags deviations as anomalies.
    # Training on mixed data (all scenarios) blurs the decision boundary.
    if "scenario" in df.columns:
        normal_df = df[df["scenario"] == "NORMAL"]
        if len(normal_df) >= MIN_TRAINING_ROWS:
            logger.info(
                "Filtering to NORMAL scenario rows: %d/%d rows used for training.",
                len(normal_df), len(df),
            )
            df = normal_df
        else:
            logger.warning(
                "Not enough NORMAL rows (%d) — training on full dataset.", len(normal_df)
            )

    if len(df) < MIN_TRAINING_ROWS:
        raise ValueError(
            f"Training data has only {len(df)} rows. "
            f"Need at least {MIN_TRAINING_ROWS}."
        )

    # ── Step 2: Add derived features ──────────────────────────────────────────
    logger.info("Computing derived features …")
    df = add_derived_features(df)

    # Verify all required columns exist
    missing = [c for c in EXTENDED_FEATURE_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"Missing columns after feature engineering: {missing}")

    # ── Step 3: Extract feature matrix ────────────────────────────────────────
    X = df[EXTENDED_FEATURE_COLUMNS].values
    logger.info("Feature matrix shape: %s", X.shape)

    # ── Step 4: Fit scaler ────────────────────────────────────────────────────
    logger.info("Fitting StandardScaler …")
    scaler = fit_scaler(X)
    X_scaled = scaler.transform(X)

    # ── Step 5: Train Isolation Forest ────────────────────────────────────────
    logger.info("Training Isolation Forest (n_estimators=100, contamination=0.1) …")
    model = build_model()
    model.fit(X_scaled)

    # Quick sanity check: score a sample of the training data
    sample_scores = model.score_samples(X_scaled[:10])
    logger.info("Sample scores (first 10 rows): %s", [f"{s:.4f}" for s in sample_scores])

    # ── Step 6: Save model bundle ─────────────────────────────────────────────
    bundle = {
        "model":            model,
        "scaler":           scaler,
        "feature_columns":  EXTENDED_FEATURE_COLUMNS,
        "training_rows":    len(df),
        "training_source":  str(data_path),
        "model_type":       "IsolationForest",
        "prototype_note":   (
            "Trained on SYNTHETIC simulator data. "
            "Performance on real hardware data is UNKNOWN. "
            "Retrain with real data before making accuracy claims."
        ),
    }

    saved_path = save_model(bundle, _MODEL_NAME, _MODEL_FILENAME)
    logger.info("Model bundle saved: %s", saved_path)
    logger.info("Training complete.")

    # Print summary
    print()
    print("=" * 55)
    print("  Anomaly Detection Model — Training Complete")
    print("=" * 55)
    print(f"  Training rows    : {len(df)}")
    print(f"  Features         : {EXTENDED_FEATURE_COLUMNS}")
    print(f"  Model type       : IsolationForest")
    print(f"  Saved to         : {saved_path}")
    print()
    print("  IMPORTANT: Trained on SYNTHETIC data only.")
    print("  Retrain with real sensor data when hardware is available.")
    print("=" * 55)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    train()
