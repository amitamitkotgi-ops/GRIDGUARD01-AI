/**
 * dashboard.js — GridGuard AI main operations dashboard
 *
 * Loads initial state from the REST API, then subscribes to
 * WebSocket updates for live telemetry.
 *
 * Real data only — no fabricated readings.
 */

'use strict';

const EQUIPMENT_ID = (window.GRIDGUARD_CONFIG || {}).equipmentId || 'MOTOR_001';
const CHART_WINDOW = 60;  // rolling window: last 60 readings

// ---------------------------------------------------------------------------
// Rolling charts
// ---------------------------------------------------------------------------
let powerChart = null;
let multiChart = null;
let tempChart  = null;
let energyChart = null;
let lastTelemetry = null;
let prevTelemetry = null;
let isStale = false;

function initCharts() {
  powerChart = new RollingChart('chart-power', {
    windowSize: CHART_WINDOW,
    yLabel: 'W',
    colors: [CHART_COLORS.power],
    lineWidth: 2,
    seriesConfig: [{ label: 'Power (W)', color: CHART_COLORS.power }],
  });

  multiChart = new RollingChart('chart-multi', {
    windowSize: CHART_WINDOW,
    yLabel: '',
    colors: [CHART_COLORS.voltage, CHART_COLORS.current, CHART_COLORS.temperature],
    lineWidth: 1.5,
    seriesConfig: [
      { label: 'Voltage (V)',    color: CHART_COLORS.voltage },
      { label: 'Current (A)',    color: CHART_COLORS.current },
      { label: 'Temperature (°C)', color: CHART_COLORS.temperature },
    ],
  });

  tempChart = new RollingChart('chart-temp-live', {
    windowSize: CHART_WINDOW,
    yLabel: '°C',
    colors: [CHART_COLORS.temperature],
    lineWidth: 2,
    seriesConfig: [{ label: 'Temperature (°C)', color: CHART_COLORS.temperature }],
  });

  energyChart = new RollingChart('chart-energy-live', {
    windowSize: CHART_WINDOW,
    yLabel: 'Wh',
    colors: [CHART_COLORS.energy],
    lineWidth: 2,
    seriesConfig: [{ label: 'Energy (Wh)', color: CHART_COLORS.energy }],
  });
}

function _setKpiStatus(id, label) {
  const el = document.getElementById(id);
  if (!el) return;
  el.textContent = label;
  el.className = 'badge ' + statusBadgeClass(label);
}

function _setKpiTrend(id, curr, prev, decimals = 2) {
  const el = document.getElementById(id);
  if (!el) return;
  if (curr === null || curr === undefined || prev === null || prev === undefined) {
    el.textContent = '';
    el.className = 'kpi-trend';
    return;
  }
  const diff = curr - prev;
  if (Math.abs(diff) < Math.pow(10, -decimals)) {
    el.textContent = '• 0';
    el.className = 'kpi-trend';
  } else if (diff > 0) {
    el.textContent = `▲ +${diff.toFixed(decimals)}`;
    el.className = 'kpi-trend up';
  } else {
    el.textContent = `▼ ${diff.toFixed(decimals)}`;
    el.className = 'kpi-trend down';
  }
}

// ---------------------------------------------------------------------------
// KPI update
// ---------------------------------------------------------------------------
function updateKPIs(t) {
  // t = TelemetryResponse: {voltage_v, current_a, power_w, temperature_c, energy_wh, timestamp, status}
  const ts = formatTimestamp(t.timestamp);
  const p = prevTelemetry;

  // Voltage (low-voltage thresholds: <9.0V CRITICAL, <10.5V WARNING)
  const vEl = document.getElementById('kpi-voltage');
  if (vEl) { vEl.textContent = fmt(t.voltage_v, 3); vEl.classList.remove('unavailable'); }
  _setKpiStatus('kpi-voltage-status', t.voltage_v <= 9.0 ? 'CRITICAL' : (t.voltage_v <= 10.5 ? 'WARNING' : 'NORMAL'));
  _setKpiTrend('kpi-voltage-trend', t.voltage_v, p ? p.voltage_v : null, 2);
  setText('kpi-voltage-ts', ts);

  // Current (thresholds: >=5.0A CRITICAL, >=3.5A WARNING)
  const aEl = document.getElementById('kpi-current');
  if (aEl) { aEl.textContent = fmt(t.current_a, 3); aEl.classList.remove('unavailable'); }
  _setKpiStatus('kpi-current-status', t.current_a >= 5.0 ? 'CRITICAL' : (t.current_a >= 3.5 ? 'WARNING' : 'NORMAL'));
  _setKpiTrend('kpi-current-trend', t.current_a, p ? p.current_a : null, 2);
  setText('kpi-current-ts', ts);

  // Power (thresholds: >=55W CRITICAL, >=40W WARNING)
  const wEl = document.getElementById('kpi-power');
  if (wEl) { wEl.textContent = fmt(t.power_w, 2); wEl.classList.remove('unavailable'); }
  _setKpiStatus('kpi-power-status', t.power_w >= 55.0 ? 'CRITICAL' : (t.power_w >= 40.0 ? 'WARNING' : 'NORMAL'));
  _setKpiTrend('kpi-power-trend', t.power_w, p ? p.power_w : null, 2);
  setText('kpi-power-ts', ts);

  // Temperature (never replace null with 0; show N/A)
  const tEl = document.getElementById('kpi-temp');
  if (tEl) {
    if (t.temperature_c === null || t.temperature_c === undefined) {
      tEl.textContent = 'N/A';
      tEl.classList.add('unavailable');
      _setKpiStatus('kpi-temp-status', 'OFFLINE');
    } else {
      tEl.textContent = fmt(t.temperature_c, 1);
      tEl.classList.remove('unavailable');
      _setKpiStatus('kpi-temp-status', t.temperature_c >= 80.0 ? 'CRITICAL' : (t.temperature_c >= 65.0 ? 'WARNING' : 'NORMAL'));
    }
  }
  _setKpiTrend('kpi-temp-trend', t.temperature_c, p ? p.temperature_c : null, 1);
  setText('kpi-temp-ts', ts);

  // Energy
  const eEl = document.getElementById('kpi-energy');
  if (eEl) { eEl.textContent = fmt(t.energy_wh, 4); eEl.classList.remove('unavailable'); }
  _setKpiTrend('kpi-energy-trend', t.energy_wh, p ? p.energy_wh : null, 4);
  setText('kpi-energy-ts', ts);

  prevTelemetry = t;
}

// ---------------------------------------------------------------------------
// Charts update from telemetry
// ---------------------------------------------------------------------------
function pushToCharts(t) {
  const label = formatTime(t.timestamp);
  if (powerChart)  powerChart.push(label, [t.power_w]);
  if (multiChart)  multiChart.push(label, [t.voltage_v, t.current_a, t.temperature_c]);
  if (tempChart)   tempChart.push(label, [t.temperature_c]);
  if (energyChart) energyChart.push(label, [t.energy_wh]);
}

// ---------------------------------------------------------------------------
// Equipment status
// ---------------------------------------------------------------------------
function renderEquipmentStatus(equip, latestT) {
  setText('eq-id', equip ? equip.equipment_id : '—');
  setText('eq-name', equip ? equip.name : '—');
  setText('eq-type', equip ? equip.equipment_type : '—');
  setText('eq-rated-v', equip ? fmt(equip.rated_voltage, 1) + ' V' : '—');

  // Operating status from latest telemetry status field
  const statusEl = document.getElementById('eq-status');
  if (statusEl && latestT) {
    const statusText = (latestT.status || 'normal').toUpperCase();
    statusEl.innerHTML = `<span class="badge ${statusBadgeClass(statusText)}">${escapeHtml(statusText)}</span>`;
  } else if (statusEl) {
    statusEl.innerHTML = `<span class="badge badge-offline">OFFLINE</span>`;
  }

  // Data source
  const sourceEl = document.getElementById('eq-source');
  if (sourceEl && latestT) {
    const src = inferSource(latestT.device_id, latestT.source);
    sourceEl.innerHTML = `<span class="badge ${statusBadgeClass(src)}">${escapeHtml(src)}</span>`;
    AppStatus.setSource(src);
  } else if (sourceEl) {
    const fallbackSrc = AppMode.getMode() === 'REAL' ? 'ESP32' : 'SIMULATOR';
    sourceEl.innerHTML = `<span class="badge badge-offline">${fallbackSrc}</span>`;
    AppStatus.setSource(fallbackSrc);
  }

  setText('eq-last-seen', latestT ? formatTimestamp(latestT.timestamp) : '—');
}

// ---------------------------------------------------------------------------
// Anomaly panel
// ---------------------------------------------------------------------------
async function loadAnomalyPanel() {
  const panel = document.getElementById('anomaly-panel');
  if (!panel) return;
  const source = AppMode.getSource();

  try {
    const result = await GridGuardAPI.anomalies({ equipment_id: EQUIPMENT_ID, source, limit: 1 });
    const latest = result.predictions && result.predictions[0];

    if (!latest) {
      panel.innerHTML = `<div class="anomaly-classification UNKNOWN">NO DATA</div>
        <div class="anomaly-score-label">No anomaly predictions yet.<br>Start the simulator to generate data.</div>`;
      return;
    }

    const cls = latest.anomaly_classification || 'UNKNOWN';
    const score = latest.anomaly_score;
    const ts = formatTimestamp(latest.timestamp);

    panel.innerHTML = `
      <div class="anomaly-classification ${escapeHtml(cls)}">${escapeHtml(cls)}</div>
      <div class="anomaly-score-label">
        ${score !== null && score !== undefined
          ? `Isolation Forest score: <strong>${fmt(score, 4)}</strong><br>(more negative = more anomalous)`
          : 'Score not available'}
      </div>
      <div class="anomaly-score-label" style="margin-top:4px">
        <span class="badge ${statusBadgeClass(latest.severity || 'NORMAL')}">${escapeHtml(latest.severity || 'NORMAL')}</span>
      </div>
      <div class="text-xs text-muted mt-2">Last analysis: ${escapeHtml(ts)}</div>`;
  } catch (err) {
    panel.innerHTML = `<div class="anomaly-classification UNKNOWN">UNAVAILABLE</div>
      <div class="anomaly-score-label text-muted">${escapeHtml(err.message)}</div>`;
  }
}

// ---------------------------------------------------------------------------
// Health panel
// ---------------------------------------------------------------------------
async function loadHealthPanel() {
  const panel = document.getElementById('health-panel');
  if (!panel) return;
  const source = AppMode.getSource();

  try {
    const h = await GridGuardAPI.analyticsHealth(EQUIPMENT_ID, source);

    const score    = h.health_score;
    const riskCls  = h.risk_level || 'UNKNOWN';
    const factors  = h.risk_factors || [];
    const rec      = h.recommendation || '';

    panel.innerHTML = `
      <div class="health-gauge-wrap">
        <div class="health-score-display risk-${escapeHtml(riskCls)}">
          ${score !== null && score !== undefined ? fmt(score, 0) + '/100' : '—'}
        </div>
        <div class="health-bar-track" style="width:100%" aria-label="Health score bar">
          <div class="health-bar-fill risk-${escapeHtml(riskCls)}"
               style="width:${score !== null && score !== undefined ? Math.max(0, Math.min(100, score)) : 0}%"></div>
        </div>
        <div class="badge ${statusBadgeClass(riskCls)} mt-2">${escapeHtml(riskCls)} RISK</div>
      </div>
      ${factors.length ? `
        <div class="metric-list mt-3">
          ${factors.slice(0, 3).map(f =>
            `<div class="metric-row"><span class="metric-label text-warning">⚠</span><span class="text-sm" style="color:var(--color-text-secondary)">${escapeHtml(f)}</span></div>`
          ).join('')}
        </div>` : ''}
      ${rec ? `<div class="text-xs mt-3" style="color:var(--color-text-secondary);font-style:italic">${escapeHtml(rec)}</div>` : ''}
      ${h.readings_used ? `<div class="text-xs text-muted mt-2">Based on ${h.readings_used} recent readings</div>` : ''}`;
  } catch (err) {
    panel.innerHTML = `<div class="state-empty"><span class="text-muted text-sm">${escapeHtml(err.message)}</span></div>`;
  }
}

// ---------------------------------------------------------------------------
// Forecast panel
// ---------------------------------------------------------------------------
async function loadForecastPanel() {
  const panel = document.getElementById('forecast-panel');
  if (!panel) return;
  const source = AppMode.getSource();

  try {
    const fc = await GridGuardAPI.forecast(EQUIPMENT_ID, source);

    const wh       = fc.predicted_energy_wh;
    const conf     = fc.confidence_note || '';
    const method   = fc.method || '';
    const forecastTs = fc.forecast_timestamp;
    const note     = fc.prototype_note || '';

    panel.innerHTML = `
      <div style="display:flex;align-items:baseline;gap:var(--space-2);margin-bottom:var(--space-3)">
        <span class="forecast-value">${wh !== null && wh !== undefined ? fmt(wh, 3) : '—'}</span>
        <span class="forecast-unit">Wh forecast next hour</span>
      </div>
      <div class="metric-list">
        <div class="metric-row">
          <span class="metric-label">Forecast for</span>
          <span class="metric-value">${forecastTs ? formatTimestamp(forecastTs) : '—'}</span>
        </div>
        <div class="metric-row">
          <span class="metric-label">Method</span>
          <span class="metric-value text-sm">${escapeHtml(method)}</span>
        </div>
        <div class="metric-row">
          <span class="metric-label">Readings used</span>
          <span class="metric-value">${fc.readings_used || '—'}</span>
        </div>
      </div>
      ${conf ? `<div class="text-xs text-muted mt-3">${escapeHtml(conf)}</div>` : ''}
      <div class="prototype-note mt-3">${escapeHtml(note)}</div>`;
  } catch (err) {
    panel.innerHTML = `<div class="state-empty"><span class="text-muted text-sm">${escapeHtml(err.message)}</span></div>`;
  }
}

// ---------------------------------------------------------------------------
// Active alerts panel
// ---------------------------------------------------------------------------
async function loadAlertsPanel() {
  const panel = document.getElementById('active-alerts-panel');
  if (!panel) return;
  const source = AppMode.getSource();

  try {
    const result = await GridGuardAPI.alerts({
      equipment_id: EQUIPMENT_ID,
      source,
      active_only: true,
      limit: 8,
    });

    // Update nav badge
    const badge = document.getElementById('nav-alert-badge');
    if (badge) {
      if (result.active_count > 0) {
        badge.textContent = result.active_count;
        badge.style.display = 'inline';
      } else {
        badge.style.display = 'none';
      }
    }
    // Update summary bar
    setText('sum-alerts', result.active_count > 0 ? result.active_count + ' active' : 'None');

    if (!result.alerts || result.alerts.length === 0) {
      panel.innerHTML = `<div class="state-empty" style="padding:var(--space-5)">
        <span class="text-muted text-sm">No active alerts</span></div>`;
      return;
    }

    // Sort: CRITICAL first, then by recency
    const sorted = [...result.alerts].sort((a, b) => {
      const sev = { CRITICAL: 0, WARNING: 1 };
      const sa = sev[a.severity] ?? 2;
      const sb = sev[b.severity] ?? 2;
      if (sa !== sb) return sa - sb;
      return new Date(b.timestamp) - new Date(a.timestamp);
    });

    panel.innerHTML = sorted.map(alert => `
      <div class="alert-compact" role="listitem">
        <div class="alert-compact-icon ${escapeHtml(alert.severity)}" aria-hidden="true">
          ${alert.severity === 'CRITICAL'
            ? '<svg width="10" height="10" viewBox="0 0 20 20" fill="currentColor"><path fill-rule="evenodd" d="M18 10a8 8 0 11-16 0 8 8 0 0116 0zm-7 4a1 1 0 11-2 0 1 1 0 012 0zm-1-9a1 1 0 00-1 1v4a1 1 0 102 0V6a1 1 0 00-1-1z" clip-rule="evenodd"/></svg>'
            : '<svg width="10" height="10" viewBox="0 0 20 20" fill="currentColor"><path fill-rule="evenodd" d="M8.257 3.099c.765-1.36 2.722-1.36 3.486 0l5.58 9.92c.75 1.334-.213 2.98-1.742 2.98H4.42c-1.53 0-2.493-1.646-1.743-2.98l5.58-9.92zM11 13a1 1 0 11-2 0 1 1 0 012 0zm-1-8a1 1 0 00-1 1v3a1 1 0 002 0V6a1 1 0 00-1-1z" clip-rule="evenodd"/></svg>'}
        </div>
        <div class="alert-compact-text">
          <div class="alert-compact-type">${escapeHtml(alert.alert_type)}</div>
          <div class="alert-compact-msg">${escapeHtml(alert.message)}</div>
        </div>
        <div class="alert-compact-ts">${formatTimestamp(alert.timestamp)}</div>
      </div>`).join('');
  } catch (err) {
    panel.innerHTML = `<div class="state-error" style="padding:var(--space-4)"><span>⚠ ${escapeHtml(err.message)}</span></div>`;
  }
}

// ---------------------------------------------------------------------------
// Summary bar update
// ---------------------------------------------------------------------------
async function loadSummaryBar() {
  try {
    const s = await GridGuardAPI.analyticsSummary(EQUIPMENT_ID, AppMode.getSource());
    setText('sum-equip', s.total_telemetry_readings + ' readings');
    setText('sum-last', s.last_updated ? formatTimestamp(s.last_updated) : '—');
    const cls = s.anomaly_count > 0 ? 'text-warning' : 'text-normal';
    const el = document.getElementById('sum-anomaly');
    if (el) el.innerHTML = `<span class="${cls}">${s.anomaly_count} anomal${s.anomaly_count === 1 ? 'y' : 'ies'}</span>`;
  } catch (_) { /* non-critical */ }
}

// ---------------------------------------------------------------------------
// Initial history load for charts
// ---------------------------------------------------------------------------
async function loadChartHistory() {
  try {
    const rows = await GridGuardAPI.telemetryHistory({
      equipment_id: EQUIPMENT_ID,
      source: AppMode.getSource(),
      limit: CHART_WINDOW,
    });
    // API returns newest-first; reverse for chart (oldest-first)
    const sorted = [...rows].reverse();

    if (powerChart) {
      powerChart.load(sorted.map(r => ({
        label: formatTime(r.timestamp),
        values: [r.power_w],
      })));
    }
    if (multiChart) {
      multiChart.load(sorted.map(r => ({
        label: formatTime(r.timestamp),
        values: [r.voltage_v, r.current_a, r.temperature_c],
      })));
    }
    if (tempChart) {
      tempChart.load(sorted.map(r => ({
        label: formatTime(r.timestamp),
        values: [r.temperature_c],
      })));
    }
    if (energyChart) {
      energyChart.load(sorted.map(r => ({
        label: formatTime(r.timestamp),
        values: [r.energy_wh],
      })));
    }
  } catch (_) { /* Charts just remain empty */ }
}

function clearDashboardValues() {
  lastTelemetry = null;
  prevTelemetry = null;
  isStale = false;
  ['kpi-voltage', 'kpi-current', 'kpi-power', 'kpi-temp', 'kpi-energy'].forEach(id => {
    const el = document.getElementById(id);
    if (el) { el.textContent = '—'; el.classList.add('unavailable'); }
  });
  ['kpi-voltage-status', 'kpi-current-status', 'kpi-power-status', 'kpi-temp-status'].forEach(id => {
    _setKpiStatus(id, '—');
  });
  ['kpi-voltage-trend', 'kpi-current-trend', 'kpi-power-trend', 'kpi-temp-trend', 'kpi-energy-trend'].forEach(id => {
    setText(id, '');
  });
  ['kpi-voltage-ts', 'kpi-current-ts', 'kpi-power-ts', 'kpi-temp-ts', 'kpi-energy-ts'].forEach(id => {
    setText(id, 'No data');
  });
  if (powerChart)  powerChart.clear();
  if (multiChart)  multiChart.clear();
  if (tempChart)   tempChart.clear();
  if (energyChart) energyChart.clear();
}

function updateModeBars(latestT) {
  const isDemo = AppMode.getMode() === 'DEMO';
  const demoBar = document.getElementById('demo-controls-bar');
  const hwBar = document.getElementById('hardware-status-bar');
  if (demoBar) demoBar.style.display = isDemo ? 'block' : 'none';
  if (hwBar) hwBar.style.display = isDemo ? 'none' : 'block';

  if (!isDemo) {
    const badge = document.getElementById('hw-conn-badge');
    const lastComm = document.getElementById('hw-last-comm');
    if (!latestT) {
      if (badge) { badge.className = 'badge badge-offline'; badge.textContent = 'WAITING FOR FIRST DATA'; }
      if (lastComm) lastComm.textContent = 'None yet';
    } else {
      const age = secondsSince(latestT.timestamp);
      if (lastComm) lastComm.textContent = formatTimestamp(latestT.timestamp);
      if (badge) {
        if (age <= 20) {
          badge.className = 'badge badge-normal'; badge.textContent = 'CONNECTED';
        } else if (age <= 90) {
          badge.className = 'badge badge-warning'; badge.textContent = 'STALE';
        } else {
          badge.className = 'badge badge-critical'; badge.textContent = 'DISCONNECTED';
        }
      }
    }
  }
}

// ---------------------------------------------------------------------------
// Offline-Capable Local Demo Simulator (runs in DEMO MODE if API is offline)
// ---------------------------------------------------------------------------
let backendOnline = false;

const LocalDemoSimulator = (function () {
  let timer = null;
  let state = 'STOPPED'; // RUNNING | STOPPED
  let scenario = 'NORMAL';
  let sampleCount = 0;
  let energyWh = 0;
  let step = 0;

  const SCENARIOS = {
    NORMAL:                { v: 12.0,  i: 1.8,  t: 42.0, status: 'normal',   cls: 'NORMAL',  score: 96, risk: 'LOW' },
    HIGH_CURRENT:          { v: 11.7,  i: 4.8,  t: 58.0, status: 'warning',  cls: 'ANOMALY', score: 62, risk: 'MEDIUM' },
    HIGH_TEMPERATURE:      { v: 11.9,  i: 2.4,  t: 78.5, status: 'critical', cls: 'ANOMALY', score: 42, risk: 'HIGH' },
    VOLTAGE_DROP:          { v: 9.2,   i: 2.1,  t: 47.0, status: 'warning',  cls: 'ANOMALY', score: 68, risk: 'MEDIUM' },
    POWER_SPIKE:           { v: 12.4,  i: 5.2,  t: 63.0, status: 'critical', cls: 'ANOMALY', score: 48, risk: 'HIGH' },
    EQUIPMENT_DEGRADATION: { v: 11.4,  i: 2.9,  t: 64.0, status: 'warning',  cls: 'ANOMALY', score: 55, risk: 'HIGH' },
  };

  function _jitter(amp) {
    return (Math.random() - 0.5) * 2 * amp;
  }

  function _nextReading() {
    const p = SCENARIOS[scenario] || SCENARIOS.NORMAL;
    const drift = scenario === 'EQUIPMENT_DEGRADATION' ? Math.min(step * 0.03, 1.5) : 0;
    const voltage_v = +(p.v + _jitter(0.15)).toFixed(3);
    const current_a = +(Math.max(0.1, p.i + drift + _jitter(0.12))).toFixed(3);
    const power_w = +(voltage_v * current_a).toFixed(3);
    const temperature_c = +(p.t + drift * 3 + _jitter(0.6)).toFixed(2);
    energyWh = +(energyWh + power_w * (2 / 3600)).toFixed(4);
    step += 1;
    sampleCount += 1;

    return {
      id: sampleCount,
      device_id: 'LOCAL_DEMO_SIM',
      equipment_id: EQUIPMENT_ID,
      source: 'simulator',
      timestamp: new Date().toISOString(),
      voltage_v,
      current_a,
      power_w,
      temperature_c,
      energy_wh: energyWh,
      status: p.status,
    };
  }

  function _renderLocalPanels(reading) {
    const p = SCENARIOS[scenario] || SCENARIOS.NORMAL;
    const anomalyEl = document.getElementById('anomaly-panel');
    if (anomalyEl) {
      anomalyEl.innerHTML = `
        <div class="anomaly-classification ${escapeHtml(p.cls)}">${escapeHtml(p.cls)}</div>
        <div class="anomaly-score-label">Local Demo Scenario: <strong>${escapeHtml(scenario)}</strong></div>
        <div class="anomaly-score-label" style="margin-top:4px"><span class="badge ${statusBadgeClass(p.status)}">${escapeHtml(p.status.toUpperCase())}</span></div>
        <div class="text-xs text-muted mt-2">Client-side Demo Engine (No API required)</div>`;
    }
    const healthEl = document.getElementById('health-panel');
    if (healthEl) {
      healthEl.innerHTML = `
        <div class="health-gauge-wrap">
          <div class="health-score-display risk-${escapeHtml(p.risk)}">${p.score}/100</div>
          <div class="health-bar-track" style="width:100%"><div class="health-bar-fill risk-${escapeHtml(p.risk)}" style="width:${p.score}%"></div></div>
          <div class="badge ${statusBadgeClass(p.risk)} mt-2">${escapeHtml(p.risk)} RISK</div>
        </div>
        <div class="text-xs text-muted mt-2">Local Demo Engine — ${sampleCount} samples</div>`;
    }
    const forecastEl = document.getElementById('forecast-panel');
    if (forecastEl) {
      forecastEl.innerHTML = `
        <div style="display:flex;align-items:baseline;gap:var(--space-2);margin-bottom:var(--space-3)">
          <span class="forecast-value">${fmt(reading.power_w, 2)}</span>
          <span class="forecast-unit">Wh est. next hour</span>
        </div>
        <div class="prototype-note">Local Demo Engine active — backend API not required.</div>`;
    }
    const alertsEl = document.getElementById('active-alerts-panel');
    if (alertsEl) {
      if (p.status === 'normal') {
        setText('sum-alerts', 'None');
        alertsEl.innerHTML = `<div class="state-empty" style="padding:var(--space-5)"><span class="text-muted text-sm">No active alerts (NORMAL)</span></div>`;
      } else {
        setText('sum-alerts', '1 active');
        alertsEl.innerHTML = `
          <div class="alert-compact" role="listitem">
            <div class="alert-compact-icon ${p.status === 'critical' ? 'CRITICAL' : 'WARNING'}">!</div>
            <div class="alert-compact-text">
              <div class="alert-compact-type">${escapeHtml(scenario)}</div>
              <div class="alert-compact-msg">Simulated ${escapeHtml(scenario.toLowerCase().replace('_', ' '))} condition (${fmt(reading.voltage_v, 2)}V, ${fmt(reading.current_a, 2)}A)</div>
            </div>
            <div class="alert-compact-ts">${formatTimestamp(reading.timestamp)}</div>
          </div>`;
      }
    }
  }

  function _updateBadges() {
    const badge = document.getElementById('sim-state-badge');
    const countEl = document.getElementById('sim-sample-count');
    const errEl = document.getElementById('sim-error-msg');
    if (errEl) errEl.style.display = 'none';
    if (badge) {
      badge.textContent = state === 'RUNNING' ? 'RUNNING (LOCAL)' : 'STOPPED (LOCAL)';
      badge.className = 'badge ' + (state === 'RUNNING' ? 'badge-normal' : 'badge-offline');
    }
    if (countEl) countEl.textContent = `Samples: ${sampleCount}`;
  }

  function _tick() {
    if (state !== 'RUNNING' || AppMode.getMode() !== 'DEMO') return;
    const r = _nextReading();
    lastTelemetry = r;
    isStale = false;
    updateKPIs(r);
    updateModeBars(r);
    pushToCharts(r);
    _renderLocalPanels(r);
    _updateBadges();
    AppStatus.setLastUpdate(r.timestamp);
    AppStatus.setConnectionStatus('connected');
    AppStatus.setSource('SIMULATOR');
    setText('sum-equip', `${sampleCount} local samples`);
  }

  function start(newScenario) {
    if (AppMode.getMode() !== 'DEMO') return;
    if (newScenario) scenario = newScenario;
    const sel = document.getElementById('sim-scenario-select');
    if (sel) sel.value = scenario;
    if (timer) clearInterval(timer);
    state = 'RUNNING';
    renderEquipmentStatus({
      equipment_id: EQUIPMENT_ID,
      name: '12V DC Motor (Local Demo)',
      equipment_type: 'DC_MOTOR',
      rated_voltage: 12.0,
      status: 'active',
    }, lastTelemetry);
    setText('equipment-status-label', `${EQUIPMENT_ID} — 12V DC Motor (Local Demo)`);
    _tick();
    timer = setInterval(_tick, 2000);
  }

  function stop() {
    state = 'STOPPED';
    if (timer) { clearInterval(timer); timer = null; }
    _updateBadges();
  }

  function reset() {
    sampleCount = 0;
    energyWh = 0;
    step = 0;
    clearDashboardValues();
    if (state === 'RUNNING') _tick();
    else _updateBadges();
  }

  function setScenario(s) {
    scenario = s || 'NORMAL';
    if (state === 'RUNNING') _tick();
  }

  function isRunning() { return state === 'RUNNING'; }

  return { start, stop, reset, setScenario, isRunning };
})();

async function syncSimulatorControls() {
  if (AppMode.getMode() !== 'DEMO' || !backendOnline) return;
  try {
    let st = await GridGuardAPI.simulatorStatus();
    const badge = document.getElementById('sim-state-badge');
    const countEl = document.getElementById('sim-sample-count');
    const sel = document.getElementById('sim-scenario-select');
    if (badge) {
      badge.textContent = st.state;
      badge.className = 'badge ' + (st.state === 'RUNNING' ? 'badge-normal' : (st.state === 'PAUSED' ? 'badge-warning' : 'badge-offline'));
    }
    if (countEl) countEl.textContent = `Samples: ${st.sample_count}`;
    if (sel && st.scenario) sel.value = st.scenario;
  } catch (_) { /* ignore */ }
}

// ---------------------------------------------------------------------------
// Full page load
// ---------------------------------------------------------------------------
async function loadDashboard() {
  const source = AppMode.getSource();
  updateModeBars(null);

  // Backend health
  try {
    await GridGuardAPI.health();
    backendOnline = true;
    LocalDemoSimulator.stop();
    setText('sum-backend', 'Online');
    AppStatus.setConnectionStatus('connected');
  } catch (err) {
    backendOnline = false;
    if (AppMode.getMode() === 'DEMO') {
      setText('sum-backend', 'Local Demo (No API)');
      const sel = document.getElementById('sim-scenario-select');
      LocalDemoSimulator.start(sel ? sel.value : 'NORMAL');
      return;
    }
    LocalDemoSimulator.stop();
    setText('sum-backend', 'Offline');
    AppStatus.setConnectionStatus('disconnected');
  }

  // Latest telemetry strictly for active mode source
  try {
    const t = await GridGuardAPI.telemetryLatest(EQUIPMENT_ID, source);
    if (source !== AppMode.getSource()) return;
    lastTelemetry = t;
    updateKPIs(t);
    updateModeBars(t);
    AppStatus.setLastUpdate(t.timestamp);

    const src = inferSource(t.device_id, t.source);
    AppStatus.setSource(src);

    // Check staleness (>20s)
    if (secondsSince(t.timestamp) > 20) {
      AppStatus.setConnectionStatus('stale');
      isStale = true;
    } else {
      AppStatus.setConnectionStatus('connected');
    }
  } catch (err) {
    updateModeBars(null);
    AppStatus.setSource(AppMode.getMode() === 'REAL' ? 'ESP32' : 'SIMULATOR');
    AppStatus.setLastUpdate(null);
    if (err.status === 404) {
      AppStatus.setConnectionStatus(AppMode.getMode() === 'REAL' ? 'waiting' : 'disconnected');
    } else {
      AppStatus.setConnectionStatus('disconnected');
    }
  }

  // Equipment info
  try {
    const eq = await GridGuardAPI.equipmentById(EQUIPMENT_ID);
    renderEquipmentStatus(eq, lastTelemetry);
    setText('equipment-status-label', eq.equipment_id + ' — ' + eq.name);
    setText('header-equipment-id', eq.equipment_id);
  } catch (_) {
    renderEquipmentStatus(null, lastTelemetry);
  }

  await Promise.allSettled([
    loadChartHistory(),
    loadAnomalyPanel(),
    loadHealthPanel(),
    loadForecastPanel(),
    loadAlertsPanel(),
    loadSummaryBar(),
    syncSimulatorControls(),
  ]);
}

// ---------------------------------------------------------------------------
// WebSocket live updates
// ---------------------------------------------------------------------------
function connectWebSocket() {
  GridGuardWS.on('telemetry', function (data) {
    if (data.equipment_id && data.equipment_id !== EQUIPMENT_ID) return;
    if (data.source && data.source !== AppMode.getSource()) return;

    lastTelemetry = data;
    isStale = false;

    updateKPIs(data);
    updateModeBars(data);
    pushToCharts(data);
    AppStatus.setLastUpdate(data.timestamp);
    AppStatus.setConnectionStatus('connected');
    AppStatus.setSource(inferSource(data.device_id, data.source));

    // Reload AI panels periodically (every ~10 updates to avoid hammering)
    if (Math.random() < 0.1) {
      loadAnomalyPanel();
      loadHealthPanel();
    }
    // Refresh alerts if new alerts were generated
    if (data.alerts > 0) {
      loadAlertsPanel();
    }
    if (AppMode.getMode() === 'DEMO') {
      syncSimulatorControls();
    }
  });

  GridGuardWS.on('alert_event', loadAlertsPanel);

  GridGuardWS.on('stale', function () {
    if (!isStale) {
      isStale = true;
      AppStatus.setConnectionStatus('stale');
      updateModeBars(lastTelemetry);
    }
  });

  GridGuardWS.on('disconnected', function () {
    AppStatus.setConnectionStatus('disconnected');
  });

  GridGuardWS.on('connected', function () {
    if (!isStale) AppStatus.setConnectionStatus('connected');
  });

  GridGuardWS.connect();
}

// ---------------------------------------------------------------------------
// Refresh button
// ---------------------------------------------------------------------------
document.addEventListener('DOMContentLoaded', async function () {
  initCharts();
  await loadDashboard();
  connectWebSocket();

  // Periodic refresh for AI panels (every 30s) since WS doesn't push them
  setInterval(() => {
    if (document.hidden) return;
    if (!backendOnline && AppMode.getMode() === 'DEMO') return;
    loadAnomalyPanel();
    loadHealthPanel();
    loadForecastPanel();
    loadAlertsPanel();
  }, 30000);

  // Refresh button
  const btn = document.getElementById('btn-refresh');
  if (btn) btn.addEventListener('click', async () => {
    btn.disabled = true;
    await loadDashboard();
    btn.disabled = false;
  });

  // Presentation mode toggle
  const presBtn = document.getElementById('btn-presentation-mode');
  const setPresentationMode = (active) => {
    document.body.classList.toggle('presentation-mode', active);
    if (presBtn) presBtn.textContent = active ? 'Exit Presentation' : 'Presentation Mode';
    if (active && document.documentElement.requestFullscreen) {
      document.documentElement.requestFullscreen().catch(() => {});
    } else if (!active && document.fullscreenElement && document.exitFullscreen) {
      document.exitFullscreen().catch(() => {});
    }
  };
  if (presBtn) presBtn.addEventListener('click', () => {
    setPresentationMode(!document.body.classList.contains('presentation-mode'));
  });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && document.body.classList.contains('presentation-mode')) {
      setPresentationMode(false);
    }
  });

  // Demo mode simulator controls
  const simErr = document.getElementById('sim-error-msg');
  const runSimAction = async (fn, localFn) => {
    if (simErr) simErr.style.display = 'none';
    if (!backendOnline) {
      if (localFn) localFn();
      return;
    }
    try {
      await fn();
      await syncSimulatorControls();
    } catch (err) {
      if (simErr) { simErr.textContent = err.message; simErr.style.display = 'block'; }
    }
  };
  const simStartBtn = document.getElementById('btn-sim-start');
  const simStopBtn  = document.getElementById('btn-sim-stop');
  const simResetBtn = document.getElementById('btn-sim-reset');
  const simSel      = document.getElementById('sim-scenario-select');
  if (simStartBtn) simStartBtn.addEventListener('click', () => runSimAction(
    () => GridGuardAPI.simulatorStart({ scenario: simSel ? simSel.value : 'NORMAL', equipment_id: EQUIPMENT_ID }),
    () => LocalDemoSimulator.start(simSel ? simSel.value : 'NORMAL')
  ));
  if (simStopBtn) simStopBtn.addEventListener('click', () => runSimAction(
    () => GridGuardAPI.simulatorStop(),
    () => LocalDemoSimulator.stop()
  ));
  if (simResetBtn) simResetBtn.addEventListener('click', () => runSimAction(
    () => GridGuardAPI.simulatorReset(),
    () => LocalDemoSimulator.reset()
  ));
  if (simSel) simSel.addEventListener('change', () => runSimAction(
    () => GridGuardAPI.simulatorConfig({ scenario: simSel.value, equipment_id: EQUIPMENT_ID }),
    () => LocalDemoSimulator.setScenario(simSel.value)
  ));

  // Mode change handler: clear stale data and reload strictly for new mode
  window.addEventListener('gridguard:modechange', async () => {
    LocalDemoSimulator.stop();
    clearDashboardValues();
    await loadDashboard();
  });
});
