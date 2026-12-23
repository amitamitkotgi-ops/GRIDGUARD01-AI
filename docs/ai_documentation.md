# GridGuard AI — AI Module Documentation

> **PROTOTYPE DISCLAIMER**: All AI modules are trained on SYNTHETIC simulator data.
> Performance on real industrial motor data is UNKNOWN.
> Do not use for safety-critical decisions without validation on real data.

---

## 1. Anomaly Detection

**File:** `ai_models/anomaly_detection/`

**Algorithm:** Isolation Forest (scikit-learn)

**Input features:** `voltage_v`, `current_a`, `power_w`, `temperature_c`, `energy_wh`, `power_factor`, `temp_per_watt`

**Training data:** 200 NORMAL scenario rows from `data/sample/sample_telemetry.csv`

**Output:**
```json
{"anomaly_score": -0.437, "classification": "NORMAL", "severity": "NORMAL", "model_available": true}
```

**Score interpretation:**
- Score > -0.63 → NORMAL
- Score between -0.63 and -0.70 → ANOMALY WARNING
- Score < -0.70 → ANOMALY CRITICAL

**Train:** `python -m ai_models.anomaly_detection.train`

**Limitations:**
- Trained on synthetic data only
- Score thresholds calibrated for the synthetic dataset
- Must be retrained with real data before making accuracy claims

---

## 2. Prototype Predictive Maintenance

**File:** `ai_models/predictive_maintenance/`

**Algorithm:** Rule-based penalty scoring (no ML training required)

**Input:** Last 12 telemetry readings for the equipment

**Method:** 
1. Compute mean of each sensor field over the window
2. Apply penalty rules (defined in `model.py`)
3. Deduct points from base score of 100
4. Map score to risk level

**Output:**
```json
{"health_score": 85.0, "risk_level": "LOW", "risk_factors": [], "recommendation": "Normal operation."}
```

**Risk levels:** LOW (≥80), MEDIUM (60-79), HIGH (40-59), CRITICAL (<40)

**Limitations:**
- NOT a trained ML model
- No real failure data used
- Penalty weights are heuristic estimates
- Future: replace with supervised learning once failure labels are available

---

## 3. Energy Forecasting

**File:** `ai_models/energy_forecasting/`

**Algorithm:** Exponentially Weighted Moving Average (EWMA), alpha=0.3

**Input:** Last 24 telemetry readings (power_w field)

**Method:**
1. Compute per-reading energy increment: `P × (5s / 3600)`
2. Apply EWMA to increments (alpha=0.3)
3. Extrapolate: `ewma_per_reading × 720 steps/hour`

**Output:**
```json
{"forecast_timestamp": "...", "predicted_energy_wh": 18.0, "confidence_note": "Reasonable estimate — 24 readings used."}
```

**Limitations:**
- Cannot predict sudden load changes
- Requires at least 3 readings
- No validation against real energy meter data
- Future: replace with ARIMA or Prophet once weeks of real data available
