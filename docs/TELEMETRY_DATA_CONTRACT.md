# GRIDGUARD AI — DC Hardware-to-Software Telemetry Data Contract

> **Scope:** Strictly DC electrical, thermal, mechanical (vibration), and actuator state telemetry across ESP32 firmware, simulator, FastAPI backend, SQLite database, and frontend dashboard. No AC parameters.

---

## 1. Canonical Telemetry Payload (Target v1 Contract)

```json
{
  "device_id": "ESP32_001",
  "equipment_id": "MOTOR_001",
  "source": "hardware",
  "timestamp": "2026-12-23T15:30:00Z",
  "voltage_v": 12.0,
  "current_a": 0.8,
  "power_w": 9.6,
  "energy_wh": 0.025,
  "temperature_c": 35.2,
  "vibration_x": null,
  "vibration_y": null,
  "vibration_z": null,
  "relay_status": "ON",
  "motor_status": "RUNNING"
}
```

> **Note:** Existing prototype (`POST /api/telemetry`) currently requires `voltage_v`, `current_a`, `power_w`, `temperature_c`, `energy_wh`, and optional `status` (default `"normal"`), and does not yet include `source`, `vibration_x/y/z`, `relay_status`, or `motor_status`. This contract defines the target schema for Phase 2–3 alignment while preserving backward compatibility.

---

## 2. Field Specification

| Field | Type | Required | Unit | Valid Range | Missing / Fault Behavior |
|---|---|---|---|---|---|
| `device_id` | `string` (1–64) | Yes | — | Non-empty ASCII | Reject (`422`) |
| `equipment_id` | `string` (1–64) | Yes | — | Must exist in `equipment` | Reject (`404` if unregistered) |
| `source` | `enum` | Target Yes (default `"simulator"` / `"hardware"`) | — | `"hardware"`, `"simulator"` | Never represent `"simulator"` as `"hardware"` |
| `timestamp` | `datetime` (UTC ISO-8601) | Yes | UTC | Timezone-aware, not >5 min in future | Reject or flag `STALE`/`CLOCK_SKEW` |
| `voltage_v` | `float` | Yes | Volts (V DC) | `0.0 – 30.0` (prototype); expandable per equipment rating | `null` if sensor disconnected; `0.0` only if genuine 0V |
| `current_a` | `float` | Yes | Amperes (A DC) | `0.0 – 20.0` | `null` if sensor disconnected; `0.0` only if genuine 0A |
| `power_w` | `float` | Yes | Watts (W DC) | `0.0 – 300.0` | Cross-check against `voltage_v * current_a` |
| `energy_wh` | `float` | Yes | Watt-hours (Wh) | `>= 0.0` (monotonic per run) | Flag if negative or unexpected reset |
| `temperature_c` | `float \| null` | Target Optional (currently Required) | °C | `-20.0 – 150.0` | `null` on DS18B20 disconnect (`-127°C` / `85°C` error code); **never** substitute `25°C` or `35°C` |
| `vibration_x/y/z` | `float \| null` | Optional | g or m/s² | `-16.0 – +16.0` g (when fitted) | `null` when accelerometer not installed |
| `relay_status` | `enum \| null` | Optional | — | `"ON"`, `"OFF"`, `"FAULT"`, `null` | `null` if no relay telemetry |
| `motor_status` | `enum \| null` | Optional | — | `"RUNNING"`, `"STOPPED"`, `"IDLE"`, `"FAULT"`, `null` | `null` if not reported |
| `data_quality` | `enum` (server-assigned) | Server | — | `"VALID"`, `"DEGRADED"`, `"PARTIAL"`, `"INVALID"`, `"STALE"` | Computed by Sensor Data Quality Engine |

---

## 3. Sampling, Timestamps & Sensor Fault Rules

1. **Sampling Frequency:** Nominal `0.2 Hz` (1 reading every `5.0 s`). Firmware/simulator should include `SAMPLE_INTERVAL_MS = 5000`.
2. **Timestamp Convention:** All timestamps MUST be UTC ISO-8601 (`YYYY-MM-DDTHH:MM:SSZ` or `+00:00`). SQLite stores naive UTC via `UTCDateTime` and restores `+00:00` on read.
3. **Genuine Zero vs. Missing vs. Disconnected:**
   - **Genuine Zero (`0.0`):** Motor is powered off (`voltage_v = 0.0`, `current_a = 0.0`, `power_w = 0.0`). Valid measurement.
   - **Missing (`null`):** Sensor not installed or optional channel omitted.
   - **Sensor Disconnection:** e.g., DS18B20 returning `-127.0°C` (`DEVICE_DISCONNECTED_C`) or INA219 I2C NACK. Firmware/backend must emit `null` + `SENSOR_FAULT` / `PARTIAL` quality flag, **never** fabricate a normal reading.
   - **Duplicate Detection:** Reject or deduplicate identical `(equipment_id, timestamp)` payloads.
   - **Communication Timeout:** Mark equipment/stream `STALE` if no valid reading arrives within `4 × sample_interval` (`> 20 s`).
