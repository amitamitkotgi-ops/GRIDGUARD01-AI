# GRIDGUARD AI — User Manual

**Version:** 0.1.0-prototype  
**Tagline:** *Predict. Detect. Protect.*  
**Platform:** Windows 10/11 + VS Code

---

## Table of Contents

1. [Product Overview](#1-product-overview)
2. [System Architecture](#2-system-architecture)
3. [Prerequisites](#3-prerequisites)
4. [Installation](#4-installation)
5. [Running the Application](#5-running-the-application)
6. [Dashboard Navigation](#6-dashboard-navigation)
7. [Reading the Measurements](#7-reading-the-measurements)
8. [Understanding AI Results](#8-understanding-ai-results)
9. [Alerts](#9-alerts)
10. [CSV Export](#10-csv-export)
11. [Simulator Mode](#11-simulator-mode)
12. [Hardware Mode](#12-hardware-mode)
13. [Troubleshooting](#13-troubleshooting)
14. [Security and Limitations](#14-security-and-limitations)
15. [Demo Procedure](#15-demo-procedure)

---

## 1. Product Overview

### What GRIDGUARD AI Does

GridGuard AI monitors a low-voltage DC electrical motor and reports its operating condition in real time. It collects voltage, current, power, temperature, and cumulative energy readings from sensors, stores them in a database, analyzes them with threshold rules and machine-learning models, and presents the results in a browser-based dashboard.

### The Problem It Addresses

Industrial equipment failures are costly and disruptive. Operators often lack real-time visibility into energy consumption, thermal stress, and early signs of equipment deterioration. Traditional monitoring requires expensive proprietary systems. GridGuard AI demonstrates a low-cost, open-source approach using commodity hardware and modern software.

### Main Capabilities

- **Real-time telemetry:** Voltage (V), Current (A), Power (W), Temperature (°C), Energy (Wh) at ~5-second intervals
- **Threshold-based alerting:** Configurable WARNING and CRITICAL thresholds for all measured quantities
- **AI anomaly detection:** Isolation Forest model flags unusual sensor patterns
- **Equipment health scoring:** Rule-based heuristic health score (0–100) derived from recent sensor history
- **Energy forecasting:** EWMA-based estimate of next-hour energy consumption
- **Alert history:** Persistent record of all generated alerts
- **Historical analytics:** Trends, charts, and statistics over selectable time windows
- **CSV export:** Download raw telemetry for offline analysis
- **Simulator:** Demonstrate all features without physical hardware

### What the Current Prototype Does Not Yet Support

- Real authentication or user accounts
- Multiple concurrent equipment streams
- MQTT communication
- Docker or cloud deployment
- Physical hardware validation (firmware untested on real ESP32)
- Production-grade database (uses SQLite)
- Model retraining from real failure data

---

## 2. System Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│  DATA SOURCE                                                     │
│                                                                  │
│  ESP32 DevKit V1                  OR    Telemetry Simulator     │
│  + INA219 (V/I/P)                       (Python process)        │
│  + DS18B20 (Temperature)                                         │
└───────────────────────┬─────────────────────────────────────────┘
                        │ HTTP POST /api/telemetry
                        ▼
┌─────────────────────────────────────────────────────────────────┐
│  FASTAPI BACKEND  (backend/main.py)  :8000                      │
│                                                                  │
│  ┌──────────────┐  ┌──────────────────────────────────────────┐ │
│  │  Pydantic    │  │  Services                                 │ │
│  │  Validation  │→ │  • Alert Engine (thresholds.yaml)        │ │
│  └──────────────┘  │  • Anomaly Service (Isolation Forest)    │ │
│                    │  • Prediction Service (health heuristics) │ │
│                    │  • Forecasting Service (EWMA)             │ │
│                    └──────────────┬───────────────────────────┘ │
│                                   │                              │
│                    ┌──────────────▼───────────────────────────┐ │
│                    │  SQLite Database (gridguard.db)           │ │
│                    │  Tables: equipment, telemetry,            │ │
│                    │          alerts, predictions              │ │
│                    └──────────────────────────────────────────┘ │
└─────────────────────────────────────┬───────────────────────────┘
                                       │
              ┌────────────────────────┴────────────────────────┐
              │  REST API (GET)         WebSocket /ws/telemetry  │
              └────────────────────────┬────────────────────────┘
                                       │
┌──────────────────────────────────────▼──────────────────────────┐
│  BROWSER DASHBOARD  http://localhost:8000/dashboard/            │
│  HTML + CSS + Vanilla JavaScript (no build step)                │
│  Pages: Dashboard, Equipment, Analytics, Alerts,                │
│         Maintenance, Settings                                   │
└─────────────────────────────────────────────────────────────────┘
```

---

## 3. Prerequisites

**Software:**

| Requirement | Version | Notes |
|---|---|---|
| Python | 3.10 or newer | Required |
| pip | Latest | Bundled with Python |
| Windows | 10 or 11 | Batch scripts provided; adapt for Linux/macOS |
| VS Code | Any recent | Recommended editor |

**Hardware (optional — simulator works without it):**

| Component | Purpose |
|---|---|
| ESP32 DevKit V1 | Microcontroller — sends telemetry via Wi-Fi |
| INA219 | Voltage/current/power sensor |
| DS18B20 | Temperature sensor |
| 12 V DC motor | Monitored load |

---

## 4. Installation

### Step 1: Clone or download the project

Place the project folder anywhere on your machine. The path must not contain spaces if you use the batch scripts.

### Step 2: Run the setup script

Open a terminal in the project root and run:

```bat
scripts\setup.bat
```

This script:
1. Creates a Python virtual environment at `.venv\`
2. Installs all dependencies from `requirements.txt`
3. Copies `.env.example` → `.env` if `.env` does not exist

### Step 3: (Optional) Edit .env

Open `.env` and adjust settings:

| Variable | Default | Description |
|---|---|---|
| `API_HOST` | `0.0.0.0` | Uvicorn bind address |
| `API_PORT` | `8000` | API port |
| `DATABASE_URL` | `sqlite:///./gridguard.db` | Database file path |
| `CORS_ORIGINS` | `localhost origins + null` | Allowed browser origins |
| `SIMULATOR_API_URL` | `http://localhost:8000` | Backend URL for simulator |
| `LOG_LEVEL` | `INFO` | Logging verbosity |

**Never commit `.env` to a public repository.**

---

## 5. Running the Application

### Required order

Start services in this order:

**Terminal 1 — Backend:**
```bat
scripts\run_backend.bat
```
Wait until you see:
```
INFO:  Application startup complete.
INFO:  Server ready.
```

**Terminal 2 — Simulator (no hardware):**
```bat
scripts\run_simulator.bat
```
The simulator sends a reading every ~5 seconds. You should see log lines like:
```
Sent #1 | id=1  V=12.01V  A=1.497A  W=17.976W  T=34.9C  E=0.0002Wh
```

**Browser — Dashboard:**
```
http://localhost:8000/dashboard/
```

### Optional: Hardware mode

If you have a flashed ESP32, set `SIMULATOR_API_URL` in the firmware's `config.h` to point to your machine's IP address and port 8000. Do **not** run the simulator when using real hardware — only one data source should be active.

### Optional: Run tests

```bat
scripts\run_tests.bat
```

---

## 6. Dashboard Navigation

### Page: Dashboard (`/dashboard/`)

The primary operations screen. Loads automatically when you open the app.

- **Header:** Shows backend connection status, data source (SIMULATOR or ESP32), and the last successful update time.
- **Stale banner:** Appears if no data has arrived in the last 20 seconds.
- **KPI cards:** Voltage, Current, Power, Temperature, Energy — updated live via WebSocket.
- **Equipment Status panel:** Equipment ID, name, type, rated voltage, operating status, data source, last seen.
- **Real-time Power chart:** Rolling 60-reading power trace (~5 minutes at 5 s intervals).
- **Electrical & Thermal Trends chart:** Voltage, Current, and Temperature on a single chart.
- **AI Anomaly Detection panel:** Latest Isolation Forest result — NORMAL or ANOMALY with the raw score.
- **Equipment Health panel:** Rule-based health score and contributing risk factors.
- **Energy Forecast panel:** EWMA estimate of next-hour energy consumption.
- **Active Alerts panel:** Most severe active alerts; links to the full Alerts page.

### Page: Equipment

Shows the registered equipment (MOTOR_001 in the prototype). Displays specifications, latest sensor readings, health score, and recent alerts. No fake equipment is created.

### Page: Analytics

Historical telemetry trends. Choose a time window (1 min → 1 hour) using the range buttons. Charts for Power, Voltage, Current, and Temperature. Energy summary strip. Full telemetry table. Export CSV button.

### Page: Alerts

All threshold and AI-generated alerts. Filter by severity (WARNING, CRITICAL) or show active-only vs all history. Alerts are sorted by severity then recency. No acknowledge/resolve actions are implemented — the backend does not expose those endpoints.

### Page: Maintenance

Equipment health score, risk factors, and maintenance recommendation. AI anomaly prediction history table. Current sensor readings snapshot. All health data comes from the rule-based backend model.

### Page: Settings

Configure the backend URL. Test the connection. View WebSocket status. Export telemetry CSV. Read system information and prototype limitations.

---

## 7. Reading the Measurements

### Voltage (V)

The DC bus voltage measured by the INA219 sensor. Normal operating range for MOTOR_001 is approximately 11.5–12.5 V.

- WARNING alert threshold: below 10.5 V
- CRITICAL alert threshold: below 9.0 V

A low voltage indicates a weak power supply, a long cable run with resistance drop, or an exhausted battery.

### Current (A)

The current drawn by the motor. Higher current means the motor is working harder or is mechanically stalled.

- Normal at no load: ~1.5 A
- WARNING alert threshold: above 3.5 A
- CRITICAL alert threshold: above 5.0 A

### Power (W)

Power = Voltage × Current. It represents how fast energy is being consumed at that instant.

- Normal: ~18 W at rated voltage and current
- WARNING threshold: above 40 W
- CRITICAL threshold: above 55 W

### Energy (Wh)

Energy is the integral of power over time: **Energy = Power × Time**. The dashboard shows cumulative Wh since the simulator (or device) last reset. It is not the same as instantaneous power.

A larger cumulative Wh simply means the motor has been running longer or at higher power.

### Temperature (°C)

Measured by the DS18B20 probe. For the DC motor demonstration load, normal operating temperature is approximately 30–40 °C.

- WARNING threshold: above 65 °C
- CRITICAL threshold: above 80 °C

High temperature may indicate blocked ventilation, overcurrent, or environmental heat.

---

## 8. Understanding AI Results

### Isolation Forest Anomaly Detection

The anomaly detection model uses the **Isolation Forest** algorithm from scikit-learn. It was trained on synthetic NORMAL operating data only.

The model output is an **anomaly score** — a float in the range approximately −1 to 0.

- Scores near 0 are typical of normal data.
- More negative scores indicate the reading is more isolated from the training distribution (more unusual).

**Important limitations:**

- The model was trained exclusively on synthetic data generated by the simulator.
- It has **not** been validated against real motor failures.
- The score is **not** a probability or a confidence percentage.
- A score classified as ANOMALY means the reading is statistically unusual compared to the training data, not that a physical fault has been confirmed.

Threshold mapping (from `config/thresholds.yaml`):
- Score ≤ −0.63 → WARNING
- Score ≤ −0.70 → CRITICAL

### Rule-Based Equipment Health Scoring

The health score (0–100) is computed by starting at 100 and subtracting penalty points for sensor readings that exceed defined thresholds. This is a heuristic, **not** a trained model.

A score of 100 means no thresholds were exceeded in the recent window of readings. A lower score means one or more thresholds were violated.

Risk levels:
- Score ≥ 80 → LOW risk
- Score 60–79 → MEDIUM risk
- Score 40–59 → HIGH risk
- Score < 40 → CRITICAL risk

**This system has not been validated against real motor failure data and must not be used for safety-critical decisions.**

### EWMA Energy Forecasting

The energy forecast uses an **Exponentially Weighted Moving Average (EWMA)** of recent power readings to estimate the energy that will be consumed in the next hour. It is a simple baseline approach, not a sophisticated model.

- Needs at least 3 readings to produce a forecast.
- More readings improve the estimate.
- The forecast timestamp is always 1 hour in the future from the moment of the request.
- Confidence is stated as Low / Moderate / Reasonable based on the number of readings used.

**This forecast is illustrative only. Do not use for operational energy planning.**

### Synthetic Data Disclaimer

All AI models were trained on data generated by the Python simulator, not from a real motor operating under real industrial conditions. Results shown in the prototype dashboard reflect synthetic operating scenarios and do not represent validated industrial performance.

---

## 9. Alerts

### Alert Types

| Type | Cause |
|---|---|
| `HIGH_TEMPERATURE` | Temperature exceeds 65 °C (WARNING) or 80 °C (CRITICAL) |
| `HIGH_CURRENT` | Current exceeds 3.5 A (WARNING) or 5.0 A (CRITICAL) |
| `LOW_VOLTAGE` | Voltage drops below 10.5 V (WARNING) or 9.0 V (CRITICAL) |
| `POWER_SPIKE` | Power exceeds 40 W (WARNING) or 55 W (CRITICAL) |
| `AI_ANOMALY` | Isolation Forest score crosses anomaly threshold |
| `HEALTH_DEGRADATION` | Rule-based health score drops below 60 (WARNING) or 40 (CRITICAL) |

### Alert Fields

- **Severity:** WARNING (amber) or CRITICAL (red). Always shown as text, not color alone.
- **Status:** OPEN (active) → ACKNOWLEDGED → RESOLVED. Note: acknowledge and resolve are not implemented in the frontend — the backend auto-resolves alerts when conditions improve (for threshold alerts, a new alert at the higher severity level closes lower-severity ones).
- **is_active:** True when the alert is currently open and unresolved.
- **timestamp:** UTC time the alert was generated.
- **message:** Human-readable description of the triggering condition with measured values.
- **telemetry_id:** The specific telemetry reading that triggered the alert.

### Duplicate Prevention

The alert engine does not spam identical alerts. If a HIGH_TEMPERATURE WARNING alert is already OPEN, it will not create a second one unless the condition escalates to CRITICAL.

---

## 10. CSV Export

### From the Analytics page

1. Navigate to **Analytics** in the sidebar.
2. (Optional) Select a time range with the range buttons.
3. Click **Export CSV** in the page header.
4. The browser downloads a file named `gridguard_MOTOR_001_telemetry_YYYYMMDD_HHMMSS_to_YYYYMMDD_HHMMSS.csv`.

### From the Settings page

1. Navigate to **Settings** in the sidebar.
2. Click **Export CSV** under Data Export.
3. This fetches and downloads the most recent 500 records.

### CSV Format

```csv
timestamp,equipment_id,device_id,voltage_v,current_a,power_w,temperature_c,energy_wh,status,received_at
2026-01-15T10:30:00+00:00,MOTOR_001,ESP32_001,12.012,1.498,17.990,35.1,0.0250,normal,2026-01-15T10:30:01+00:00
```

- **timestamp:** UTC ISO 8601 timestamp from the device or simulator
- **energy_wh:** Cumulative energy since last reset, in Watt-hours
- **received_at:** UTC time the backend stored the record

---

## 11. Simulator Mode

### Starting the simulator

The simulator sends synthetic sensor readings to the backend every 5 seconds. Start it in a separate terminal **after** the backend is running:

```bat
scripts\run_simulator.bat
```

This uses the `NORMAL` scenario by default.

### Available scenarios

Run a specific scenario by passing its name as a command-line argument:

```bat
.venv\Scripts\python.exe -m simulator.sensor_simulator HIGH_CURRENT
```

| Scenario | Description |
|---|---|
| `NORMAL` | Stable 12 V, ~1.5 A, ~35 °C — baseline healthy operation |
| `HIGH_CURRENT` | ~4.5 A current — motor mechanically overloaded or stalled |
| `HIGH_TEMPERATURE` | ~78 °C — thermal stress, blocked ventilation |
| `VOLTAGE_DROP` | ~9.5 V supply — weak battery or failing PSU |
| `POWER_SPIKE` | ~5.5 A spikes — motor starting under load |
| `EQUIPMENT_DEGRADATION` | Gradually increasing current and temperature over time |

### Simulator vs. real hardware

| Feature | Simulator | ESP32 hardware |
|---|---|---|
| Data source label | SIMULATOR | ESP32 |
| Physical sensor accuracy | None — synthetic Gaussian noise | Real INA219/DS18B20 readings |
| Requires hardware | No | Yes |
| Network connectivity | Local HTTP to backend | Wi-Fi POST to backend |

**Simulator readings are never real measurements.** The dashboard clearly labels them SIMULATOR.

### Changing scenarios at runtime

There is no remote scenario-switching API. To change scenario:
1. Press Ctrl+C in the simulator terminal to stop it.
2. Restart with the desired scenario name.

---

## 12. Hardware Mode

> **Note:** The ESP32 firmware has not been physically tested. The instructions below reflect the intended integration.

### Wiring

See [`docs/hardware_connections.md`](hardware_connections.md) for detailed wiring diagrams.

**INA219 (I²C):**

| INA219 Pin | ESP32 Pin | Notes |
|---|---|---|
| VCC | 3.3 V | 3.3 V only |
| GND | GND | |
| SDA | GPIO 21 | I²C data |
| SCL | GPIO 22 | I²C clock |
| IN+ | Motor + terminal | Shunt resistor current sense |
| IN− | Motor − terminal | |

**DS18B20 (One-Wire):**

| DS18B20 Pin | ESP32 Pin | Notes |
|---|---|---|
| VCC | 3.3 V | |
| GND | GND | |
| DATA | GPIO 4 | 4.7 kΩ pull-up to 3.3 V required |

**Electrical safety precautions:**
- Do not exceed 12 V DC on the motor circuit.
- Ensure power is disconnected before wiring.
- Verify polarity before applying power.
- Keep mains voltage away from the prototype circuit at all times.
- Do not expose Wi-Fi credentials in screenshots or public documentation.

### Firmware configuration

Edit `firmware/esp32/config.h`:

```cpp
const char* ssid     = "YOUR_WIFI_SSID";      // Do NOT commit to git
const char* password = "YOUR_WIFI_PASSWORD";  // Do NOT commit to git
const char* api_url  = "http://YOUR_PC_IP:8000/api/telemetry";
```

Use your PC's local network IP address (e.g. `192.168.1.100`), not `localhost`.

### Running with hardware

Start the backend only (do **not** start the simulator):
```bat
scripts\run_backend.bat
```

Flash the firmware using Arduino IDE or PlatformIO, then power the ESP32. The backend will receive telemetry and the dashboard will display `ESP32` as the source.

---

## 13. Troubleshooting

### Backend not starting

**Symptom:** `scripts\run_backend.bat` fails immediately.  
**Cause:** Virtual environment not created or dependencies missing.  
**Fix:** Run `scripts\setup.bat` first.

---

### Port already in use

**Symptom:** `[Errno 10048] error while attempting to bind on address`  
**Cause:** Another process is using port 8000.  
**Fix:** Kill the other process, or change `API_PORT` in `.env` and update `SIMULATOR_API_URL` to match.

---

### Dashboard shows "OFFLINE"

**Symptom:** Header shows `○ OFFLINE`.  
**Cause:** The browser cannot reach `http://localhost:8000`.  
**Fix:**
1. Confirm the backend is running in its terminal.
2. Open `http://localhost:8000/api/health` in the browser — if it loads, the API is running.
3. Go to **Settings** and click **Test Connection** to diagnose.

---

### CORS errors in browser console

**Symptom:** Browser console shows `blocked by CORS policy`.  
**Cause:** Frontend origin not in the CORS allow-list.  
**Fix:** Add your origin to `CORS_ORIGINS` in `.env` and restart the backend. When accessing via `http://localhost:8000/dashboard/`, CORS does not apply (same origin).

---

### WebSocket disconnects

**Symptom:** Header shows `STALE` or `OFFLINE` after initial connection.  
**Cause:** Backend restarted, network interruption, or browser tab was backgrounded.  
**Fix:** The WebSocket client reconnects automatically with exponential backoff (up to 30 seconds). If it does not reconnect, reload the page.

---

### No telemetry data appears

**Symptom:** KPI cards show `—` and charts are empty.  
**Cause:** Simulator not running, or simulator sending to wrong URL.  
**Fix:**
1. Start `scripts\run_simulator.bat` in a separate terminal.
2. Confirm the simulator log shows `Sent #N` lines.
3. Verify `SIMULATOR_API_URL` in `.env` matches the backend port.

---

### SQLite / database problems

**Symptom:** Backend log shows `OperationalError` or `database is locked`.  
**Cause:** Multiple processes accessing the same SQLite file, or corrupted database.  
**Fix:** Stop all running backend instances. If the database is corrupted, delete `gridguard.db` and restart the backend (it will recreate the database automatically, losing existing data).

---

### ML model unavailable

**Symptom:** Anomaly panel shows `UNAVAILABLE` or `Model not available`.  
**Cause:** The `isolation_forest.joblib` model file is missing or corrupted.  
**Fix:** Retrain the model:
```bat
.venv\Scripts\python.exe -m ai_models.anomaly_detection.train
```

---

### CSV export produces empty file

**Symptom:** Downloaded CSV contains only the header row.  
**Cause:** No telemetry in the database, or selected time range has no records.  
**Fix:** Run the simulator long enough to accumulate data, then export again.

---

### Sensor disconnection (hardware mode)

**Symptom:** Readings stuck at 0 or extreme values.  
**Cause:** Loose wire, incorrect I²C address, or pull-up resistor missing on DS18B20.  
**Fix:** Check wiring per `docs/hardware_connections.md`. Verify I²C scan finds the INA219 at address `0x40`.

---

## 14. Security and Limitations

### Authentication

GridGuard AI has **no authentication or authorization**. Any user on the local network with access to port 8000 can read all data. Do not expose the backend to the internet without adding authentication.

### Local prototype only

This system is designed for local network development and hackathon demonstrations. It is not suitable for production industrial deployment without significant additional engineering.

### Simulator vs. real hardware

All data labeled SIMULATOR is synthetically generated and does not represent real motor behavior. All AI results derived from simulator data are illustrative only.

### Data storage

Telemetry is stored indefinitely in SQLite. There is no automatic data retention or purging. For long-running demonstrations, the database file may grow large.

### Model limitations

The Isolation Forest model and the rule-based health scorer were trained/designed using synthetic data. They have not been validated against real equipment failure data. Their results are for prototype demonstration purposes only.

### Safe operating practices

- Never connect GridGuard AI to real critical infrastructure without proper engineering validation.
- Always disconnect mains power before working on the hardware prototype circuit.
- Do not share Wi-Fi credentials or screenshots of the `.env` file publicly.

---

## 15. Demo Procedure

The following procedure demonstrates all major features using the simulator. Run it in order for a clean, reproducible demonstration.

### Preparation (5 minutes before demo)

1. Ensure `scripts\setup.bat` has been run at least once.
2. Start the backend: `scripts\run_backend.bat`
3. Start the simulator in NORMAL mode: `scripts\run_simulator.bat`
4. Open `http://localhost:8000/dashboard/` in the browser.
5. Let the simulator run for 60+ seconds to accumulate data.

### Demo walkthrough

**Step 1 — Dashboard overview:**
- Show the header: CONNECTED, SIMULATOR source, last update timestamp.
- Point out KPI cards updating live (voltage, current, power, temperature, energy).
- Show the real-time power chart updating every ~5 seconds.
- Note the AI Anomaly panel showing NORMAL and the health score (should be near 100 for NORMAL scenario).

**Step 2 — Demonstrate a warning scenario:**
- Open a new terminal in the project root.
- Stop the simulator (Ctrl+C in its terminal).
- Start with HIGH_CURRENT scenario:
  ```bat
  .venv\Scripts\python.exe -m simulator.sensor_simulator HIGH_CURRENT
  ```
- Return to the dashboard. Within 30–60 seconds, the Active Alerts panel will show HIGH_CURRENT and possibly AI_ANOMALY alerts.
- Show the CRITICAL or WARNING badge on the dashboard.
- Navigate to the **Alerts** page to show the full alert list.

**Step 3 — Equipment page:**
- Navigate to **Equipment** in the sidebar.
- Show the MOTOR_001 card with current readings and health assessment.

**Step 4 — Analytics page:**
- Navigate to **Analytics**.
- Show historical charts with the HIGH_CURRENT scenario data.
- Export a CSV and show the downloaded file.

**Step 5 — Maintenance page:**
- Navigate to **Maintenance**.
- Show the degraded health score and risk factors under HIGH_CURRENT.
- Scroll to the anomaly history table.

**Step 6 — Return to NORMAL:**
- Stop the HIGH_CURRENT simulator (Ctrl+C).
- Restart NORMAL: `scripts\run_simulator.bat`
- Show the dashboard recovering, health score improving, and alerts becoming inactive over time.

**Step 7 — Settings page:**
- Navigate to **Settings**.
- Show the Test Connection button returning a successful result.
- Show the simulator command reference section.

### Expected demo duration: 10–15 minutes

---

*GridGuard AI — Hackathon Prototype | Domain: Intelligent AI-Enabled Operational Ecosystems for Energy & Utilities*
