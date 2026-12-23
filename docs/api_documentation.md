# GridGuard AI — API Documentation

## Base URL
`http://localhost:8000`

Interactive docs: `http://localhost:8000/docs`

### API Versioning
- **Current Versioned Prefix:** `/api/v1/...` (recommended for all new integrations)
- **Legacy Prefix:** `/api/...` (preserved for backward compatibility)

All REST endpoints listed below are available under both `/api/v1/...` and `/api/...`.

---

## Endpoints

### GET /api/health
Health check for the API and database.

**Response 200**
```json
{"status":"ok","app_name":"GridGuard AI","version":"0.1.0-prototype","timestamp":"2026-10-07T15:30:00+00:00","database":"connected"}
```

---

### POST /api/telemetry (and /api/v1/telemetry)
Submit one telemetry reading.

**Request body**
```json
{"timestamp":"2026-10-07T15:30:00Z","device_id":"ESP32_001","equipment_id":"MOTOR_001",
 "source":"hardware","voltage_v":12.1,"current_a":1.5,"power_w":18.15,"temperature_c":35.2,"energy_wh":0.025,"status":"normal"}
```
- `source`: `"hardware"` or `"simulator"` (defaults to `"simulator"` if omitted by legacy clients).
- `temperature_c`: float (`-20.0` to `150.0`) or `null` if temperature sensor is disconnected (never converted to `0.0`).

**Response 201**
```json
{"message":"Telemetry received and stored successfully.","telemetry_id":1,"equipment_id":"MOTOR_001","source":"hardware","alerts_generated":0}
```

**Errors:** 422 (validation), 404 (unknown equipment), 500 (database error)

---

### GET /api/telemetry/latest
Most recent telemetry record.

**Query params:** `equipment_id` (optional)

**Response 200** — TelemetryResponse object. **404** if no data.

---

### GET /api/telemetry
Query telemetry history.

**Query params:** `equipment_id`, `limit` (1–1000, default 100), `start_time`, `end_time`

**Response 200** — Array of TelemetryResponse objects.

---

### GET /api/equipment
List all registered equipment.

**Response 200**
```json
{"total":1,"equipment":[{"id":1,"equipment_id":"MOTOR_001","name":"DC Motor","status":"active",...}]}
```

---

### GET /api/equipment/{equipment_id}
Get one equipment record. **404** if not found.

---

### GET /api/alerts
List alerts.

**Query params:** `equipment_id`, `severity` (WARNING/CRITICAL), `status` (OPEN/RESOLVED), `active_only` (bool), `limit`

**Response 200**
```json
{"total":3,"active_count":2,"alerts":[{"alert_id":"ALT-...","alert_type":"HIGH_TEMPERATURE","severity":"WARNING",...}]}
```

---

### GET /api/analytics/summary
Overall system summary including latest readings, alert count, health score, anomaly count.

**Query params:** `equipment_id` (default: MOTOR_001)

---

### GET /api/analytics/energy
Energy analytics: total Wh, avg/max/min power, EWMA forecast.

**Query params:** `equipment_id`

---

### GET /api/analytics/health
Equipment health score and risk assessment.

**Query params:** `equipment_id`

**Response 200**
```json
{"equipment_id":"MOTOR_001","health_score":95.0,"risk_level":"LOW","risk_factors":[],"recommendation":"...","prototype_note":"..."}
```

---

### GET /api/forecast
Next-hour EWMA energy forecast.

**Query params:** `equipment_id`

**Response 200**
```json
{"forecast_timestamp":"2026-10-07T16:30:00+00:00","predicted_energy_wh":18.0,"confidence_note":"Reasonable estimate...","method":"EWMA","prototype_note":"..."}
```

---

### GET /api/anomalies
List stored anomaly detection results.

**Query params:** `equipment_id`, `limit`

---

### WebSocket /ws/telemetry
Real-time telemetry stream.

Connect: `ws://localhost:8000/ws/telemetry`

**Server sends on connection:**
```json
{"type":"connected","message":"GridGuard AI WebSocket — real-time telemetry stream","timestamp":"..."}
```

**Server broadcasts on each new telemetry POST:**
```json
{"type":"telemetry","timestamp":"...","data":{"id":1,"voltage_v":12.1,"current_a":1.5,...,"alerts":0}}
```

**Client can send ping:**
```json
{"type":"ping"}
```
Server responds: `{"type":"pong","timestamp":"..."}`
