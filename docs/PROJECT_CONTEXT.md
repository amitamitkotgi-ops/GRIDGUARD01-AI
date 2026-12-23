# GRIDGUARD AI — Project Context

> **Domain:** Industrial DC Energy Monitoring, Equipment Health & Predictive Maintenance Platform  
> **Constraint:** **Strictly DC-based.** Do not introduce AC electrical measurement, AC power monitoring, or AC hardware.  
> **Current Phase:** Phase 0 (Environment Setup & Validation) + Phase 1 (Project Understanding & Architectural Audit)

## 1. Purpose & Scope
GridGuard AI monitors low-voltage DC industrial equipment (currently a 12V DC motor prototype, `MOTOR_001`) using electrical telemetry (voltage, current, power, cumulative energy) and thermal telemetry (temperature), with future support for DC cooling fans, DC relays, and vibration sensors.

It supports two explicit data sources:
- **Hardware (`ESP32`):** ESP32 DevKit V1 + INA219 (I2C DC power sensor) + DS18B20 (OneWire temperature sensor) — *firmware stub exists, not yet physically hardware-tested*.
- **Simulator (`SIMULATOR`):** Software telemetry generator (`simulator/sensor_simulator.py`) modeling 6 DC operating scenarios.

## 2. Verified Environment (Windows 11)
- **Interpreter:** Python `3.11.9` in isolated `.venv` (`D:\GRIDGUARD-AI-master\.venv\Scripts\python.exe`)
- **Package Manager:** `pip 26.3.1`
- **Backend:** FastAPI `0.168.4` + Uvicorn `0.58.0` + SQLAlchemy `2.1.10` (SQLite) + Pydantic `2.14.4`
- **ML Stack:** `scikit-learn 1.9.1`, `pandas 3.1.2`, `numpy 2.4.6`, `joblib 1.6.0`
- **Test Runner:** `pytest 9.2.0` (`57 passed` baseline)
- **Version Control:** Git is **not initialized** in `D:\GRIDGUARD-AI-master`.

## 3. Knowledge Base Index
- [PROJECT_KNOWLEDGE_BASE.md](PROJECT_KNOWLEDGE_BASE.md) — Module map, dependency graph, and ESP32 vs. Simulator data flows
- [EXISTING_PROJECT_AUDIT.md](EXISTING_PROJECT_AUDIT.md) — Feature implementation-status matrix, layer-by-layer audit, security & technical debt
- [TELEMETRY_DATA_CONTRACT.md](TELEMETRY_DATA_CONTRACT.md) — Formal DC hardware-to-software telemetry schema & data quality rules
- [UPGRADE_ROADMAP.md](UPGRADE_ROADMAP.md) — Target industrial architecture, `/api/v1` mapping, AI/ML framework, and Phases 2–10 plan
