# GRIDGUARD AI — Project Test Report

## Phases 6–11 · current record

Baseline 113 passed. Phase 6 initial run had four failures (index creation before table creation and a wrong HTTP verb in a new test). After correction 116 passed in phases 6, 7 and 8. Phases 9 and 10 passed 118. Phase 11 passed 120 including real simulator thread shutdown, both source-denial directions, expired session, production origins, restoration and retention. Starlette TestClient and pytest-asyncio deprecation warnings remain. Python compileall, node --check and read-only integrity checks ran through scripts/gate.ps1. The final suite took 9.45 seconds.

Original database 2 equipment, 329 simulator rows, zero hardware, 14 alerts, 802 predictions, 18 indexes. Recovery on a separate copy preserved counts and added four indexes. Two successful local rehearsals. See [performance](docs/PERFORMANCE_TEST_REPORT.md), [firmware](docs/HARDWARE_COMMISSIONING.md) and [research](docs/AI_ML_VALIDATION_REPORT.md).

[Delivery and file inventory](docs/DELIVERY.md)

## Historical record before Phase 6

> **Executed:** 2026-12-24  
> **Interpreter:** `D:\GRIDGUARD-AI-master\.venv\Scripts\python.exe` (`Python 3.11.9`)

## 1. Automated Pytest Suite
Command: `.venv\Scripts\python.exe -m pytest tests/ -v --tb=short`
- **Collected:** `112`
- **Passed:** `112`
- **Failed:** `0`
- **Skipped:** `0`
- **Duration:** `10.70s`
- **Warnings:** `StarletteDeprecationWarning` (`httpx` / `TestClient`), `pytest-asyncio` `asyncio_default_fixture_loop_scope` notice.

### Test Breakdown by Module
- `tests/test_alerts.py` — 6 passed
- `tests/test_anomaly.py` — 7 passed
- `tests/test_api.py` — 27 passed
- `tests/test_data_quality.py` — 12 passed
- `tests/test_database.py` — 5 passed
- `tests/test_equipment.py` — 7 passed
- `tests/test_forecasting.py` — 8 passed
- `tests/test_migrations.py` — 4 passed
- `tests/test_services.py` — 11 passed
- `tests/test_simulator.py` — 10 passed
- `tests/test_simulator_reproducibility.py` — 7 passed
- `tests/test_source_isolation.py` — 3 passed
- `tests/test_websocket.py` — 6 passed

## 2. Static, Syntax & Integrity Checks
- **Python Syntax (`compileall`):** Passed (`backend/`, `ai_models/`, `simulator/`, `config/`, `scripts/`).
- **JavaScript Syntax (`node --check` v24.16.0):** Passed (`12/12` files in `frontend/js/`).
- **OpenAPI Schema (`app.openapi()`):** Passed (`40` paths registered across `/api/v1/*` and `/api/*`).
- **Environment & Dependency Scripts:** `check_environment.py` (`0` failures, `2` warnings), `check_dependencies.py` (`0` failures), `check_project.py` (`0` failures).
- **Physical ESP32 Hardware Tests & Live Browser E2E:** Not run (physical hardware not connected).
- **ESP32 Firmware Compilation (`arduino-cli`, ESP32 Core `3.3.8`, `esp32:esp32:esp32`):** **PASSED** (`exit code 0`, `1,094,728` bytes flash [83%], `50,408` bytes dynamic memory [15%]). Warnings only in third-party `LiquidCrystal_I2C` and `OneWire` libraries.
- **Hardware-to-Backend Integration (`POST /api/v1/telemetry` with `source="hardware"` and `temperature_c=null`):** **PASSED** (isolated SQLite test).
