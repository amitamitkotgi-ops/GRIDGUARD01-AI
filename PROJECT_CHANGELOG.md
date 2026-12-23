# GRIDGUARD AI — Project Changelog

## Phases 6–11 · current record

6. Added role checks, expiring sessions, restricted CORS, JSON logs, cleanup, pagination and indexed backup/retention support.
7. Added diagnostic mode, asynchronous DS18B20 conversion, CA-authenticated telemetry and latest-frame queue.
8. Scoped duplicate detection, WS status and forecasts by source. Added paired measurement reporting.
9. Added chronological evaluation, artifact checks and heuristic explanations.
10. Fixed mobile overflow, filtered socket reconnects, reduced chart redraws and prevented dashboard-triggered simulator startup.
11. Added validated production profile, backup script, local recovery drill and deployment guide.

[Delivery and file inventory](docs/DELIVERY.md)

## Historical record before Phase 6

## [Phase 5 — Final Industrial UI/UX Implementation] — 2026-12-24
- Added global toast notification system (`GridGuardToast.show`) in `frontend/js/app.js` + `frontend/css/components.css` for mode switches, alert actions, settings saves, and simulator feedback.
- Added `Escape` key exit for Presentation Mode (`frontend/js/dashboard.js`) and theme-aware `.chart-tooltip` styling (`frontend/css/components.css`).
- Added Alert Detail modal (`#alert-detail-modal`) in `frontend/pages/alerts.html` + `frontend/js/alerts.js` displaying full alert ID, equipment, timestamps (`created`, `acknowledged`, `resolved`), and description.
- Replaced static CLI-only simulator note in `frontend/pages/settings.html` + `frontend/js/settings.js` with interactive Simulator & Telemetry Configuration (scenario selector, Start/Stop/Reset, live state/sample count, and configurable stale telemetry threshold).

## [SCADA UI/UX Redesign] — 2026-12-24
- Applied exact industrial SCADA colour tokens (`#101B2D`, `#17263B`, `#F3F6FA`, `#FFFFFF`, `#64748B`, `#E2E8F0`, `#06B6D4`, `#2563EB`, `#16A34A`, `#F59E0B`, `#DC2626`) in `frontend/css/design-system.css`.
- Added interactive hover tooltips (exact timestamp + value + unit) to `frontend/js/charts.js`.
- Upgraded `index.html` + `dashboard.js` with per-KPI Normal/Warning/Critical badges, real trend deltas, and live Temperature History & Energy Consumption charts.
- Added Equipment Overview table (`equipment.html`), Alert search bar (`alerts.html`), and AI Anomaly Statistics strip (`analytics.html`).

## [Phase 4 — Global Demo Mode & Real Hardware Mode] — 2026-12-24
- Added database-level `source` (`hardware` | `simulator`) filtering across `GET /telemetry`, `/telemetry/latest`, `/alerts`, `/analytics/summary`, `/analytics/energy`, `/analytics/health`, `/forecast`, and `/anomalies`, plus server-side WebSocket `source` filtering (`?source=...` and `subscribe` messages).
- Added global `DEMO MODE` / `REAL HARDWARE MODE` header selector across all 6 dashboard pages (`localStorage` persisted, confirmation prompt, clears stale state and reloads on switch).
- Fixed `inferSource()` in `app.js` so `source="simulator"` is never mislabeled as `ESP32`; added `source` column to `export.js` CSV exports; added `N/A` display for `null` temperature.
- Added Demo Mode simulator controls (`NORMAL`..`EQUIPMENT_DEGRADATION` + Start/Stop/Reset), Real Hardware connection status (`WAITING FOR FIRST DATA` / `CONNECTED` / `STALE` / `DISCONNECTED`), and Presentation Mode on `index.html`.
- Added `tests/test_source_isolation.py` (`3` integration tests); full suite now `112 passed, 0 failed`.

## [Phase 3, Task 2 — Clean ESP32 Firmware Implementation] — 2026-12-24
- Replaced dual-sketch INA219 file in `firmware/esp32/gridguard_esp32.ino` with a single clean sketch for `0–25V` voltage sensor (`GPIO34`), conditioned `ACS712ELC-30A` (`GPIO35`), `DS18B20` (`GPIO4`), and `16×2 I2C LCD` (`GPIO21`/`22`).
- Verified compilation using Arduino IDE bundled `arduino-cli.exe` against ESP32 Core `3.3.8` (`1,094,728` bytes flash / `50,408` bytes RAM, `0` sketch errors) and verified hardware payload ingestion against `POST /api/v1/telemetry`.
- Updated `docs/hardware_connections.md`, `PROJECT_TEST_REPORT.md`, and `PROJECT_MASTER_TRACKER.md`.
- Added `firmware/esp32/secrets.h.example` (gitignored `secrets.h`), provisional calibration constants in `config.h`, NTP UTC timestamps, `"source": "hardware"`, `temperature_c: null` fault handling, and exponential HTTP backoff.
- Documented implementation and manual calibration steps in `docs/PHASE_3_FIRMWARE_IMPLEMENTATION.md` and `docs/PHASE_3_SENSOR_CALIBRATION.md`.

## [Phase 3, Task 1 — Hardware & Firmware Audit] — 2026-12-24
- Audited `firmware/esp32/gridguard_esp32.ino`, `config.h`, `docs/hardware_connections.md`, and backend telemetry contract (`docs/PHASE_3_HARDWARE_AUDIT.md`).
- Identified uncompilable dual-sketch firmware, missing `"source": "hardware"`, DS18B20 `0.0°C` fabrication defect, and `5V→3.3V` level-conditioning requirements for `ACS712ELC-30A` (`GPIO35`) and `16x2 I2C LCD` (`GPIO21`/`22`).

## [Phase 2 Complete] — 2026-12-24
- **Task 2.1 (API Versioning):** Mounted all REST routers under `/api/v1/*` while preserving `/api/*`; documented in `docs/api_documentation.md`.
- **Task 2.2 (Telemetry Data Contract):** Added `source` (`hardware` | `simulator`), finite numeric validation, UTC timestamp normalization, and nullable `temperature_c` support across schema, ORM, data processor, alert engine, and anomaly inference.
- **Task 2.3 (Sensor Data Quality Engine):** Added `backend/services/data_quality.py` (missing, faults, DS18B20 `-127°C`, stale/future, duplicate, `P = V×I` consistency) and gated `INVALID` readings from AI inference.
- **Task 2.4 (WebSocket Upgrade):** Added multi-client metadata, `heartbeat`/`telemetry_status` events, inactive client cleanup, and fixed `frontend/js/websocket.js` stale timer reset.
- **Task 2.5 (Alert Management):** Added `PATCH /alerts/{id}/acknowledge` & `/resolve`, `acknowledged_at`/`resolved_at` columns, WebSocket `alert_event` broadcasts, and UI action buttons in `frontend/js/alerts.js`.
- **Task 2.6 (Equipment Management):** Extended `Equipment` model, added `POST /equipment` & `PATCH /equipment/{id}`, status/type filtering, and frontend registration/edit UI.
- **Task 2.7 (Database Hardening):** Enabled SQLite `PRAGMA foreign_keys=ON` & `WAL` mode, implemented versioned `schema_migrations` (`001`–`003`) with online SQLite backup and startup integrity checks.
- **Task 2.8 (Simulator Reproducibility):** Added `SimulatorConfig`, `SimulatorEngine` (isolated `random.Random(seed)`), and `/simulator/*` lifecycle control APIs.
- **Task 2.9 (Final Audit):** Verified `109 passed, 0 failed`, `40` OpenAPI paths, Python/JS syntax checks, and created Phase 2 audit & readiness reports.

## [Phase 0 & Phase 1] — 2026-12-23
- Created Python 3.11.9 `.venv`, installed `requirements.txt`, created `scripts/check_*.py` and `scripts/run_tests.py`, and produced initial codebase audit & knowledge base in `docs/`.
