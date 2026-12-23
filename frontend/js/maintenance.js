/**
 * maintenance.js — Equipment Health & Maintenance page
 */
'use strict';

const EQUIPMENT_ID = (window.GRIDGUARD_CONFIG || {}).equipmentId || 'MOTOR_001';

async function loadHealthScore() {
  const panel = document.getElementById('health-score-panel');
  if (!panel) return;

  try {
    const h = await GridGuardAPI.analyticsHealth(EQUIPMENT_ID, AppMode.getSource());
    const score = h.health_score;
    const riskCls = h.risk_level || 'UNKNOWN';

    panel.innerHTML = `
      <div class="health-gauge-wrap">
        <div class="health-score-display risk-${escapeHtml(riskCls)}" style="font-size:var(--font-size-3xl)">
          ${score !== null && score !== undefined ? fmt(score, 0) : '—'}
          <span style="font-size:var(--font-size-lg);font-weight:normal;color:var(--color-text-secondary)">/100</span>
        </div>
        <div class="health-bar-track" style="width:100%;height:12px" aria-label="Health score: ${score !== null ? score : 'unavailable'}">
          <div class="health-bar-fill risk-${escapeHtml(riskCls)}"
               style="width:${score !== null && score !== undefined ? Math.max(0, Math.min(100, score)) : 0}%;height:100%"></div>
        </div>
        <div class="badge ${statusBadgeClass(riskCls)}">${escapeHtml(riskCls)} RISK</div>
      </div>
      <div class="metric-list mt-4" style="margin-top:var(--space-4)">
        <div class="metric-row"><span class="metric-label">Readings used</span><span class="metric-value">${h.readings_used || '—'}</span></div>
        <div class="metric-row"><span class="metric-label">Method</span><span class="metric-value text-sm">Rule-based heuristics</span></div>
      </div>`;
  } catch (err) {
    panel.innerHTML = `<div class="state-error"><span>⚠ ${escapeHtml(err.message)}</span></div>`;
  }
}

async function loadRiskPanel() {
  const panel = document.getElementById('risk-panel');
  if (!panel) return;

  try {
    const h = await GridGuardAPI.analyticsHealth(EQUIPMENT_ID, AppMode.getSource());
    const factors = h.risk_factors || [];
    const rec = h.recommendation || '';

    panel.innerHTML = `
      ${factors.length > 0 ? `
        <div class="card-title text-xs" style="margin-bottom:var(--space-3)">CONTRIBUTING RISK FACTORS</div>
        <ul class="risk-factor-list">
          ${factors.map(f => `<li class="risk-factor-item">${escapeHtml(f)}</li>`).join('')}
        </ul>` : `<div class="text-sm text-muted mb-4" style="margin-bottom:var(--space-4)">No risk factors identified in the current window.</div>`}

      ${rec ? `
        <div style="margin-top:var(--space-4);padding:var(--space-4);background:var(--color-info-bg);border:1px solid var(--color-info-border);border-radius:var(--radius-md)">
          <div class="text-xs font-semibold" style="color:var(--color-info);margin-bottom:var(--space-2);text-transform:uppercase;letter-spacing:0.04em">Recommendation</div>
          <div class="text-sm" style="color:var(--color-text)">${escapeHtml(rec)}</div>
        </div>` : ''}

      <div class="prototype-note mt-4" style="margin-top:var(--space-4)">
        ${escapeHtml(h.prototype_note || 'PROTOTYPE: Rule-based heuristics only.')}
      </div>`;
  } catch (err) {
    panel.innerHTML = `<div class="state-error"><span>⚠ ${escapeHtml(err.message)}</span></div>`;
  }
}

async function loadAnomalyHistory() {
  const tbody = document.getElementById('anomaly-table-body');
  if (!tbody) return;

  try {
    const result = await GridGuardAPI.anomalies({ equipment_id: EQUIPMENT_ID, source: AppMode.getSource(), limit: 50 });

    if (!result.predictions || result.predictions.length === 0) {
      tbody.innerHTML = `<tr><td colspan="5" class="text-center text-muted" style="padding:var(--space-5)">No anomaly predictions yet. Start the simulator to accumulate data.</td></tr>`;
      return;
    }

    tbody.innerHTML = result.predictions.map(p => {
      const cls = p.anomaly_classification || 'UNKNOWN';
      const sev = p.severity || 'NORMAL';
      return `<tr>
        <td class="col-ts">${escapeHtml(formatTimestamp(p.timestamp))}</td>
        <td><span class="badge ${cls === 'ANOMALY' ? 'badge-critical' : (cls === 'NORMAL' ? 'badge-normal' : 'badge-offline')}">${escapeHtml(cls)}</span></td>
        <td class="col-number">${p.anomaly_score !== null && p.anomaly_score !== undefined ? fmt(p.anomaly_score, 4) : '—'}</td>
        <td><span class="badge ${statusBadgeClass(sev)}">${escapeHtml(sev)}</span></td>
        <td class="col-number text-muted">${p.telemetry_id !== null && p.telemetry_id !== undefined ? '#' + p.telemetry_id : '—'}</td>
      </tr>`;
    }).join('');
  } catch (err) {
    tbody.innerHTML = `<tr><td colspan="5" class="text-center" style="padding:var(--space-5)"><span class="text-critical">⚠ ${escapeHtml(err.message)}</span></td></tr>`;
  }
}

async function loadSensorReadings() {
  const panel = document.getElementById('sensor-readings-panel');
  if (!panel) return;

  try {
    const t = await GridGuardAPI.telemetryLatest(EQUIPMENT_ID, AppMode.getSource());
    const ageS = secondsSince(t.timestamp);
    const staleNote = ageS > 20 ? `<span class="badge badge-warning">STALE (${Math.round(ageS)}s ago)</span>` : '';

    panel.innerHTML = `
      <div class="grid-3">
        <div class="metric-list">
          <div class="metric-row"><span class="metric-label">Voltage</span><span class="metric-value">${fmt(t.voltage_v, 3)} V</span></div>
          <div class="metric-row"><span class="metric-label">Current</span><span class="metric-value">${fmt(t.current_a, 3)} A</span></div>
        </div>
        <div class="metric-list">
          <div class="metric-row"><span class="metric-label">Power</span><span class="metric-value">${fmt(t.power_w, 2)} W</span></div>
          <div class="metric-row"><span class="metric-label">Energy (cum.)</span><span class="metric-value">${fmt(t.energy_wh, 4)} Wh</span></div>
        </div>
        <div class="metric-list">
          <div class="metric-row"><span class="metric-label">Temperature</span><span class="metric-value">${t.temperature_c === null || t.temperature_c === undefined ? 'N/A' : fmt(t.temperature_c, 1) + ' °C'}</span></div>
          <div class="metric-row"><span class="metric-label">Timestamp</span><span class="metric-value text-sm">${formatTimestamp(t.timestamp)} ${staleNote}</span></div>
        </div>
      </div>`;
  } catch (err) {
    panel.innerHTML = `<div class="state-empty"><span class="text-muted text-sm">No telemetry available. ${escapeHtml(err.message)}</span></div>`;
  }
}

async function loadAll() {
  await Promise.allSettled([
    loadHealthScore(),
    loadRiskPanel(),
    loadAnomalyHistory(),
    loadSensorReadings(),
  ]);
}

// WebSocket updates
GridGuardWS.on('telemetry', (data) => {
  if (data.source && data.source !== AppMode.getSource()) return;
  AppStatus.setLastUpdate(data.timestamp);
  AppStatus.setSource(inferSource(data.device_id, data.source));
  AppStatus.setConnectionStatus('connected');
  // Reload health every ~10 readings
  if (Math.random() < 0.1) {
    loadHealthScore();
    loadRiskPanel();
  }
});
GridGuardWS.on('disconnected', () => AppStatus.setConnectionStatus('disconnected'));
GridGuardWS.on('stale', () => AppStatus.setConnectionStatus('stale'));

window.addEventListener('gridguard:modechange', loadAll);

document.addEventListener('DOMContentLoaded', () => {
  loadAll();
  GridGuardWS.connect();

  const btn = document.getElementById('btn-refresh-health');
  if (btn) btn.addEventListener('click', loadAll);

  // Auto-refresh every 30s
  setInterval(() => {
    loadHealthScore();
    loadRiskPanel();
    loadAnomalyHistory();
    loadSensorReadings();
  }, 30000);
});
