# GRIDGUARD AI delivery
Software and security are NOT READY for external production. Hardware PENDING. AI/ML PROTOTYPE. Deployment LOCALLY VERIFIED. No live endpoint, credentials, certificates, scheduled tasks or device uploads were provisioned. The temporary verification servers shut down cleanly.

| Phase | Outcome | Evidence |
|---|---|---|
| 6 | Operator and device keys, session expiry, route and WS guards, source checks, restricted CORS, JSON logging and retention. 116 passed. | [Security](SECURITY_AUDIT.md) |
| 7 | Diagnostic firmware built, LCD compatibility warning. 116 software tests passed. Bench signoff pending. | [Checklist](HARDWARE_COMMISSIONING.md) |
| 8 | Source-specific freshness, duplicate checks, alert events and forecasts. Reference error calculator. 116 passed. | [Field protocol](REAL_TELEMETRY_VALIDATION.md) |
| 9 | Separate chronological experiment, synthetic F1 0.928. Five forecast hours. No artifact replacement. 118 passed. | [Evaluation](AI_ML_VALIDATION_REPORT.md) |
| 10 | Six pages, four viewport sizes, 34 screenshots and loopback timings. 118 passed. | [Performance](PERFORMANCE_TEST_REPORT.md) |
| 11 | 120 passed from a baseline of 113. Single-worker production profile and recovery tested locally. | [Startup and rollback](PRODUCTION_DEPLOYMENT_GUIDE.md) |

## Storage and rollout
Original gridguard.db matched the pre-work archive byte for byte after verification. Migration 004 on copies adds telemetry (source, equipment_id, timestamp) and (source, timestamp), alerts (status, timestamp) and (telemetry_id, timestamp). Indexes increased from 18 to 22. Counts remained 329 telemetry, 14 alerts and 802 predictions. The next startup against the original database will apply the migration. See [recovery](BACKUP_AND_RECOVERY.md). No retention applied to historical data.

Use the [PowerShell launch commands](PRODUCTION_DEPLOYMENT_GUIDE.md) for a separate preview. Read [test history](../PROJECT_TEST_REPORT.md) for failures and corrections. Release depends on secure target provisioning, approved secrets, proxy controls, TLS and recovery verification at the target. Physical commissioning and independently labelled field data are separate acceptance gates.

## Modified files
- `.env.example`
- `.gitignore`
- `PROJECT_ARCHITECTURE.md`
- `PROJECT_CHANGELOG.md`
- `PROJECT_ISSUES.md`
- `PROJECT_MASTER_TRACKER.md`
- `PROJECT_ROADMAP.md`
- `PROJECT_TEST_REPORT.md`
- `README.md`
- `ai_models/anomaly_detection/predict.py`
- `ai_models/predictive_maintenance/predict.py`
- `backend/api/routes/alerts.py`
- `backend/api/routes/health.py`
- `backend/api/routes/telemetry.py`
- `backend/api/routes/websocket.py`
- `backend/database/init_db.py`
- `backend/database/migrations.py`
- `backend/main.py`
- `backend/services/analytics_service.py`
- `backend/services/data_quality.py`
- `backend/services/forecasting_service.py`
- `backend/services/prediction_service.py`
- `backend/services/simulator_service.py`
- `backend/utils/logger.py`
- `config/settings.py`
- `docs/hardware_connections.md`
- `firmware/esp32/README.md`
- `firmware/esp32/config.h`
- `firmware/esp32/gridguard_esp32.ino`
- `firmware/esp32/secrets.h.example`
- `frontend/css/components.css`
- `frontend/js/api.js`
- `frontend/js/charts.js`
- `frontend/js/dashboard.js`
- `frontend/js/export.js`
- `frontend/js/settings.js`
- `frontend/js/websocket.js`
- `scripts/run_backend.bat`
- `simulator/sensor_simulator.py`
- `tests/conftest.py`
- `tests/test_alerts.py`
- `tests/test_api.py`
- `tests/test_data_quality.py`
- `tests/test_equipment.py`
- `tests/test_simulator_reproducibility.py`
- `tests/test_source_isolation.py`
- `tests/test_websocket.py`

## New files
- `backend/security.py`
- `docs/AI_ML_VALIDATION_REPORT.md`
- `docs/BACKUP_AND_RECOVERY.md`
- `docs/DELIVERY.md`
- `docs/HARDWARE_COMMISSIONING.md`
- `docs/PERFORMANCE_TEST_REPORT.md`
- `docs/PRODUCTION_DEPLOYMENT_GUIDE.md`
- `docs/REAL_TELEMETRY_VALIDATION.md`
- `docs/SECURITY_AUDIT.md`
- `docs/experiment.json`
- `scripts/accuracy.py`
- `scripts/backup.ps1`
- `scripts/evaluate.py`
- `scripts/gate.ps1`
- `scripts/recovery_check.py`
- `scripts/storage.py`
- `scripts/verify_local.py`
- `tests/test_evaluation.py`
- `tests/test_security.py`

## Chrome evidence
- `docs/screenshots/1366-alerts.png`
- `docs/screenshots/1366-analytics.png`
- `docs/screenshots/1366-dashboard.png`
- `docs/screenshots/1366-equipment.png`
- `docs/screenshots/1366-maintenance.png`
- `docs/screenshots/1366-settings.png`
- `docs/screenshots/1600-alerts.png`
- `docs/screenshots/1600-analytics.png`
- `docs/screenshots/1600-dashboard.png`
- `docs/screenshots/1600-equipment.png`
- `docs/screenshots/1600-maintenance.png`
- `docs/screenshots/1600-settings.png`
- `docs/screenshots/390-alerts.png`
- `docs/screenshots/390-analytics.png`
- `docs/screenshots/390-dashboard.png`
- `docs/screenshots/390-equipment.png`
- `docs/screenshots/390-maintenance.png`
- `docs/screenshots/390-settings.png`
- `docs/screenshots/768-alerts.png`
- `docs/screenshots/768-analytics.png`
- `docs/screenshots/768-dashboard.png`
- `docs/screenshots/768-equipment.png`
- `docs/screenshots/768-maintenance.png`
- `docs/screenshots/768-settings.png`
- `docs/screenshots/btn-mode-demo.png`
- `docs/screenshots/btn-mode-real.png`
- `docs/screenshots/btn-presentation-mode.png`
- `docs/screenshots/btn-presentation-modepresentation-mode.png`
- `docs/screenshots/btn-sim-start.png`
- `docs/screenshots/btn-sim-stop.png`
- `docs/screenshots/loading.png`
- `docs/screenshots/notification.png`
- `docs/screenshots/offline.png`
- `docs/screenshots/theme-toggle.png`

## Local verification artifacts
The checkout has no Git metadata. This inventory covers authored files and evidence. Tests regenerated test_gridguard.db and interpreter caches. Playwright, psutil and an updated greenlet were installed in .venv. Local backups, disposable probes and logs are excluded from source control. Keep them private.
- `backups/7eb188ab0bf0/backups/restore_20261223T233423Z.db`
- `backups/7eb188ab0bf0/restore.db`
- `backups/7eb188ab0bf0/restore.db-shm`
- `backups/7eb188ab0bf0/restore.db-wal`
- `backups/7eb188ab0bf0/snapshot.db`
- `backups/7eb188ab0bf0/snapshot.db-shm`
- `backups/7eb188ab0bf0/snapshot.db-wal`
- `backups/9dbc30ae0837/backups/restore_20261223T233549Z.db`
- `backups/9dbc30ae0837/restore.db`
- `backups/9dbc30ae0837/restore.db-shm`
- `backups/9dbc30ae0837/restore.db-wal`
- `backups/9dbc30ae0837/snapshot.db`
- `backups/9dbc30ae0837/snapshot.db-shm`
- `backups/9dbc30ae0837/snapshot.db-wal`
- `backups/backups/probe-71a2dc35b5_20261223T233523Z.db`
- `backups/backups/probe-91fa73badf_20261223T233213Z.db`
- `backups/backups/probe-b520e99519_20261223T233611Z.db`
- `backups/backups/probe-c8346794eb_20261223T233046Z.db`
- `backups/gridguard_20261223T233426283Z.db`
- `backups/gridguard_esp32/config.h`
- `backups/gridguard_esp32/gridguard_esp32.ino`
- `backups/pre6.zip`
- `backups/probe-71a2dc35b5.db`
- `backups/probe-71a2dc35b5.db-shm`
- `backups/probe-71a2dc35b5.db-wal`
- `backups/probe-91fa73badf.db`
- `backups/probe-91fa73badf.db-shm`
- `backups/probe-91fa73badf.db-wal`
- `backups/probe-b520e99519.db`
- `backups/probe-b520e99519.db-shm`
- `backups/probe-b520e99519.db-wal`
- `backups/probe-c8346794eb.db`
- `backups/probe-c8346794eb.db-shm`
- `backups/probe-c8346794eb.db-wal`
- `baseline.log`
- `browser.log`
- `firmware.log`
- `gridguard.log`
- `phase10.log`
- `phase11.log`
- `phase6.log`
- `phase7.log`
- `phase8.log`
- `phase9.log`
- `recovery.log`
