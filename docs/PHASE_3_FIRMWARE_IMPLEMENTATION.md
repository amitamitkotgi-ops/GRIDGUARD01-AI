# GRIDGUARD AI — Phase 3, Task 2: ESP32 Firmware Implementation

> **Status:** Firmware compiled cleanly via `arduino-cli` against ESP32 Core `3.3.8` (`esp32:esp32:esp32`) and verified against FastAPI `TelemetryCreate` + `POST /api/v1/telemetry`. **Not yet uploaded or tested on physical hardware.**

---

## 1. Files Created & Modified
- [firmware/esp32/gridguard_esp32.ino](../../firmware/esp32/gridguard_esp32.ino) — Single clean sketch (1 `setup()`, 1 `loop()`), replacing the previous dual-sketch INA219 file.
- [firmware/esp32/config.h](../../firmware/esp32/config.h) — Centralized pin mapping, provisional calibration constants, timing, and secret fallback macros.
- [firmware/esp32/secrets.h.example](../../firmware/esp32/secrets.h.example) — Safe template for local `secrets.h` (gitignored in `.gitignore`).

## 2. Firmware Architecture
- **Non-blocking `loop()`:** Uses `millis()` intervals for `SAMPLE_INTERVAL_MS` (`5000 ms`), `LCD_REFRESH_MS` (`1000 ms`), `WIFI_RETRY_INTERVAL_MS` (`10000 ms`), and exponential HTTP backoff (`5000 ms` → `60000 ms`).
- **Sensor Functions:** `readVoltageV()`, `readCurrentA()`, `readTemperatureC()`, `updateLcd()`, `buildTelemetryJson()`, `postTelemetryWithBackoff()`.
- **Fault Isolation:** If DS18B20 is disconnected (`-127.0°C`) or uninitialized (`85.0°C`), `temperature_c` is serialized as JSON `null` and electrical telemetry (`V`, `I`, `P`, `E`) continues uninterrupted.

## 3. Proposed GPIO Mapping & Electrical Safety
| Signal | Pin | Electrical Constraint |
|---|---|---|
| Voltage Sensor Out | `GPIO34` | ADC1_CH6 input-only; `<= 3.3V` (`ADC_MAX_SAFE_MV = 3300 mV`) |
| ACS712 Conditioned Out | `GPIO35` | ADC1_CH7 input-only; **requires `5V→3.3V` divider** (`<= 3.3V`) |
| DS18B20 DATA | `GPIO4` | OneWire with `4.7kΩ` pull-up to `3.3V` |
| I2C LCD SDA / SCL | `GPIO21` / `GPIO22` | Requires `3.3V↔5V` bidirectional level shifter if LCD has `5V` pull-ups |

## 4. Backend Payload Example (`POST /api/v1/telemetry`)
```json
{
  "timestamp": "2026-12-24T03:45:00Z",
  "device_id": "ESP32_001",
  "equipment_id": "MOTOR_001",
  "source": "hardware",
  "voltage_v": 12.1,
  "current_a": 1.5,
  "power_w": 18.15,
  "temperature_c": null,
  "energy_wh": 0.025208,
  "status": "normal"
}
```

## 5. Required Arduino Libraries
- `WiFi`, `HTTPClient`, `Wire` (built-in ESP32 Arduino Core)
- `ArduinoJson` (v7 or v6 `JsonDocument`)
- `OneWire` + `DallasTemperature`
- `LiquidCrystal_I2C`
