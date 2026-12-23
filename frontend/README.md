# GRIDGUARD AI — Frontend README

## Overview

This is the web-based operations dashboard for GridGuard AI.

- **Technology:** HTML5, CSS3, Vanilla JavaScript (no build step required)
- **Backend:** FastAPI on `http://localhost:8000`
- **Access:** `http://localhost:8000/dashboard/` (served by the backend)

---

## Quick Start

1. Start the backend:
   ```bat
   scripts\run_backend.bat
   ```

2. Start the simulator:
   ```bat
   scripts\run_simulator.bat
   ```

3. Open your browser at:
   ```
   http://localhost:8000/dashboard/
   ```

The dashboard connects to the backend automatically.

---

## File Structure

```
frontend/
├── index.html               ← Main operations dashboard
├── pages/
│   ├── equipment.html       ← Equipment registry
│   ├── analytics.html       ← Historical analytics + export
│   ├── alerts.html          ← Alert management
│   ├── maintenance.html     ← Equipment health & anomaly history
│   └── settings.html        ← Connection settings & system info
├── css/
│   ├── design-system.css    ← Tokens: colors, typography, spacing
│   ├── layout.css           ← App shell, header, sidebar, grid
│   ├── components.css       ← Cards, tables, charts, badges
│   └── pages.css            ← Page-specific overrides
└── js/
    ├── api.js               ← REST API client (single fetch wrapper)
    ├── websocket.js         ← WebSocket client with reconnection
    ├── app.js               ← App shell: nav, status helpers
    ├── charts.js            ← Canvas chart library (LineChart, RollingChart, BarChart)
    ├── dashboard.js         ← Main dashboard logic
    ├── equipment.js         ← Equipment page logic
    ├── analytics.js         ← Analytics page logic
    ├── alerts.js            ← Alerts page logic
    ├── maintenance.js       ← Maintenance page logic
    ├── export.js            ← CSV export
    └── settings.js          ← Settings page logic
```

---

## API Integration

The frontend uses the actual GridGuard AI backend endpoints. No fake data.

| Used endpoint | Purpose |
|---|---|
| `GET /api/health` | Backend connectivity check |
| `GET /api/telemetry/latest` | Current KPI values |
| `GET /api/telemetry` | Historical chart data |
| `GET /api/equipment/{id}` | Equipment status |
| `GET /api/alerts` | Alert list with filters |
| `GET /api/analytics/summary` | Summary bar data |
| `GET /api/analytics/energy` | Energy metrics |
| `GET /api/analytics/health` | Health score |
| `GET /api/forecast` | Energy forecast |
| `GET /api/anomalies` | Anomaly predictions |
| `WS /ws/telemetry` | Real-time updates |

---

## Changing the Backend URL

Open **Settings** in the sidebar, enter a new URL, and click **Save**.
The URL is stored in browser `localStorage`.

Alternatively, edit `GRIDGUARD_CONFIG.backendUrl` at the bottom of any HTML file.

---

## Data Integrity Note

All displayed values come from the actual backend API. No sample data is hard-coded.
Simulator readings are labeled **SIMULATOR**. Real ESP32 readings are labeled **ESP32**.
Stale data (>20 seconds old) shows a warning banner.

---

## CSV Export

From **Analytics** or **Settings**, click **Export CSV**. The file contains:
`timestamp, equipment_id, device_id, voltage_v, current_a, power_w, temperature_c, energy_wh, status, received_at`
