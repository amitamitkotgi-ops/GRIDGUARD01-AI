# GRIDGUARD AI — Hardware Integration Readiness Checklist

> **Status:** Software backend is **READY** to receive `source="hardware"` DC telemetry. **Physical ESP32, INA219, and DS18B20 hardware have NOT been tested yet.**

---

## 1. Software Readiness (Verified)
- [x] **Telemetry Endpoint:** `POST /api/v1/telemetry` (and `/api/telemetry`) accepts JSON payloads with `source="hardware"`.
- [x] **Equipment Registry:** `MOTOR_001` is seeded automatically; additional DC assets can be registered via `POST /api/v1/equipment`.
- [x] **Sensor Fault Handling:** `temperature_c: null` is accepted and stored as `NULL` (never converted to `0.0`); DS18B20 `-127.0°C` sentinel is flagged `DISCONNECTED_SENSOR_TEMPERATURE` and blocked from AI predictions.
- [x] **DC Power Consistency:** `data_quality.py` cross-checks `power_w` against `voltage_v * current_a` (`max(1.0 W, 10%)`).
- [x] **Source Separation:** `hardware` and `simulator` records are tagged in `telemetry.source` and WebSocket broadcasts.

## 2. Required Firmware & Hardware Verification Before Field Test
- [ ] **Firmware Payload Update:** Update `firmware/esp32/gridguard_esp32.ino` (deferred to firmware phase) to include `"source": "hardware"`, send `null` when DS18B20 returns `DEVICE_DISCONNECTED_C` (`-127.0`), and send UTC ISO-8601 timestamps via NTP.
- [ ] **Credentials & Endpoint:** Configure Wi-Fi SSID/password and backend LAN IP in `firmware/esp32/config.h` (never commit real credentials).
- [ ] **Wiring & Safety Check:** Verify INA219 I2C (`GPIO 21/22`), DS18B20 (`GPIO 4` + `4.7kΩ` pull-up), and separate 3.3V/5V ESP32 supply from 12V DC motor supply (`docs/hardware_connections.md`).
- [ ] **End-to-End Bench Test:** Flash ESP32, confirm `POST /api/v1/telemetry` returns `201`, verify `source="hardware"` in `GET /api/v1/telemetry/latest` and dashboard `ESP32` badge, and test DS18B20 disconnect behavior.
