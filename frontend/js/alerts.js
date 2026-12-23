/**
 * alerts.js — Alert management page
 */
'use strict';

const EQUIPMENT_ID = (window.GRIDGUARD_CONFIG || {}).equipmentId || 'MOTOR_001';

let currentSeverity = '';    // '' = all
let activeOnly = false;
let searchQuery = '';
let cachedAlerts = [];

// Alert type → human-readable labels
const ALERT_TYPE_LABELS = {
  HIGH_TEMPERATURE:    'High Temperature',
  HIGH_CURRENT:        'High Current',
  LOW_VOLTAGE:         'Low Voltage',
  POWER_SPIKE:         'Power Spike',
  AI_ANOMALY:          'AI Anomaly',
  HEALTH_DEGRADATION:  'Health Degradation',
};

function alertTypeLabel(type) {
  return ALERT_TYPE_LABELS[type] || type;
}

function renderAlerts(alerts) {
  const list = document.getElementById('alerts-list');
  if (!list) return;

  if (!alerts || alerts.length === 0) {
    list.innerHTML = `<div class="state-empty" style="padding:var(--space-8)">
      <svg width="32" height="32" viewBox="0 0 20 20" fill="currentColor" style="color:var(--color-text-muted);opacity:0.4" aria-hidden="true"><path fill-rule="evenodd" d="M8.257 3.099c.765-1.36 2.722-1.36 3.486 0l5.58 9.92c.75 1.334-.213 2.98-1.742 2.98H4.42c-1.53 0-2.493-1.646-1.743-2.98l5.58-9.92zM11 13a1 1 0 11-2 0 1 1 0 012 0zm-1-8a1 1 0 00-1 1v3a1 1 0 002 0V6a1 1 0 00-1-1z" clip-rule="evenodd"/></svg>
      <span class="text-muted">No alerts found for the selected filters.</span>
    </div>`;
    return;
  }

  // Sort: CRITICAL first, then WARNING, then by recency
  const sorted = [...alerts].sort((a, b) => {
    const sevOrder = { CRITICAL: 0, WARNING: 1 };
    const sa = sevOrder[a.severity] ?? 2;
    const sb = sevOrder[b.severity] ?? 2;
    if (sa !== sb) return sa - sb;
    return new Date(b.timestamp) - new Date(a.timestamp);
  });

  list.innerHTML = sorted.map(alert => `
    <div class="alert-row" role="listitem">
      <div class="alert-severity-bar ${escapeHtml(alert.severity)}" aria-hidden="true"></div>
      <div class="alert-content">
        <div class="alert-title ${escapeHtml(alert.severity)}">
          ${escapeHtml(alertTypeLabel(alert.alert_type))}
        </div>
        <div class="alert-message">${escapeHtml(alert.message)}</div>
        <div class="alert-meta">
          <span class="badge ${statusBadgeClass(alert.severity)}">${escapeHtml(alert.severity)}</span>
          <span class="badge ${alert.is_active ? 'badge-warning' : 'badge-offline'}">${alert.is_active ? 'ACTIVE' : 'INACTIVE'}</span>
          <span class="badge badge-offline">${escapeHtml(alert.status)}</span>
          <span>Equipment: <strong>${escapeHtml(alert.equipment_id)}</strong></span>
          ${alert.telemetry_id ? `<span>Telemetry ID: #${alert.telemetry_id}</span>` : ''}
          ${alert.acknowledged_at ? `<span>Ack: ${escapeHtml(formatTimestamp(alert.acknowledged_at))}</span>` : ''}
          ${alert.resolved_at ? `<span>Resolved: ${escapeHtml(formatTimestamp(alert.resolved_at))}</span>` : ''}
        </div>
      </div>
      <div style="display:flex;flex-direction:column;align-items:flex-end;gap:var(--space-2);flex-shrink:0">
        <div style="font-size:var(--font-size-xs);color:var(--color-text-muted);white-space:nowrap">
          ${formatTimestamp(alert.timestamp)}
        </div>
        <div style="display:flex;gap:var(--space-2)">
          <button class="btn btn-secondary btn-sm" data-alert-detail="${escapeHtml(alert.alert_id)}">Details</button>
          ${alert.status === 'OPEN'
            ? `<button class="btn btn-secondary btn-sm" data-alert-action="acknowledge" data-alert-id="${escapeHtml(alert.alert_id)}">Acknowledge</button>`
            : ''}
          ${alert.status !== 'RESOLVED'
            ? `<button class="btn btn-primary btn-sm" data-alert-action="resolve" data-alert-id="${escapeHtml(alert.alert_id)}">Resolve</button>`
            : ''}
        </div>
      </div>
    </div>`).join('');

  list.querySelectorAll('[data-alert-action]').forEach(btn => {
    btn.addEventListener('click', () => handleAlertAction(btn.dataset.alertAction, btn.dataset.alertId, btn));
  });
  list.querySelectorAll('[data-alert-detail]').forEach(btn => {
    btn.addEventListener('click', () => openAlertModal(btn.dataset.alertDetail));
  });
}

function openAlertModal(alertId) {
  const alertObj = cachedAlerts.find(a => a.alert_id === alertId);
  const modal = document.getElementById('alert-detail-modal');
  const body = document.getElementById('alert-modal-body');
  if (!alertObj || !modal || !body) return;
  body.innerHTML = `
    <div class="metric-list">
      <div class="metric-row"><span class="metric-label">Alert ID</span><span class="metric-value font-mono text-xs">${escapeHtml(alertObj.alert_id)}</span></div>
      <div class="metric-row"><span class="metric-label">Equipment</span><span class="metric-value">${escapeHtml(alertObj.equipment_id)}</span></div>
      <div class="metric-row"><span class="metric-label">Type</span><span class="metric-value">${escapeHtml(alertTypeLabel(alertObj.alert_type))}</span></div>
      <div class="metric-row"><span class="metric-label">Severity</span><span class="metric-value"><span class="badge ${statusBadgeClass(alertObj.severity)}">${escapeHtml(alertObj.severity)}</span></span></div>
      <div class="metric-row"><span class="metric-label">Status</span><span class="metric-value"><span class="badge badge-offline">${escapeHtml(alertObj.status)}</span></span></div>
      <div class="metric-row"><span class="metric-label">Created</span><span class="metric-value">${escapeHtml(formatTimestamp(alertObj.timestamp))}</span></div>
      <div class="metric-row"><span class="metric-label">Acknowledged</span><span class="metric-value">${alertObj.acknowledged_at ? escapeHtml(formatTimestamp(alertObj.acknowledged_at)) : '—'}</span></div>
      <div class="metric-row"><span class="metric-label">Resolved</span><span class="metric-value">${alertObj.resolved_at ? escapeHtml(formatTimestamp(alertObj.resolved_at)) : '—'}</span></div>
    </div>
    <div style="margin-top:var(--space-4);padding:var(--space-3);background:var(--color-surface-2);border:1px solid var(--color-border);border-radius:var(--radius-md);font-size:var(--font-size-sm)">
      ${escapeHtml(alertObj.message)}
    </div>
  `;
  modal.classList.add('open');
}

async function handleAlertAction(action, alertId, btn) {
  if (!alertId) return;
  btn.disabled = true;
  try {
    if (action === 'acknowledge') {
      await GridGuardAPI.acknowledgeAlert(alertId);
      if (window.GridGuardToast) GridGuardToast.show(`Alert ${alertId} acknowledged`, 'success');
    } else if (action === 'resolve') {
      await GridGuardAPI.resolveAlert(alertId);
      if (window.GridGuardToast) GridGuardToast.show(`Alert ${alertId} resolved`, 'success');
    }
    await loadAlerts();
  } catch (err) {
    btn.disabled = false;
    if (window.GridGuardToast) GridGuardToast.show(`Failed to ${action} alert: ${err.message}`, 'error');
  }
}

async function loadAlerts() {
  const list = document.getElementById('alerts-list');
  if (list) list.innerHTML = `<div class="state-loading" style="padding:var(--space-8)"><div class="spinner"></div></div>`;

  const params = {
    equipment_id: EQUIPMENT_ID,
    source: AppMode.getSource(),
    limit: 200,
  };
  if (currentSeverity) params.severity = currentSeverity;
  if (activeOnly) params.active_only = true;

  try {
    const result = await GridGuardAPI.alerts(params);
    cachedAlerts = result.alerts || [];

    // Update page subtitle
    const countEl = document.getElementById('alert-summary-count');
    if (countEl) {
      countEl.textContent = `${result.total} alert${result.total !== 1 ? 's' : ''} (${result.active_count} active)`;
    }

    renderFilteredAlerts();
  } catch (err) {
    const list = document.getElementById('alerts-list');
    if (list) list.innerHTML = `<div class="state-error" style="padding:var(--space-6)">⚠ ${escapeHtml(err.message)}</div>`;
  }
}

function renderFilteredAlerts() {
  const q = searchQuery.trim().toLowerCase();
  if (!q) {
    renderAlerts(cachedAlerts);
    return;
  }
  const filtered = cachedAlerts.filter(a =>
    (a.alert_id || '').toLowerCase().includes(q) ||
    (a.equipment_id || '').toLowerCase().includes(q) ||
    (a.alert_type || '').toLowerCase().includes(q) ||
    (a.message || '').toLowerCase().includes(q)
  );
  renderAlerts(filtered);
}

function setActiveFilter(chipId, value) {
  // Severity filter
  document.querySelectorAll('[data-severity]').forEach(btn => {
    btn.className = 'filter-chip';
  });
  const el = document.querySelector(`[data-severity="${value}"]`);
  if (el) el.className = 'filter-chip active-' + (value || 'all');
  currentSeverity = value;
}

function setStatusFilter(activeOnlyValue) {
  document.querySelectorAll('[data-active]').forEach(btn => {
    btn.className = 'filter-chip';
  });
  const el = document.querySelector(`[data-active="${activeOnlyValue}"]`);
  if (el) el.className = 'filter-chip active-' + (activeOnlyValue ? 'active' : 'all');
  activeOnly = (activeOnlyValue === 'true' || activeOnlyValue === true);
}

document.addEventListener('DOMContentLoaded', () => {
  loadAlerts();

  // Severity filter chips
  document.querySelectorAll('[data-severity]').forEach(btn => {
    btn.addEventListener('click', () => {
      setActiveFilter(btn.id, btn.dataset.severity);
      loadAlerts();
    });
  });

  // Active-only filter chips
  document.querySelectorAll('[data-active]').forEach(btn => {
    btn.addEventListener('click', () => {
      setStatusFilter(btn.dataset.active);
      loadAlerts();
    });
  });

  // Refresh button
  const refreshBtn = document.getElementById('btn-refresh-alerts');
  if (refreshBtn) refreshBtn.addEventListener('click', loadAlerts);

  const closeModalBtn = document.getElementById('btn-close-alert-modal');
  const detailModal = document.getElementById('alert-detail-modal');
  if (closeModalBtn && detailModal) {
    closeModalBtn.addEventListener('click', () => detailModal.classList.remove('open'));
    detailModal.addEventListener('click', (e) => {
      if (e.target === detailModal) detailModal.classList.remove('open');
    });
  }

  const searchInput = document.getElementById('alert-search');
  if (searchInput) {
    searchInput.addEventListener('input', () => {
      searchQuery = searchInput.value || '';
      renderFilteredAlerts();
    });
  }

  // WebSocket: refresh when new alerts come in for active mode
  GridGuardWS.on('telemetry', (data) => {
    if (data.source && data.source !== AppMode.getSource()) return;
    AppStatus.setLastUpdate(data.timestamp);
    AppStatus.setSource(inferSource(data.device_id, data.source));
    AppStatus.setConnectionStatus('connected');
    if (data.alerts > 0) {
      loadAlerts(); // new alerts were generated
    }
  });
  GridGuardWS.on('alert_event', () => loadAlerts());
  GridGuardWS.on('disconnected', () => AppStatus.setConnectionStatus('disconnected'));
  GridGuardWS.on('stale', () => AppStatus.setConnectionStatus('stale'));
  GridGuardWS.connect();

  window.addEventListener('gridguard:modechange', () => {
    loadAlerts();
  });
});
