# GRIDGUARD AI — Phase 3, Task 1: ESP32 Hardware & Firmware Compatibility Audit

> **Audit Date:** 2026-12-24  
> **Mode:** Audit Only (no firmware, backend, or database files modified; no physical hardware tested).  
> **Target Hardware:** ESP32 DevKit V1, 0–25V DC Voltage Sensor, ACS712ELC-30A, DS18B20, 16×2 I2C LCD.

---

## 1. Existing Firmware Assessment (`firmware/esp32/gridguard_esp32.ino` & `config.h`)

- **Critical Structural Defect:** `gridguard_esp32.ino` (413 lines) contains **two separate Arduino sketches pasted together** separated by `-------` at line 195, resulting in duplicate `#include`s, `setup()`, `loop()`, and global constants. **It cannot compile as-is.**
- **Hardware Mismatch:** Both sketches target `Adafruit_INA219` (I2C current/voltage sensor). Neither implements ADC reading for a `0–25V` voltage divider, `ACS712ELC-30A`, or `16×2 I2C LCD`.
- **`config.h`:** Defines `WIFI_SSID`, `WIFI_PASSWORD`, `API_URL` (`http://192.168.1.100:8000/api/telemetry`), `DEVICE_ID` (`ESP32_001`), `EQUIPMENT_ID` (`MOTOR_001`), and `SAMPLE_INTERVAL_MS` (`5000`), but Sketch 2 ignores `config.h` and hardcodes `https://gridguard-ai-api.onrender.com/api/telemetry` with `client.setInsecure()`.

---

## 2. Component Compatibility & GPIO Mapping Assessment

| Component | Proposed ESP32 Pin | Pin Characteristics | Compatibility Assessment |
|---|---|---|---|
| **0–25V DC Voltage Sensor** | `GPIO34` | ADC1_CH6, input-only, no internal pull-up/down | **Compatible with Wi-Fi** (ADC1). **Voltage limit warning** above `16.5V` input (see §3). |
| **ACS712ELC-30A Output** | `GPIO35` | ADC1_CH7, input-only, no internal pull-up/down | **Compatible with Wi-Fi** (ADC1). **Unsafe without 5V→3.3V divider** (see §3). |
| **DS18B20 DATA** | `GPIO4` | Digital GPIO (ADC2_CH0) | **Compatible** for OneWire digital bus with external `4.7kΩ` pull-up to `3.3V`. |
| **16×2 I2C LCD SDA** | `GPIO21` | Hardware I2C SDA (`Wire`) | **Compatible**, subject to I2C `5V` pull-up / level-shifter check. |
| **16×2 I2C LCD SCL** | `GPIO22` | Hardware I2C SCL (`Wire`) | **Compatible**, subject to I2C `5V` pull-up / level-shifter check. |

- **GPIO Conflicts:** None among `{34, 35, 4, 21, 22}`.

---

## 3. Electrical Safety Assessment

> **ESP32 Limit:** ESP32 GPIOs operate at `3.3V` (`~3.6V` abs max) and are **NOT 5V tolerant**.

1. **0–25V DC Voltage Sensor Module (Unverified actual resistor values on user's board):**
   - Standard 0–25V modules use a `30kΩ / 7.5kΩ` divider (ratio `0.2`, i.e. `5:1`).
   - At `25V` DC input, module output is `5.0V` (**unsafe for ESP32**). At `12V–14.5V` DC motor voltage, output is `2.4V–2.9V` (safe). Safe max input with a 5:1 divider on `3.3V` ADC is `16.5V` (or `~15.5V` for linear ADC reading).
   - **Action:** Measure actual module divider ratio before applying voltage; add a `3.3V` Zener/Schottky clamp or higher-ratio divider if bus voltage can exceed `16V`.
2. **ACS712ELC-30A Current Sensor:**
   - **Supply:** Requires `5V` VCC (`4.5V–5.5V`).
   - **Output:** Quiescent `2.50V` at `0A`; sensitivity `66 mV/A` (`0.52V–4.48V` across `±30A`).
   - **CRITICAL SAFETY RISK:** Above `+12.1A`, output exceeds `3.30V` (reaching `4.48V` at `30A`). **Do NOT connect ACS712 `VIOUT` directly to `GPIO35`.**
   - **Required Conditioning:** Use a resistor voltage divider (e.g., `10kΩ` top / `15kΩ` bottom → `0.6×` scaling so `5.0V → 3.0V`, `2.5V → 1.5V`) + `3.3V` input protection.
3. **DS18B20 Temperature Sensor:**
   - Power from `3.3V` (`3.0V–5.5V` supported); connect `4.7kΩ` pull-up from `GPIO4` to `3.3V` (never `5V`).
   - Handle `DEVICE_DISCONNECTED_C` (`-127.0°C`) and power-on `85.0°C` error by sending `temperature_c: null`.
4. **16×2 I2C LCD (PCF8574 Backpack):**
   - Usually powered at `5V` for contrast/backlight, and most PCF8574 backpacks have onboard `4.7kΩ` pull-ups to **5V**.
   - **Required:** Use a bidirectional I2C level shifter (`3.3V ↔ 5V`) on `GPIO21`/`GPIO22`, or verify/remove `5V` pull-ups and pull up to `3.3V`. Confirm I2C address (`0x27` or `0x3F`, unverified until scanned).

---

## 4. Sensor Calibration Requirements
- **ESP32 ADC:** Use `analogReadMilliVolts()` with `ADC_11db` attenuation and multi-sample averaging (e.g. 32–64 samples) to reduce ESP32 ADC noise/non-linearity.
- **Voltage Sensor:** Calibrate effective divider factor against a calibrated multimeter at `0V` and nominal `12V`.
- **ACS712ELC-30A:** Measure exact zero-current offset (`~1.5V` after `0.6×` divider) at `0A` load on startup/calibration, and scale by `1 / (0.066 * divider_ratio)`.

---

## 5. Backend Payload Compatibility (`backend/api/schemas/telemetry_schema.py`)

| Field | Backend Contract | Existing `gridguard_esp32.ino` | Status |
|---|---|---|---|
| `timestamp` | Required UTC ISO-8601 | Sketch 1: hardcoded `"2026-01-01T00:00:00Z"`; Sketch 2: NTP UTC | **Mismatch in Sketch 1** |
| `device_id` | Required `str` (1–64) | `"ESP32_001"` | Compatible |
| `equipment_id` | Required `str` (1–64, registered) | `"MOTOR_001"` | Compatible |
| `source` | `"hardware"` \| `"simulator"` (defaults `"simulator"` if omitted!) | **Omitted in both sketches** | **Missing (CRITICAL)** |
| `voltage_v` | Required `float` (`0–30 V`) | From INA219 | Needs ADC voltage sensor |
| `current_a` | Required `float` (`0–20 A`) | From INA219 | Needs ACS712 + divider |
| `power_w` | Required `float` (`0–300 W`) | `voltage_v * current_a` | Compatible |
| `temperature_c` | Optional `float \| null` (`-20–150 °C`) | Sketch 1 replaces `-127` with `0.0`; Sketch 2 aborts upload | **Defect** — must send `null` |
| `energy_wh` | Required `float` (`>= 0.0`) | `+= power_w * elapsed_s / 3600` | Compatible |
| `status` | Optional `str` | `"normal"` / `"warning"` / `"critical"` | Compatible |

---

## 6. Missing Libraries & Firmware Defects
- **Missing Libraries:** `LiquidCrystal_I2C` (for 16×2 I2C LCD); `Adafruit_INA219` is no longer needed for the new sensor stack. Retain `WiFi`, `HTTPClient`, `OneWire`, `DallasTemperature`, `ArduinoJson` (v6/v7).
- **Firmware Defects:**
  1. Two concatenated sketches (uncompilable).
  2. Missing `"source": "hardware"` field.
  3. Sketch 1 fabricates `0.0°C` on DS18B20 failure; Sketch 2 drops all electrical telemetry if DS18B20 is disconnected.
  4. Blocking `while` loops in `setup()` (`connectWiFi()`, NTP wait) risk watchdog resets or indefinite hang if Wi-Fi/NTP is unavailable.
  5. Sketch 2 uses `String` concatenation for JSON and `WiFiClientSecure.setInsecure()` to a hardcoded Render URL.

---

## 7. Hardware Risks & Recommended Implementation Sequence
- **Top Risks:** Over-voltage on `GPIO35` from `5V` ACS712 output; `5V` I2C pull-ups on `GPIO21`/`22`; unverified voltage divider ratio above `16.5V`.
- **Recommended Sequence (After User Approval):**
  1. **Bench Electrical Verification:** Measure voltage sensor divider ratio, ACS712 divider output at `0A`, and LCD I2C pull-ups/address (`0x27`/`0x3F`) with multimeter before connecting to ESP32.
  2. **Clean Firmware Rewrite (Single Sketch):** Replace `gridguard_esp32.ino` with one clean, non-blocking sketch using `config.h`, `ArduinoJson`, `OneWire`/`DallasTemperature`, `LiquidCrystal_I2C`, `analogReadMilliVolts()` for `GPIO34`/`GPIO35`, NTP UTC timestamps, `"source": "hardware"`, and `null` for disconnected DS18B20.
  3. **Independent Sensor Calibration:** Validate voltage, zero-current offset, ACS712 sensitivity, and DS18B20 readings on Serial/LCD before enabling HTTP POST.
  4. **End-to-End Integration & Recovery Testing:** Verify `POST /api/v1/telemetry`, `source="hardware"` in SQLite/dashboard, and Wi-Fi/backend disconnect recovery.
