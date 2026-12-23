# GridGuard AI — Implementation Plan

> **Purpose:** This document records the phase-by-phase build plan that was
> followed to construct the GridGuard AI prototype, explains the reasoning
> behind each phase, and provides a roadmap for future enhancements.

---

## Project Summary

| Item | Detail |
|---|---|
| Project | GridGuard AI |
| Tagline | Predict. Detect. Protect. |
| Version | 0.1.0-prototype |
| Status | All 15 phases complete |
| Test suite | 57 / 57 tests pass |
| Platform | Windows 10/11 + Python 3.10+ + VS Code |

---

## Development Philosophy

The project was built using the following principles throughout:

- **Phase-by-phase construction** — each phase produces a verifiable,
  runnable increment; nothing is broken between phases
- **Minimal viable implementation** — no feature was added beyond what
  the specification required
- **No over-engineering** — no Docker, no Redis, no Kafka, no microservices;
  SQLite + in-process services are sufficient for hackathon scale
- **Beginner readability** — every file has a module-level docstring
  explaining WHAT, WHY, and HOW; comments explain non-obvious decisions
- **Honest AI** — every AI module clearly states that it is a prototype
  trained on synthetic data with unknown real-world accuracy

---

## Phase Overview

| Phase | Name | Key Deliverable | Status |
|---|---|---|---|
| 1 | Project Structure | Skeleton directories, config, `.gitignore` | ✅ Complete |
| 2 | Database | SQLAlchemy ORM models, `init_db()` | ✅ Complete |
| 3 | FastAPI Foundation | App, CORS, lifespan, `GET /api/health` | ✅ Complete |
| 4 | Telemetry API | `POST/GET /api/telemetry`, equipment API, schemas | ✅ Complete |
| 5 | Simulator | 6 scenarios, CSV generator, sensor loop | ✅ Complete |
| 6 | Alert Engine | 4 threshold rules, duplicate suppression | ✅ Complete |
| 7 | Anomaly Detection | Isolation Forest, model training pipeline | ✅ Complete |
| 8 | Predictive Maintenance | Rule-based health scoring, HEALTH alerts | ✅ Complete |
| 9 | Energy Forecasting | EWMA model, insufficient-data handling | ✅ Complete |
| 10 | Analytics APIs | `/summary`, `/energy`, `/health`, `/forecast`, `/anomalies` | ✅ Complete |
| 11 | WebSocket | `/ws/telemetry`, `ConnectionManager`, broadcast | ✅ Complete |
| 12 | Testing | 57 pytest tests across 6 test modules | ✅ Complete |
| 13 | Documentation | Architecture, API, AI, hardware, dataset, user manual | ✅ Complete |
| 14 | ESP32 Firmware | `.ino`, `config.h`, firmware README | ✅ Complete |
| 15 | Final Validation | End-to-end checklist, all endpoints verified | ✅ Complete |

---

## Detailed Phase Descriptions

### Phase 1 — Project Structure and Configuration

**Objective:** Create the complete directory skeleton so every subsequent phase
has a known, stable location for its files.

**Key decisions:**
- `config/settings.py` uses `pydantic-settings` so all env vars have type
  hints and defaults — no `os.getenv()` scattered throughout the codebase
- `config/thresholds.yaml` is separate from Python settings so alert rules
  can be tuned without touching Python source code
- `frontend/` contains only `.gitkeep` — the frontend is a future concern;
  placing it now signals the intended structure without creating false code

**Files created:**
```
config/settings.py
config/thresholds.yaml
.env.example
.gitignore
requirements.txt
frontend/.gitkeep
All __init__.py stubs
All saved_models/, data/, docs/, firmware/, scripts/ directories
```

---

### Phase 2 — Database

**Objective:** Define the data models and ensure the database initialises
automatically on first start with no manual setup.

**Key decisions:**
- SQLite chosen over PostgreSQL because it requires zero external services
  (a single `.db` file is sufficient for hackathon-scale load)
- `SQLAlchemy` ORM used so models are expressed in Python, not raw SQL
- `init_db()` calls `Base.metadata.create_all()` and seeds `MOTOR_001`
  automatically at startup — the developer never needs to run a migration
- Four models: `Equipment`, `Telemetry`, `Alert`, `Prediction`

**Files created:**
```
backend/database/database.py   ← engine, SessionLocal, Base, get_db()
backend/database/models.py     ← ORM models
backend/database/init_db.py    ← create_all() + seed
```

---

### Phase 3 — FastAPI Foundation

**Objective:** Get a running FastAPI server with proper startup/shutdown
lifecycle and a single verified health endpoint.

**Key decisions:**
- `@asynccontextmanager lifespan` (modern FastAPI pattern) used instead of
  deprecated `@app.on_event("startup")` handlers
- CORS configured from `settings.CORS_ORIGINS` so a future frontend can be
  added by editing `.env` — no Python changes required
- `GET /api/health` verifies the database connection, not just uptime

**Files created:**
```
backend/main.py
backend/api/routes/health.py
backend/utils/logger.py
```

---

### Phase 4 — Telemetry API

**Objective:** Implement the full telemetry ingestion pipeline: receive,
validate, store, and return structured responses.

**Key decisions:**
- `POST /api/telemetry` is `async def` to support `await broadcast_telemetry()`
  from Phase 11 without requiring a refactor later
- `equipment_id` is validated against the database before storing —
  unknown equipment returns 404, not 500
- `data_processor.py` owns derived-value logic (`power = V × I`) so routes
  stay thin
- `GET /api/telemetry` supports four query parameters: `equipment_id`,
  `limit`, `start_time`, `end_time`

**Files created:**
```
backend/api/routes/telemetry.py
backend/api/routes/equipment.py
backend/api/schemas/telemetry_schema.py
backend/api/schemas/equipment_schema.py
backend/services/data_processor.py
backend/services/equipment_service.py
backend/utils/validators.py
```

---

### Phase 5 — Telemetry Simulator

**Objective:** Build a software client that behaves exactly like an ESP32,
so the entire backend can be developed and demonstrated without hardware.

**Key decisions:**
- Simulator sends `HTTP POST` to `settings.SIMULATOR_API_URL` — the same
  endpoint the real ESP32 will use; no simulator-specific backend routes exist
- Six scenarios are defined as data classes (`ScenarioParams`), not as
  if/else branches, so adding a seventh scenario requires only a new constant
- Gaussian noise (`random.gauss`) is used instead of uniform random noise
  because real sensor readings follow approximately Gaussian distributions
- `generate_dataset.py` is separate from `sensor_simulator.py` — generating
  a static CSV file is a different concern from live HTTP simulation

**Files created:**
```
simulator/scenarios.py
simulator/sensor_simulator.py
simulator/generate_dataset.py
data/sample/sample_telemetry.csv   ← 1200-row generated CSV
```

---

### Phase 6 — Alert Engine

**Objective:** Check every incoming telemetry reading against configurable
thresholds and create database alert records when limits are exceeded.

**Key decisions:**
- Thresholds read from `config/thresholds.yaml` at import time — changing
  a threshold requires only editing the YAML and restarting; no Python change
- Four alert types: `TEMPERATURE`, `CURRENT`, `VOLTAGE_LOW`, `POWER`
- Duplicate-suppression logic: if an `ACTIVE` alert of the same type already
  exists for the equipment, a new identical alert is not created; instead,
  a `WARNING` can be escalated to `CRITICAL` if the value worsens
- Alert `status` field uses `ACTIVE` / `RESOLVED` to support future alert
  management endpoints

**Files created:**
```
backend/services/alert_engine.py
backend/api/routes/alerts.py
backend/api/schemas/alert_schema.py
```

---

### Phase 7 — Anomaly Detection

**Objective:** Deploy a machine-learning model that detects unusual sensor
patterns beyond what simple threshold rules can catch.

**Key decisions:**
- **Isolation Forest** chosen because: (a) it is unsupervised — no failure
  labels are needed; (b) it works well on tabular data; (c) it is fast at
  inference time; (d) it is interpretable via anomaly scores
- Model is trained **only on NORMAL rows** so it learns the "normal" manifold;
  all other scenarios are anomalies by definition
- The model bundle (serialised with `joblib`) stores the model, scaler, and
  feature column list together so inference never mismatches training
- `model_loader.py` is shared by all three AI modules — no duplicated
  load/save logic
- Anomaly score thresholds (`warning: -0.63`, `critical: -0.70`) were
  calibrated empirically after training to minimise false positives on
  NORMAL readings

**Files created:**
```
ai_models/common/preprocessing.py
ai_models/common/feature_engineering.py
ai_models/common/model_loader.py
ai_models/anomaly_detection/model.py
ai_models/anomaly_detection/train.py
ai_models/anomaly_detection/predict.py
ai_models/anomaly_detection/saved_models/isolation_forest.joblib
backend/services/anomaly_service.py
```

---

### Phase 8 — Predictive Maintenance

**Objective:** Estimate equipment health and risk level from recent operating
history without requiring labelled failure data.

**Key decisions:**
- Rule-based scoring (0–100 scale) chosen over a trained model because no
  real failure-labelled maintenance data exists; a trained model would have
  no honest basis to make predictions
- Ten penalty rules deduct points for conditions like high temperature,
  high current, low voltage, anomaly history, and recent alert counts
- Penalties are defined as a list of `PenaltyRule` dataclasses, not as
  hard-coded if/else blocks, so adding or tuning a rule is straightforward
- The output is clearly labelled "Prototype Predictive Maintenance" in
  all API responses and documentation to prevent false claims of accuracy

**Files created:**
```
ai_models/predictive_maintenance/model.py
ai_models/predictive_maintenance/predict.py
ai_models/predictive_maintenance/train.py   ← placeholder only
backend/services/prediction_service.py
backend/api/schemas/prediction_schema.py
```

---

### Phase 9 — Energy Forecasting

**Objective:** Provide a short-term (next-hour) energy consumption estimate.

**Key decisions:**
- **EWMA (Exponentially Weighted Moving Average)** chosen because:
  (a) it requires no labelled training data; (b) it handles small datasets
  gracefully; (c) it is easy to explain; (d) it is numerically stable
- `EWMA_ALPHA = 0.3` (30 % weight on the most recent reading) provides a
  smooth forecast that adapts to trends without over-fitting to noise
- A minimum of 10 readings is required before returning a forecast —
  below this the API returns a clear `"insufficient_data"` status
- Forecast is extrapolated as: `predicted_energy_wh = ewma_power_w × 1.0 h`

**Files created:**
```
ai_models/energy_forecasting/model.py
ai_models/energy_forecasting/predict.py
ai_models/energy_forecasting/train.py   ← placeholder only
backend/services/forecasting_service.py
```

---

### Phase 10 — Analytics APIs

**Objective:** Expose aggregated data endpoints that a future frontend
dashboard can consume to show summaries, trends, and AI results.

**Key decisions:**
- All analytics are computed on-demand from the database (no pre-computed
  aggregation tables) — acceptable for hackathon-scale read rates
- Five endpoints added: `/summary`, `/energy`, `/health`, `/forecast`,
  `/anomalies`
- `analytics_service.py` owns all aggregation SQL queries so route handlers
  remain thin
- Schemas use `Optional` fields with `None` defaults for cases where
  insufficient data exists (e.g., no telemetry yet)

**Files created:**
```
backend/services/analytics_service.py
backend/api/routes/analytics.py
backend/api/schemas/analytics_schema.py
```

---

### Phase 11 — WebSocket Preparation

**Objective:** Provide a real-time data stream endpoint so a future frontend
can receive live telemetry without polling the REST API.

**Key decisions:**
- In-process `ConnectionManager` (a simple Python list of active WebSocket
  connections) used instead of Redis pub/sub — sufficient for hackathon scale
  (one or two dashboard clients)
- `broadcast_telemetry()` is called from `POST /api/telemetry` after storing
  the reading — every connected WebSocket client receives the new reading
  within the same request cycle
- Disconnected clients are caught and silently removed from the active list

**Files created:**
```
backend/api/routes/websocket.py
```

---

### Phase 12 — Testing

**Objective:** Build a meaningful pytest suite that verifies actual behaviour,
not just that functions run without crashing.

**Key decisions:**
- Test database uses `sqlite:///./test_gridguard.db` (separate from dev DB)
  and is seeded and torn down per test class
- `TestClient` from FastAPI is used for API tests — real HTTP request/response
  cycle without needing a running server
- Each test module covers one concern: API, database, anomaly, forecasting,
  simulator, services
- Anomaly tests reset `_bundle = None` before each test to force a fresh
  model load and avoid state leaking between tests

**Files created:**
```
tests/test_api.py         ← 14 tests
tests/test_database.py    ←  7 tests (5 after dedup)
tests/test_anomaly.py     ←  7 tests
tests/test_forecasting.py ←  8 tests
tests/test_simulator.py   ←  8 tests (combined)
tests/test_services.py    ← 13 tests
```

**Result:** 57 / 57 tests pass, 1 harmless deprecation warning.

---

### Phase 13 — Documentation

**Objective:** Produce complete, accurate documentation for every major aspect
of the system.

**Files created:**
```
docs/architecture.md          ← System architecture with ASCII diagrams
docs/api_documentation.md     ← All 13 endpoints documented
docs/ai_documentation.md      ← All 3 AI modules with limitations
docs/hardware_connections.md  ← ESP32/INA219/DS18B20 wiring tables
docs/dataset_documentation.md ← Schema, scenarios, generation, limitations
docs/implementation_plan.md   ← This file
docs/user_manual.md           ← Hosting guide: local, LAN, ngrok, frontend
README.md                     ← Complete project README
```

---

### Phase 14 — ESP32 Firmware

**Objective:** Provide complete, ready-to-flash firmware that demonstrates
the intended hardware integration structure, clearly marked as untested.

**Key decisions:**
- `config.h` holds all credentials and API URL — the `.ino` file contains
  no hard-coded secrets
- Full INA219 + DS18B20 + Wi-Fi + HTTP POST pipeline implemented
- All hardware-dependent sections labelled `// HARDWARE-DEPENDENT`
- README clearly states: "This firmware has NOT been tested on physical hardware"

**Files created:**
```
firmware/esp32/gridguard_esp32.ino
firmware/esp32/config.h
firmware/esp32/README.md
```

---

### Phase 15 — Final Validation

**Objective:** Verify every item in the 47-point final validation checklist
before declaring the project complete.

**Verification method:**
- `pytest tests/ -v` — all 57 tests pass
- Backend started, all 11 REST endpoints called manually
- Simulator started, end-to-end telemetry → DB → alert → analytics verified
- `frontend/` confirmed to contain only `.gitkeep`
- No `.env` file committed
- Single `requirements.txt` at project root confirmed
- `.gitignore` verified to exclude `.env`, `.venv/`, `*.db`

---

## Architecture Decisions Summary

| Decision | Chosen | Alternative considered | Reason |
|---|---|---|---|
| Database | SQLite | PostgreSQL | Zero external services; single file |
| ORM | SQLAlchemy | raw SQL | Type safety, portability |
| API framework | FastAPI | Flask, Django | Async support, Pydantic, auto-docs |
| ML model | Isolation Forest | LSTM, Autoencoder | Unsupervised, no labels needed, fast |
| Forecasting | EWMA | ARIMA, Prophet | Minimal data requirement, explainable |
| Health scoring | Rule-based | Trained classifier | No failure labels available |
| Realtime | In-process WebSocket | Redis pub/sub | No external broker for hackathon |
| Config | pydantic-settings | python-decouple | Type hints, Pydantic ecosystem |
| Thresholds | YAML file | DB table | Human-readable, no DB round-trip |
| Serialisation | joblib | pickle | Standard for sklearn objects |

---

## Future Improvements

### Short term (next iteration)

1. **Real hardware data collection** — collect 1 000+ NORMAL readings from
   the physical ESP32/motor and retrain the anomaly model
2. **Frontend dashboard** — implement `frontend/` using React or Vue;
   connect to the existing REST APIs and WebSocket
3. **Alert management** — add `PATCH /api/alerts/{id}` to resolve/acknowledge
   alerts and `GET /api/alerts?status=ACTIVE`
4. **WebSocket authentication** — add a simple token check before accepting
   WebSocket connections

### Medium term

5. **Multi-equipment support** — the schema already supports multiple
   `equipment_id` values; add a setup flow to register new equipment
6. **CSV export endpoint** — `GET /api/telemetry/export?format=csv`
7. **Anomaly model retraining trigger** — `POST /api/models/retrain` to
   initiate a background retraining job
8. **Historical trend charts** — add time-bucketed aggregation endpoints
   (hourly averages, daily totals) for charting

### Long term

9. **MQTT support** — add `mosquitto` or `HiveMQ` broker for true IoT
   pub/sub when managing multiple ESP32 devices
10. **User authentication** — JWT-based auth for multi-user deployments
11. **Cloud deployment** — containerise with Docker and deploy to a VPS
    or cloud function when real-time remote monitoring is needed
12. **Labelled failure dataset** — collect real failure events to train
    a supervised predictive maintenance classifier

---

## Known Limitations

| Limitation | Impact | Mitigation |
|---|---|---|
| Synthetic training data | Anomaly model performance on real hardware is unknown | Retrain after hardware collection |
| Single-file SQLite | Not suitable for high concurrency | Acceptable at hackathon scale |
| In-process WebSocket | Loses connections on server restart | Use Redis pub/sub for production |
| No authentication | Any client can POST telemetry | Add API key validation for deployment |
| EWMA forecasting | Accuracy degrades with non-stationary load patterns | Replace with ARIMA or Prophet with more data |
| Rule-based health | Cannot detect novel failure modes | Collect labelled failures, train classifier |

---

*GridGuard AI — Implementation Plan | Prototype v0.1.0 | All 15 phases complete*
