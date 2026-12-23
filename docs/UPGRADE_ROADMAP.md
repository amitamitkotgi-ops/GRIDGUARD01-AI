# GRIDGUARD AI — Industrial Upgrade Roadmap & Target Architecture

> **Status:** Proposal for Phase 2–10. **No Phase 2+ code changes will begin until user approval.**  
> **Constraint:** Strictly DC-based monitoring (no AC measurement).

---

## 1. Recommended Target Architecture & `/api/v1` Route Mapping

Preserve existing `/api/*` routes for backward compatibility while introducing versioned `/api/v1/*` routers:

| Existing Endpoint | Proposed `/api/v1` Group | Planned Enhancements |
|---|---|---|
| `GET /api/health` | `GET /api/v1/health` | Include model status, DB pragma/WAL status, uptime |
| `GET /api/equipment`, `/{id}` | `/api/v1/equipment` | Add `POST` (register), `PATCH` (update rated DC voltage/status), sensor registry |
| `POST/GET /api/telemetry` | `/api/v1/telemetry` | Add `source`, `data_quality`, duplicate check, nullable optional sensors |
| `GET /api/analytics/energy` | `/api/v1/energy` | DC energy integration, time-windowed power/energy stats |
| *(New)* | `/api/v1/temperature` | Thermal trend, rate-of-change (`°C/min`), thermal anomaly status |
| *(New)* | `/api/v1/vibration` | RMS, peak acceleration, crest factor, FFT (activated when accelerometer is fitted) |
| `GET /api/anomalies` | `/api/v1/anomalies` | Anomaly events with feature attribution (SHAP/contributions) |
| `GET /api/forecast` | `/api/v1/predictions` | Unified predictions & model version metadata |
| `GET /api/analytics/health` | `/api/v1/maintenance` | Health assessment + maintenance log CRUD |
| `GET /api/alerts` | `/api/v1/alerts` | Add `PATCH /{alert_id}/acknowledge` and `PATCH /{alert_id}/resolve` |
| *(New)* | `/api/v1/reports` | CSV/JSON historical exports & summary reports |
| *(New)* | `/api/v1/system` | Diagnostics, active config summary (no secrets), DB backup trigger |

---

## 2. Dataset & Database Engineering Plan
- **Dataset Directory Structure (Phase 3):** `data/raw/`, `data/processed/`, `data/features/`, `data/training/`, `data/validation/`, `data/testing/`, `data/synthetic/`, `data/knowledge/` — with strict `source` (`hardware` vs `simulator`) separation.
- **SQLite Enhancements (Phase 3):** Enable `PRAGMA foreign_keys=ON` and `WAL` mode; add `sensor_registry`, `maintenance_records`, and `system_logs` tables via non-destructive migrations; implement automated SQLite backup script.

---

## 3. AI/ML Scientific Quality Roadmap (Phase 6–8)
1. **Anomaly Detection:** Time-aware train/val/test split; compare Isolation Forest with statistical multivariate baselines; log precision/recall/F1 on labeled synthetic test scenarios; add SHAP feature attribution.
2. **Energy Forecasting:** Time-aware backtesting; benchmark Random Forest and XGBoost against current EWMA baseline.
3. **Temperature Intelligence:** Rate-of-change (`dT/dt`), thermal resistance (`temp_per_watt`) drift detection.
4. **Vibration Intelligence:** RMS, peak, crest factor, and FFT frequency analysis once accelerometer hardware/simulator channel is integrated.
5. **Predictive Maintenance:** Honest multi-signal health scoring with explicit confidence/data-sufficiency flags (no unvalidated RUL claims).

---

## 4. Prioritized Execution Phases (Awaiting Approval)

| Phase | Scope | Key Deliverables |
|---|---|---|
| **Phase 0 & 1** | **Completed** | `.venv` (Python 3.11.9), check scripts, 57 passing tests, audit & knowledge base |
| **Phase 2** | Software Architecture & Backend Prep | `/api/v1` router structure, Sensor Data Quality Engine, aligned `thresholds.yaml` fallbacks, WS & analytics tests, seeded simulator |
| **Phase 3** | Database & Telemetry Data Engineering | SQLite WAL/FK pragmas, `sensor_registry`/`maintenance_records` migrations, `data/*` hierarchy, backup script |
| **Phase 4** | Real-Time Industrial Monitoring | Enhanced WebSocket heartbeats, stale-stream detection, `source` enforcement |
| **Phase 5** | Professional Dashboard Upgrade | Industrial SCADA/HMI refinements, alert ack/resolve UI, temperature/vibration panels |
| **Phase 6** | AI/ML Validation & Improvement | Train/val/test pipeline, model metadata registry, SHAP explainability, RF/XGBoost forecast |
| **Phase 7** | Temperature & Vibration Intelligence | `dT/dt` thermal analytics + FFT/RMS vibration service |
| **Phase 8** | Predictive Maintenance & Alerts | Maintenance records workflow + multi-signal health rules |
| **Phase 9** | Industrial Analytics & Reporting | `/api/v1/reports` exports & diagnostic views |
| **Phase 10** | Integration Testing & Deployment | End-to-end tests, `ruff` quality checks, deployment/runbook docs |
