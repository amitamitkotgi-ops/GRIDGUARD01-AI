# GridGuard AI — System Architecture

## Overview

```
┌────────────────────────────────────────────────────────────────┐
│                      DATA SOURCES                              │
│                                                                │
│   ESP32 DevKit V1          Telemetry Simulator                 │
│   (Future Hardware)    OR  (Software ESP32 replacement)        │
│   • INA219 sensor          • sensor_simulator.py               │
│   • DS18B20 sensor         • scenarios.py                      │
│   • Wi-Fi                  • generate_dataset.py               │
└────────────────┬───────────────────────┬───────────────────────┘
                 │                       │
                 │  HTTP POST /api/telemetry (JSON, every ~5s)
                 ▼                       ▼
┌────────────────────────────────────────────────────────────────┐
│                    FASTAPI BACKEND                             │
│                                                                │
│  backend/main.py                                               │
│  ├── CORS middleware                                           │
│  ├── /api/health          ← Phase 3                            │
│  ├── /api/telemetry       ← Phase 4                            │
│  │   └── POST pipeline:                                        │
│  │       1. Pydantic validation                                │
│  │       2. equipment_exists() check                           │
│  │       3. prepare_telemetry_record()                         │
│  │       4. SQLite INSERT (Telemetry row)                      │
│  │       5. check_and_create_alerts()   ← Phase 6              │
│  │       6. run_anomaly_detection()     ← Phase 7              │
│  │       7. run_health_assessment()     ← Phase 8              │
│  │       8. WebSocket broadcast        ← Phase 11              │
│  ├── /api/equipment       ← Phase 4                            │
│  ├── /api/alerts          ← Phase 6                            │
│  ├── /api/analytics/*     ← Phase 10                           │
│  ├── /api/forecast        ← Phase 10                           │
│  ├── /api/anomalies       ← Phase 10                           │
│  └── /ws/telemetry        ← Phase 11 (WebSocket)               │
└────────────────────────────────────────────────────────────────┘
                 │
                 ▼
┌────────────────────────────────────────────────────────────────┐
│                    SERVICE LAYER                               │
│                                                                │
│  • alert_engine.py     — threshold checks (thresholds.yaml)   │
│  • anomaly_service.py  — calls Isolation Forest model          │
│  • prediction_service.py — calls health scoring rules          │
│  • forecasting_service.py — calls EWMA forecast               │
│  • analytics_service.py   — aggregation queries               │
│  • data_processor.py      — derived values, validation         │
│  • equipment_service.py   — equipment CRUD                     │
└────────────────────────────────────────────────────────────────┘
                 │
                 ▼
┌────────────────────────────────────────────────────────────────┐
│                    AI MODEL LAYER                              │
│                                                                │
│  ai_models/anomaly_detection/                                  │
│  └── Isolation Forest (trained on NORMAL synthetic data)       │
│      • predict.py — predict_anomaly(reading)                   │
│      • train.py   — explicit training script                   │
│                                                                │
│  ai_models/predictive_maintenance/                             │
│  └── Rule-based health scoring (no ML training needed)         │
│      • predict.py — predict_health(recent_readings)            │
│                                                                │
│  ai_models/energy_forecasting/                                 │
│  └── EWMA baseline (no training needed)                        │
│      • predict.py — forecast_energy(recent_readings)           │
│                                                                │
│  ai_models/common/                                             │
│  └── preprocessing.py, feature_engineering.py, model_loader.py│
└────────────────────────────────────────────────────────────────┘
                 │
                 ▼
┌────────────────────────────────────────────────────────────────┐
│                    DATABASE LAYER                              │
│                                                                │
│  SQLite (gridguard.db)  via SQLAlchemy ORM                     │
│                                                                │
│  Tables:                                                       │
│  • equipment   — monitored motor registry                      │
│  • telemetry   — sensor readings (~1 per 5 seconds)            │
│  • alerts      — threshold + AI alerts                         │
│  • predictions — anomaly, health, forecast results             │
└────────────────────────────────────────────────────────────────┘
                 │
                 ▼
┌────────────────────────────────────────────────────────────────┐
│              FUTURE FRONTEND (not implemented)                 │
│                                                                │
│  frontend/.gitkeep                                             │
│                                                                │
│  Will connect via:                                             │
│  • REST APIs (polling)    — GET /api/analytics/*, /alerts      │
│  • WebSocket (live data)  — ws://localhost:8000/ws/telemetry   │
└────────────────────────────────────────────────────────────────┘
```

## Configuration Flow

```
.env
 └── config/settings.py (pydantic-settings)
      └── All modules import `settings`

config/thresholds.yaml
 └── alert_engine.py loads at import time
      └── _check_temperature(), _check_current(), _check_voltage(), _check_power()
```

## Key Design Decisions

| Decision | Rationale |
|----------|-----------|
| SQLite | No server to install; adequate for prototype scale |
| Isolation Forest | Unsupervised; no failure labels needed |
| EWMA forecast | No training data needed; always produces an estimate |
| Rule-based health | Honest prototype — no real failure data available |
| Separation of services | Routes stay thin; logic is testable independently |
| No Docker | Hackathon simplicity; VS Code + venv is sufficient |
| No Redis/Kafka | Single-process deployment; in-process WebSocket broadcast works |
