# GRIDGUARD AI — Project Architecture

## Phases 6–11 · current record

One loopback Uvicorn process owns the simulator, session table and WS connections. An HTTPS reverse proxy is planned. Public health and static assets coexist with operator REST and WS access. Device POST is hardware-only. Browser sessions use an HttpOnly cookie. The simulator writes internally or posts with an operator key. Source-filtered queries, duplicate detection, alert joins, WS freshness and exports separate the two streams. Energy and forecast default to simulator when omitted. Always specify source for aggregate APIs.

SQLite uses WAL, migration 004 and validated online snapshots. The firmware stages readings at five-second cadence with an asynchronous temperature conversion and a latest-frame HTTPS task. The default build is diagnostic. Model evaluation runs separately from inference.

[Delivery and file inventory](docs/DELIVERY.md)

## Historical record before Phase 6

> **Domain:** Strictly DC Industrial Energy Monitoring & Predictive Maintenance  
> **Stack:** Python 3.11, FastAPI, Pydantic v2, SQLAlchemy, SQLite, NumPy/Pandas/Scikit-learn, HTML/CSS/Vanilla JS (Canvas charts), ESP32 Arduino C++.

## System Architecture

```
[ESP32 Firmware (Stub — Untested)]    [SimulatorEngine (Seeded, source="simulator")]
   (Target: Voltage, ACS712, DS18B20, LCD)
                 │                                       │
                 └─────────── HTTP POST ─────────────────┘
                        /api/v1/telemetry (or /api/telemetry)
                                    │
                                    ▼
                        [FastAPI: backend/main.py]
                          ├─ Pydantic Validation (TelemetryCreate)
                          ├─ Equipment Existence Check (SQLite)
                          ├─ Data Processor (prepare_telemetry_record)
                          ├─ Sensor Data Quality Engine (data_quality.py)
                          ├─ SQLite (WAL + FK ON + schema_migrations)
                          ├─ Alert Engine (thresholds.yaml, OPEN->ACK->RESOLVED)
                          ├─ AI/ML Services (gated if quality == INVALID)
                          │    ├─ Isolation Forest (synthetic prototype)
                          │    └─ Rule-Based Health (heuristic prototype)
                          └─ WebSocket (/ws/telemetry?source=hardware|simulator: telemetry, heartbeat, alert_event)
                                    │
                                    ▼
            [Vanilla HTML/CSS/JS Dashboard (/dashboard/)]
              ├─ Global Mode Selector (DEMO MODE [simulator] | REAL HARDWARE MODE [hardware])
              └─ Presentation Mode (Full-Screen KPI & Live Chart View)
```
