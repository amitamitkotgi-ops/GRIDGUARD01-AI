> **Current launch instructions** — [Phases 6–11 setup and authentication](docs/PRODUCTION_DEPLOYMENT_GUIDE.md). Older examples below require operator authentication. The launcher binds to loopback.

# GRIDGUARD AI

> **Predict. Detect. Protect.**

AI-Powered Industrial Energy Monitoring and Anomaly Detection System

---

## Overview

GridGuard AI is a hackathon prototype that monitors a low-voltage DC industrial motor using an ESP32 microcontroller, ACS712 and voltage divider power sensor, and DS18B20 temperature sensor. A FastAPI backend receives telemetry, stores it in SQLite, runs threshold-based alert detection, and applies machine-learning models for anomaly detection, prototype predictive maintenance, and short-term energy forecasting.

A **telemetry simulator** replaces the physical ESP32 during software development so the entire system can be demonstrated without hardware.

---

## Problem Statement

Industrial equipment failures are costly and disruptive. Operators often lack real-time visibility into energy consumption, temperature trends, and early warning signs of equipment degradation. Traditional monitoring is either manual or requires expensive proprietary systems.

## Proposed Solution

GridGuard AI provides a low-cost, open-source prototype that:

- Collects electrical and thermal telemetry every ~5 seconds
- Detects abnormal operating conditions via configurable thresholds
- Uses Isolation Forest ML to identify anomalous sensor patterns
- Estimates equipment health / risk from recent operating history
- Forecasts near-term energy consumption
- Exposes clean REST APIs for a future dashboard frontend

---

## Architecture

```
ESP32 (or Simulator)
        │
        ▼ HTTP POST /api/telemetry
┌───────────────────────┐
│   FastAPI Backend      │
│  ┌─────────────────┐  │
│  │  Validation      │  │
│  │  (Pydantic)      │  │
│  └────────┬────────┘  │
│           │            │
│  ┌────────▼────────┐  │
│  │  Services        │  │
│  │  • Alert Engine  │  │
│  │  • Anomaly       │  │
│  │  • Health/Risk   │  │
│  │  • Forecasting   │  │
│  └────────┬────────┘  │
│           │            │
│  ┌────────▼────────┐  │
│  │  SQLite DB       │  │
│  └─────────────────┘  │
└───────────────────────┘
        │
        ▼ REST APIs + WebSocket
  Future Frontend
```

---

## Technology Stack

| Layer | Technology |
|-------|-----------|
| Microcontroller (future) | ESP32 DevKit V1 |
| Sensors (future) | ACS712 and voltage divider, DS18B20 |
| Backend | Python 3.10+, FastAPI, Uvicorn |
| Data validation | Pydantic v2 |
| Database | SQLite + SQLAlchemy |
| ML | scikit-learn (Isolation Forest) |
| Configuration | python-dotenv, PyYAML |
| Testing | pytest |
| Frontend (future) | TBD |

---

## Project Structure

```
GRIDGUARD_AI/
├── README.md
├── requirements.txt
├── .env.example
├── config/
│   ├── settings.py          ← application settings
│   └── thresholds.yaml      ← alert thresholds
├── backend/
│   ├── main.py              ← FastAPI app entry point
│   ├── api/routes/          ← API endpoint handlers
│   ├── api/schemas/         ← Pydantic request/response models
│   ├── services/            ← business logic
│   ├── database/            ← SQLAlchemy models + session
│   └── utils/               ← logger, validators
├── ai_models/               ← ML training + inference
├── simulator/               ← ESP32 telemetry simulator
├── data/sample/             ← synthetic telemetry CSV used for ML training
├── firmware/esp32/          ← ESP32 Arduino firmware (diagnostic default)
├── tests/                   ← pytest test suite
├── docs/                    ← technical documentation
└── scripts/                 ← Windows batch scripts
```

---

## Installation

### Prerequisites

- Python 3.10 or newer
- Windows (batch scripts provided; adapt for Linux/macOS if needed)
- VS Code (recommended)

### First-time setup

```bat
scripts\setup.bat
```

This will:
1. Create a `.venv` virtual environment
2. Install all dependencies from `requirements.txt`
3. Copy `.env.example` → `.env`

---

## Environment Variables

Copy `.env.example` to `.env` and adjust as needed:

| Variable | Default | Description |
|----------|---------|-------------|
| `APP_NAME` | `GridGuard AI` | Application name |
| `DATABASE_URL` | `sqlite:///./gridguard.db` | SQLite file path |
| `LOG_LEVEL` | `INFO` | Logging verbosity |
| `API_HOST` | `127.0.0.1` | Uvicorn bind address |
| `API_PORT` | `8000` | Uvicorn port |
| `CORS_ORIGINS` | `http://localhost:3000,...` | Allowed frontend origins |
| `SIMULATOR_API_URL` | `http://localhost:8000` | Backend URL for simulator |

---

## Running FastAPI

```bat
scripts\run_backend.bat
```

- API: `http://localhost:8000`
- Interactive docs: `http://localhost:8000/docs`
- Alternative docs: `http://localhost:8000/redoc`

---

## Running the Simulator

Start the backend first, then in a second terminal:

```bat
scripts\run_simulator.bat
```

The simulator sends one telemetry payload every ~5 seconds to `/api/telemetry`.

---

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/health` | Backend health check |
| POST | `/api/telemetry` | Submit telemetry |
| GET | `/api/telemetry/latest` | Most recent telemetry record |
| GET | `/api/telemetry` | Query telemetry history |
| GET | `/api/equipment` | List all equipment |
| GET | `/api/equipment/{id}` | Get specific equipment |
| GET | `/api/alerts` | List alerts |
| GET | `/api/analytics/summary` | Overall summary |
| GET | `/api/analytics/energy` | Energy analytics |
| GET | `/api/analytics/health` | Health analytics |
| GET | `/api/forecast` | Energy forecast |
| GET | `/api/anomalies` | Anomaly records |
| WS | `/ws/telemetry` | Real-time telemetry stream |

---

## AI Modules

### Anomaly Detection
- Algorithm: Isolation Forest (scikit-learn)
- Features: voltage, current, power, temperature, energy
- Output: `anomaly_score`, `classification` (NORMAL/ANOMALY), `severity`
- **Prototype only** — trained on synthetic data

### Predictive Maintenance
- Rule-based health scoring from recent sensor trends
- Output: `health_score` (0–100), `risk_level`, `risk_factors`, `recommendation`
- **Prototype only** — no real failure data used

### Energy Forecasting
- Rolling/weighted average baseline approach
- Output: `predicted_energy_wh`, confidence note
- **Prototype only** — limited historical data

---

## Testing

```bat
scripts\run_tests.bat
```

Or directly:

```bash
.venv\Scripts\python.exe -m pytest tests/ -v --tb=short
```

Current Phase 2 baseline: **109 passed, 0 failed**.

---

## ESP32 Integration

See [`firmware/esp32/README.md`](firmware/esp32/README.md).

> **Not hardware-tested.** The firmware files exist and demonstrate the intended integration. Follow [commissioning](docs/HARDWARE_COMMISSIONING.md) before any upload. See [`docs/hardware_connections.md`](docs/hardware_connections.md) for wiring details.

---

## Web Frontend Dashboard

A 6-page HTML/CSS/Vanilla JavaScript operations dashboard is implemented in `frontend/` and served by FastAPI at `http://localhost:8000/dashboard/`. It connects via:

- Versioned REST APIs (`/api/v1/...` and legacy `/api/...`)
- WebSocket `/ws/telemetry` (live telemetry, heartbeats, stale detection, and alert lifecycle events)

---

## Limitations

- Trained on synthetic / simulated data only
- No real industrial validation
- SQLite is suitable for prototype scale only
- Operator and device keys required. See [access audit](docs/SECURITY_AUDIT.md).
- Hardware integration not yet physically tested

---

## Future Improvements

- Real ESP32 hardware integration and validation
- Frontend dashboard (React or similar)
- Authentication (JWT)
- Model retraining pipeline with real data
- MQTT support for ESP32 → broker → backend
- Docker deployment
- PostgreSQL for production scale

---

*GridGuard AI — Hackathon Prototype | Domain: Intelligent AI-Enabled Operational Ecosystems for Energy & Utilities*
