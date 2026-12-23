# Prototype evaluation
Reproduce with python -m scripts.evaluate. [Experiment metadata and metrics](experiment.json) identify the synthetic CSV serialization by SHA-256 and the research version by if-ewma-1. No serving artifact was replaced. For independent evaluation run python -m scripts.evaluate labelled.csv separately for each device, equipment and source. Supply timestamp (UTC), source, equipment_id, device_id, voltage_v, current_a, power_w, temperature_c, energy_wh and adjudicated binary label (1 for anomaly). Chronological first half fits a scaler and fresh Isolation Forest on complete normal examples only. Last half is held out. Nonfinite features are excluded and counted. Reject duplicates and mixed streams. Freeze thresholds before collecting prospective data.

## Synthetic experiment only
Seed 42 generates 7200 five-second samples with periodic current and temperature steps in the test half. Energy is per interval here. Cumulative firmware Wh could introduce time drift. Additional features are clipped power divided by VI and temperature per watt. Both can be unstable near zero. The operational bundle loader checks feature order, model type and dimensions after loading. Only load trusted joblib files.

At score ≤ −0.63, TN 3184, FP 56, FN 0, TP 360. Precision 86.54%, recall 100%, F1 92.78%, false positive rate 1.73%, false negative rate 0%. These artificial steps are easy to distinguish. No field generalization claim.

Rolling one-hour forecasts use 24 prior readings and 720 subsequent samples per target. Skip irregular or incomplete power windows and exclude zero targets from MAPE. Five non-overlapping test hours yielded the following.

| Predictor | MAE Wh | RMSE Wh | MAPE |
|---|---:|---:|---:|
| EWMA α 0.3 | 2.195 | 2.403 | 10.62% |
| Mean | 2.434 | 2.601 | 11.80% |
| Last power held | 1.554 | 1.688 | 7.58% |

Keep the baseline until substantially more independent horizons and operating regimes are available. The original database has only 329 simulator samples. Hardware evaluation, calibration of alert thresholds and failure prediction remain PENDING. Maintenance uses mean-based penalties and an exploratory temperature trend advisory. Scores are heuristic, with no calibrated probabilities or useful-life estimate.
