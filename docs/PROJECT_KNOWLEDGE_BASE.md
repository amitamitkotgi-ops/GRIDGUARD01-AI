# GRIDGUARD AI — Project Knowledge Base

> **Source of Truth:** Derived directly from source code inspection (`backend/`, `ai_models/`, `simulator/`, `frontend/`, `firmware/`, `config/`, `tests/`).

---

## 1. End-to-End Data Flows

### 1.1 Hardware Data Flow (ESP32 — Intended, Not Hardware-Tested)
```
ESP32 DevKit V1 (firmware/esp32/gridguard_esp32.ino)
  ├── INA219 (I2C: GPIO 21/22) ──▶ voltage_v, current_a, power_w
  ├── DS18B20 (OneWire: GPIO 4) ─▶ temperature_c
  └── Cumulative Energy Calc ────▶ energy_wh += power_w * (elapsed_s / 3600)
        │
        ▼ HTTP POST /api/telemetry (every 5000 ms)
FastAPI Backend (backend/main.py)
  ├── Pydantic Validation (TelemetryCreate)
  ├── equipment_exists() check (SQLite equipment table)
  ├── prepare_telemetry_record() (sanitise status, stamp received_at UTC)
  ├── SQLite INSERT (telemetry table)
  ├── check_and_create_alerts() (config/thresholds.yaml → alerts table)
  ├── run_anomaly_detection() (IsolationForest → predictions + AI_ANOMALY alert)
  ├── run_health_assessment() (last 12 readings → predictions + HEALTH_DEGRADATION alert)
  └── broadcast_telemetry() (WebSocket /ws/telemetry)
        │
        ▼ JSON over WebSocket + REST polling
Frontend Dashboard (frontend/index.html + js/*.js)
```

### 1.2 Simulator Data Flow (Verified Working)
```
Simulator (simulator/sensor_simulator.py + simulator/scenarios.py)
  ├── Selects scenario (NORMAL, HIGH_CURRENT, HIGH_TEMPERATURE,
  │   VOLTAGE_DROP, POWER_SPIKE, EQUIPMENT_DEGRADATION)
  ├── Generates Gaussian-noised voltage_v, current_a, temperature_c
  ├── Computes power_w = voltage_v * current_a, energy_wh accumulation
  └── HTTP POST /api/telemetry (every SIMULATOR_INTERVAL seconds, default 5s)
        │
        ▼ (Identical FastAPI → SQLite → Alert/AI → WebSocket → Dashboard pipeline)
```

---

## 2. Module Dependency Map & Reference

| Module | What It Does | Why It Exists | Dependents | Inputs / Outputs | Config & Deps | Failure Conditions | Tests | Upgrade Opportunities |
|---|---|---|---|---|---|---|---|---|
| `config/settings.py` | Loads env vars via `pydantic-settings` | Centralizes config, avoids hardcoding | `backend/main.py`, `database.py`, `health.py` | `.env` / OS env → `settings` object | `pydantic-settings`, `python-dotenv` | Invalid port/type in `.env` | Tested indirectly via `test_api.py` | Add startup validation for model paths, telemetry limits, auth, WS |
| `config/thresholds.yaml` | Defines DC alert & anomaly thresholds | Decouples rules from Python code | `alert_engine.py`, `anomaly_detection/predict.py` | YAML → dict | `PyYAML` | Missing file triggers hardcoded fallback (`-0.1`/`-0.3` mismatch) | `test_services.py` | Per-equipment thresholds & validation schema |
| `backend/main.py` | FastAPI app, CORS, lifespan, static `/dashboard` | Application entry point | `uvicorn`, `tests/test_api.py` | HTTP/WS requests → responses | `fastapi`, `uvicorn` | DB init failure at startup | `test_api.py` | Add `/api/v1` router group, global exception handlers |
| `backend/database/database.py` | SQLAlchemy engine, `SessionLocal`, `get_db()` | Manages SQLite connections | `init_db.py`, all routes | `DATABASE_URL` → `Session` | `sqlalchemy` | Invalid SQLite path or lock contention | `test_database.py` | Enable SQLite WAL mode & foreign key pragma |
| `backend/database/models.py` | ORM tables (`equipment`, `telemetry`, `alerts`, `predictions`) + `UTCDateTime` | Schema definition | Services, routes, `init_db.py` | Python objects ↔ SQLite rows | `sqlalchemy` | Schema drift on existing `.db` | `test_database.py` | Add `sensor_registry`, `maintenance_records`, `system_logs`, Alembic migrations |
| `backend/database/init_db.py` | `create_all()` + seeds `MOTOR_001` | Zero-setup startup | `backend/main.py` | `engine` → tables + seed | `sqlalchemy` | DB permission error | Tested via app startup | Support multi-equipment seeding via config |
| `backend/api/routes/telemetry.py` | `POST /api/telemetry`, `GET /api/telemetry`, `/latest` | Core ingestion & history API | Simulator, ESP32, Frontend | `TelemetryCreate` → `TelemetrySubmitResponse` / list | `fastapi`, services | Unknown `equipment_id` (`404`), DB error (`500`) | `test_api.py` | Add Data Quality Engine, duplicate detection, `/api/v1/telemetry` |
| `backend/api/routes/alerts.py` | `GET /api/alerts` with filters | Exposes threshold & AI alerts | Frontend `alerts.js` | Query filters → `AlertListResponse` | `fastapi`, `sqlalchemy` | Invalid query types (`422`) | `test_api.py` | Add `PATCH /alerts/{id}/acknowledge` & `resolve` |
| `backend/api/routes/analytics.py` | `/analytics/summary`, `/energy`, `/health`, `/forecast`, `/anomalies` | Aggregations & AI summaries | Frontend `dashboard.js`, `analytics.js`, `maintenance.js` | `equipment_id` → JSON summaries | `analytics_service`, `prediction_service`, `forecasting_service` | Empty DB returns `null` metrics | Partial (not all routes in `test_api.py`) | Add route-level tests for `/analytics/*`, `/forecast`, `/anomalies` |
| `backend/api/routes/websocket.py` | `WS /ws/telemetry` + `ConnectionManager` | Live dashboard push | `telemetry.py`, `frontend/js/websocket.js` | Client `ping` → `pong`; broadcasts `telemetry` | `fastapi` | Client disconnect mid-broadcast | **None** | Add WebSocket tests, heartbeat/auth, backpressure |
| `backend/services/alert_engine.py` | Threshold checks + duplicate alert prevention | Prevents alert floods | `telemetry.py`, `anomaly_service.py`, `prediction_service.py` | `Telemetry` row → `Alert` rows | `thresholds.yaml`, `sqlalchemy` | Missing YAML falls back to mismatched anomaly thresholds | `test_services.py` | Add alert cooldown, hysteresis, acknowledgment workflow |
| `backend/services/anomaly_service.py` | Calls `predict_anomaly()`, saves `Prediction`, raises `AI_ANOMALY` | Integrates Isolation Forest | `telemetry.py` | `Telemetry` row → prediction dict | `ai_models/anomaly_detection` | Missing `.joblib` returns `UNKNOWN` | `test_anomaly.py` | Add model version tracking & feature drift logging |
| `backend/services/prediction_service.py` | Queries last 12 readings, calls `predict_health()`, raises `HEALTH_DEGRADATION` | Prototype health scoring | `telemetry.py`, `analytics.py` | `equipment_id` → health dict | `ai_models/predictive_maintenance` | <1 reading returns `UNKNOWN` | `test_services.py` | Replace pure heuristic with validated multi-sensor indicators |
| `backend/services/forecasting_service.py` | Queries last 20 readings, calls `forecast_energy()` | 1-hour energy forecast | `analytics.py` | `equipment_id` → forecast dict | `ai_models/energy_forecasting` | <3 readings returns `None` | `test_forecasting.py` | Add time-aware ML forecasting (RF/XGBoost) after data collection |
| `ai_models/anomaly_detection/*` | `train.py`, `model.py`, `predict.py` | Isolation Forest on 7 features (5 raw + `power_factor`, `temp_per_watt`) | `anomaly_service.py` | CSV / dict → score, classification, severity | `scikit-learn`, `pandas`, `joblib` | Trained on synthetic `NORMAL` data only | `test_anomaly.py` | Add train/val/test split, metrics logging, SHAP explainability |
| `simulator/*` | `scenarios.py`, `sensor_simulator.py`, `generate_dataset.py` | Hardware-free testing & synthetic CSV generation | Developers, `train.py` | Env vars → HTTP POST / CSV | `httpx`, `python-dotenv` | Backend offline → HTTP connection errors | `test_simulator.py` | Add `source="simulator"`, seeded RNG reproducibility, fan/relay/shutdown scenarios |
| `frontend/*` | `index.html`, 5 `pages/*.html`, `css/*.css`, `js/*.js` | Live SCADA-style web UI | Operators via `/dashboard/` | REST + WS → Canvas charts & tables | Vanilla HTML/CSS/JS | Backend offline → `OFFLINE` + stale banner | **None** | Add source badges everywhere, vibration/temp intelligence views |
| `firmware/esp32/*` | `gridguard_esp32.ino`, `config.h` | Intended INA219 + DS18B20 Wi-Fi telemetry | Future ESP32 hardware | I2C + OneWire → HTTP POST | Arduino libs (untested) | Wi-Fi drop, DS18B20 `-127°C` disconnect | **None** | Add `source="hardware"`, sensor fault `null` handling, NTP UTC timestamps |
