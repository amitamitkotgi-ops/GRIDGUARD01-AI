/**
 * analytics.js — Historical analytics page
 */
'use strict';

const EQUIPMENT_ID = (window.GRIDGUARD_CONFIG || {}).equipmentId || 'MOTOR_001';

let currentLimit = 60;
let powerChart, voltageChart, currentChart, tempChart;
let currentHistoryData = [];

function initCharts() {
  const mkChart = (id, color, label) => new LineChart(id, {
    yLabel: label,
    colors: [color],
    lineWidth: 1.5,
    paddingLeft: 52,
    paddingBottom: 36,
  });

  powerChart   = mkChart('chart-power-hist',   CHART_COLORS.power,       'W');
  voltageChart = mkChart('chart-voltage-hist',  CHART_COLORS.voltage,     'V');
  currentChart = mkChart('chart-current-hist',  CHART_COLORS.current,     'A');
  tempChart    = mkChart('chart-temp-hist',      CHART_COLORS.temperature, '°C');
}

function updateCharts(rows) {
  // rows sorted newest-first from API; reverse to oldest-first for charts
  const sorted = [...rows].reverse();
  const labels = sorted.map(r => formatTime(r.timestamp));

  powerChart.update(labels,   [{ label: 'Power',       data: sorted.map(r => r.power_w)       }]);
  voltageChart.update(labels, [{ label: 'Voltage',     data: sorted.map(r => r.voltage_v)     }]);
  currentChart.update(labels, [{ label: 'Current',     data: sorted.map(r => r.current_a)     }]);
  tempChart.update(labels,    [{ label: 'Temperature', data: sorted.map(r => r.temperature_c) }]);
}

function updateTable(rows) {
  const tbody = document.getElementById('telemetry-table-body');
  const countLabel = document.getElementById('table-count-label');
  if (!tbody) return;

  if (!rows || rows.length === 0) {
    tbody.innerHTML = `<tr><td colspan="8" class="text-center text-muted" style="padding:var(--space-5)">No telemetry records in this time range.</td></tr>`;
    if (countLabel) countLabel.textContent = '';
    return;
  }

  if (countLabel) countLabel.textContent = `${rows.length} record${rows.length !== 1 ? 's' : ''}`;

  tbody.innerHTML = rows.map(r => {
    const src = inferSource(r.device_id || '', r.source);
    const statusCls = statusBadgeClass((r.status || 'normal').toUpperCase());
    return `<tr>
      <td class="col-ts">${escapeHtml(formatTimestamp(r.timestamp))}</td>
      <td class="col-number">${fmt(r.voltage_v, 3)}</td>
      <td class="col-number">${fmt(r.current_a, 3)}</td>
      <td class="col-number">${fmt(r.power_w, 2)}</td>
      <td class="col-number">${r.temperature_c === null || r.temperature_c === undefined ? 'N/A' : fmt(r.temperature_c, 1)}</td>
      <td class="col-number">${fmt(r.energy_wh, 4)}</td>
      <td><span class="badge ${statusCls}">${escapeHtml((r.status || 'normal').toUpperCase())}</span></td>
      <td><span class="badge ${statusBadgeClass(src)}">${escapeHtml(src)}</span></td>
    </tr>`;
  }).join('');
}

function updateEnergySummary(energy) {
  const panel = document.getElementById('energy-summary');
  if (!panel) return;

  if (!energy || energy.period_readings === 0) {
    panel.innerHTML = `<div class="state-empty" style="padding:var(--space-4)"><span class="text-muted text-sm">No energy data available yet. Start the simulator.</span></div>`;
    return;
  }

  panel.innerHTML = `
    <div class="card-header">
      <h2 class="card-title">Energy Summary</h2>
      <span class="text-xs text-muted">${energy.period_readings} readings</span>
    </div>
    <div class="card-body-compact" style="padding:var(--space-4)">
      <div class="grid-3">
        <div>
          <div class="kpi-label">Avg Power</div>
          <div class="kpi-value-row" style="margin-top:4px">
            <span class="kpi-value" style="font-size:var(--font-size-xl)">${fmt(energy.avg_power_w, 2)}</span>
            <span class="kpi-unit">W</span>
          </div>
        </div>
        <div>
          <div class="kpi-label">Peak Power</div>
          <div class="kpi-value-row" style="margin-top:4px">
            <span class="kpi-value" style="font-size:var(--font-size-xl)">${fmt(energy.max_power_w, 2)}</span>
            <span class="kpi-unit">W</span>
          </div>
        </div>
        <div>
          <div class="kpi-label">Cumulative Energy</div>
          <div class="kpi-value-row" style="margin-top:4px">
            <span class="kpi-value" style="font-size:var(--font-size-xl)">${fmt(energy.total_energy_wh, 4)}</span>
            <span class="kpi-unit">Wh</span>
          </div>
        </div>
        <div>
          <div class="kpi-label">Min Power</div>
          <div class="kpi-value-row" style="margin-top:4px">
            <span class="kpi-value" style="font-size:var(--font-size-xl)">${fmt(energy.min_power_w, 2)}</span>
            <span class="kpi-unit">W</span>
          </div>
        </div>
        <div>
          <div class="kpi-label">Forecast — Next Hour</div>
          <div class="kpi-value-row" style="margin-top:4px">
            <span class="kpi-value text-accent" style="font-size:var(--font-size-xl)">
              ${energy.forecast_next_hour_wh !== null && energy.forecast_next_hour_wh !== undefined ? fmt(energy.forecast_next_hour_wh, 3) : '—'}
            </span>
            <span class="kpi-unit">Wh</span>
          </div>
          <div class="text-xs text-muted mt-1">EWMA estimate — prototype</div>
        </div>
      </div>
    </div>`;
}

async function loadAnalyticsData(limit) {
  currentLimit = limit;
  const source = AppMode.getSource();

  // Load history + energy analytics + anomaly statistics in parallel (strictly filtered by mode source)
  const [histResult, energyResult, anomalyResult] = await Promise.allSettled([
    GridGuardAPI.telemetryHistory({ equipment_id: EQUIPMENT_ID, source, limit }),
    GridGuardAPI.analyticsEnergy(EQUIPMENT_ID, source),
    GridGuardAPI.anomalies({ equipment_id: EQUIPMENT_ID, source, limit: 200 }),
  ]);

  if (histResult.status === 'fulfilled') {
    currentHistoryData = histResult.value;
    updateCharts(currentHistoryData);
    updateTable(currentHistoryData);

    // Update header
    if (currentHistoryData.length > 0) {
      AppStatus.setLastUpdate(currentHistoryData[0].timestamp);
      const src = inferSource(currentHistoryData[0].device_id, currentHistoryData[0].source);
      AppStatus.setSource(src);
      AppStatus.setConnectionStatus(secondsSince(currentHistoryData[0].timestamp) < 30 ? 'connected' : 'stale');
    } else {
      AppStatus.setLastUpdate(null);
      AppStatus.setSource(AppMode.getMode() === 'REAL' ? 'ESP32' : 'SIMULATOR');
      AppStatus.setConnectionStatus(AppMode.getMode() === 'REAL' ? 'waiting' : 'disconnected');
    }
  } else {
    showError('telemetry-table-body', histResult.reason.message);
  }

  if (energyResult.status === 'fulfilled') {
    updateEnergySummary(energyResult.value);
  } else {
    const panel = document.getElementById('energy-summary');
    if (panel) panel.innerHTML = `<div class="state-error" style="padding:var(--space-4)">⚠ ${escapeHtml(energyResult.reason.message)}</div>`;
  }

  const anomPanel = document.getElementById('analytics-anomaly-summary');
  if (anomPanel) {
    if (anomalyResult.status === 'fulfilled') {
      const preds = anomalyResult.value.predictions || [];
      const anomCount = preds.filter(p => p.anomaly_classification === 'ANOMALY').length;
      const critCount = preds.filter(p => p.severity === 'CRITICAL').length;
      const warnCount = preds.filter(p => p.severity === 'WARNING').length;
      anomPanel.innerHTML = `
        <div class="card-header">
          <h2 class="card-title">AI Anomaly Statistics (Prototype — Isolation Forest)</h2>
          <span class="text-xs text-muted">${preds.length} evaluated readings</span>
        </div>
        <div style="padding:var(--space-3) var(--space-4);display:flex;gap:var(--space-6);flex-wrap:wrap">
          <div><span class="kpi-label">Total Anomalies:</span> <strong>${anomCount}</strong></div>
          <div><span class="kpi-label">Critical:</span> <strong class="text-critical">${critCount}</strong></div>
          <div><span class="kpi-label">Warning:</span> <strong class="text-warning">${warnCount}</strong></div>
          <div class="text-xs text-muted" style="margin-left:auto">Distinguished from measured telemetry</div>
        </div>`;
    } else {
      anomPanel.innerHTML = `<div class="state-empty" style="padding:var(--space-3)"><span class="text-muted text-sm">Anomaly statistics unavailable</span></div>`;
    }
  }
}

document.addEventListener('DOMContentLoaded', () => {
  initCharts();
  loadAnalyticsData(currentLimit);

  // Time-range buttons
  document.querySelectorAll('.time-range-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      document.querySelectorAll('.time-range-btn').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      const limit = parseInt(btn.dataset.limit, 10);
      loadAnalyticsData(limit);
    });
  });

  // CSV export button
  const exportBtn = document.getElementById('btn-export-csv');
  if (exportBtn) {
    exportBtn.addEventListener('click', () => {
      if (!currentHistoryData || currentHistoryData.length === 0) {
        alert('No data to export. Load some telemetry history first.');
        return;
      }
      if (window.GridGuardExport) {
        GridGuardExport.exportTelemetry(currentHistoryData, EQUIPMENT_ID, AppMode.getSource());
      }
    });
  }

  // WebSocket updates
  GridGuardWS.on('telemetry', (data) => {
    if (data.source && data.source !== AppMode.getSource()) return;
    AppStatus.setLastUpdate(data.timestamp);
    AppStatus.setSource(inferSource(data.device_id, data.source));
    AppStatus.setConnectionStatus('connected');
  });
  GridGuardWS.on('disconnected', () => AppStatus.setConnectionStatus('disconnected'));
  GridGuardWS.on('stale', () => AppStatus.setConnectionStatus('stale'));
  GridGuardWS.connect();

  window.addEventListener('gridguard:modechange', () => {
    currentHistoryData = [];
    loadAnalyticsData(currentLimit);
  });
});
