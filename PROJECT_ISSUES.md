# GRIDGUARD AI — Project Issues & Technical Debt

## Phases 6–11 · current record

ISS-01 remains open for hardware. Compilation produced a LiquidCrystal I2C AVR compatibility warning. ISS-02 is locally mitigated. Shared role keys, trusted joblib files, proxy controls and external security verification remain release risks. ISS-03 remains open for field data. ISS-04 fallback threshold audit remains open. ISS-05 confirmed no Git repository, but .env exists and was left unchanged. ISS-06 Chrome testing completed locally. An additional 404 resource was logged. Long-duration device and browser testing remain pending. See [security audit](docs/SECURITY_AUDIT.md).

[Delivery and file inventory](docs/DELIVERY.md)

## Historical record before Phase 6

| ID | Severity | Area | Description | Status |
|---|---|---|---|---|
| **ISS-01** | **High** | Hardware / Firmware | `firmware/esp32/gridguard_esp32.ino` compiled cleanly via `arduino-cli` (ESP32 core `3.3.8`) and passed FastAPI integration, but physical bench calibration (`5V→3.3V` ACS712 divider, voltage divider ratio, LCD address) and hardware upload are not yet performed. | Compiled (`TESTED`); physical hardware validation pending (Task 3.3) |
| **ISS-02** | **High** | Security | No API or WebSocket authentication/authorization; `CORS_ORIGINS` default includes `null`. | Open (Phase 6) |
| **ISS-03** | **High** | AI/ML | Anomaly detection is trained on synthetic `NORMAL` data with no held-out metrics; predictive maintenance is a rule-based heuristic; forecasting is an unbenchmarked EWMA baseline. | Open (Phase 5) |
| **ISS-04** | **Medium** | Config | `backend/services/alert_engine.py` fallback anomaly thresholds (`-0.1`/`-0.3`) do not match `config/thresholds.yaml` (`-0.63`/`-0.70`). | Open |
| **ISS-05** | **Medium** | Environment | Git repository is not initialized in `D:\GRIDGUARD-AI-master`; `.env` file does not exist (defaults used). | Open |
| **ISS-06** | **Low** | Testing | Live browser E2E dashboard tests have not been executed (JS syntax, 6-page 200 OK serving, and backend/WS source isolation are verified). | Open (Phase 7) |
