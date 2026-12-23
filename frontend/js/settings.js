/**
 * settings.js — Settings & System Information page
 */
'use strict';

const EQUIPMENT_ID = (window.GRIDGUARD_CONFIG || {}).equipmentId || 'MOTOR_001';

// Populate backend URL input from storage
const urlInput = document.getElementById('input-backend-url');
if (urlInput) {
  urlInput.value = localStorage.getItem('gridguard_backend_url') || window.location.origin;
}

// Save URL
const saveBtn = document.getElementById('btn-save-url');
if (saveBtn) saveBtn.addEventListener('click', () => {
  const val = (urlInput ? urlInput.value : '').trim();
  if (val) {
    localStorage.setItem('gridguard_backend_url', val);
    if (window.GridGuardToast) GridGuardToast.show('Backend URL saved. Reload to apply.', 'success');
  }
});

// Stale threshold preference
const staleInput = document.getElementById('input-stale-sec');
if (staleInput) {
  staleInput.value = localStorage.getItem('gridguard_stale_sec') || '15';
}
const saveStaleBtn = document.getElementById('btn-save-stale');
if (saveStaleBtn && staleInput) {
  saveStaleBtn.addEventListener('click', () => {
    const num = Math.max(5, Math.min(300, parseInt(staleInput.value, 10) || 15));
    staleInput.value = String(num);
    localStorage.setItem('gridguard_stale_sec', String(num));
    if (window.GridGuardToast) GridGuardToast.show(`Stale threshold saved (${num}s)`, 'success');
  });
}

async function syncSettingsSimulator() {
  try {
    const st = await GridGuardAPI.simulatorStatus();
    const badge = document.getElementById('settings-sim-badge');
    const samplesEl = document.getElementById('settings-sim-samples');
    const sel = document.getElementById('settings-sim-scenario');
    if (badge) {
      badge.textContent = st.state;
      badge.className = 'badge ' + (st.state === 'RUNNING' ? 'badge-normal' : (st.state === 'PAUSED' ? 'badge-warning' : 'badge-offline'));
    }
    if (samplesEl) samplesEl.textContent = `Samples generated: ${st.sample_count} (scenario: ${st.scenario})`;
    if (sel && st.scenario) sel.value = st.scenario;
  } catch (_) { /* ignore when backend offline */ }
}

// Test connection
const testBtn = document.getElementById('btn-test-conn');
const resultEl = document.getElementById('conn-test-result');
if (testBtn) testBtn.addEventListener('click', async () => {
  if (!resultEl) return;
  testBtn.disabled = true;
  resultEl.className = 'conn-test-result';
  resultEl.textContent = 'Testing…';

  try {
    const health = await GridGuardAPI.health();
    resultEl.className = 'conn-test-result ok';
    resultEl.textContent = `✓ Connected — ${escapeHtml(health.app_name)} v${escapeHtml(health.version)} | Database: ${escapeHtml(health.database)} | Server time: ${escapeHtml(health.timestamp)}`;
  } catch (err) {
    resultEl.className = 'conn-test-result error';
    resultEl.textContent = `✗ Connection failed: ${escapeHtml(err.message)}`;
  } finally {
    testBtn.disabled = false;
  }
});

// WebSocket URL display
const wsUrlEl = document.getElementById('ws-url-display');
if (wsUrlEl) {
  const base = localStorage.getItem('gridguard_backend_url') || window.location.origin;
  const wsProto = base.startsWith('https://') ? 'wss://' : 'ws://';
  const host = base.replace(/^https?:\/\//, '');
  wsUrlEl.textContent = `${wsProto}${host}/ws/telemetry`;
}

// WebSocket status
function updateWsStatus() {
  const el = document.getElementById('ws-status');
  if (!el) return;
  if (GridGuardWS.isConnected()) {
    el.innerHTML = '<span class="badge badge-normal">CONNECTED</span>';
  } else {
    el.innerHTML = '<span class="badge badge-offline">DISCONNECTED — reconnecting with backoff</span>';
  }
}

GridGuardWS.on('connected', updateWsStatus);
GridGuardWS.on('disconnected', updateWsStatus);

// System info
async function loadSystemInfo() {
  // Backend health
  try {
    const h = await GridGuardAPI.health();
    const el = document.getElementById('sys-backend-status');
    if (el) el.innerHTML = `<span class="badge badge-normal">ONLINE</span> <span class="text-sm text-muted">${escapeHtml(h.app_name)} ${escapeHtml(h.version)}</span>`;
    const dbEl = document.getElementById('sys-db-status');
    if (dbEl) dbEl.innerHTML = `<span class="badge ${h.database === 'connected' ? 'badge-normal' : 'badge-critical'}">${escapeHtml(h.database.toUpperCase())}</span>`;
  } catch (err) {
    const el = document.getElementById('sys-backend-status');
    if (el) el.innerHTML = `<span class="badge badge-critical">OFFLINE</span> <span class="text-sm text-muted">${escapeHtml(err.message)}</span>`;
  }

  // Summary (strictly filtered by active mode source)
  const source = AppMode.getSource();
  try {
    const s = await GridGuardAPI.analyticsSummary(EQUIPMENT_ID, source);
    setText('sys-equipment', s.equipment_id);
    setText('sys-total-readings', s.total_telemetry_readings + ' records');
    setText('sys-open-alerts', s.open_alert_count + ' active');

    // Source from latest telemetry
    const lat = await GridGuardAPI.telemetryLatest(EQUIPMENT_ID, source);
    const src = inferSource(lat.device_id, lat.source);
    const srcEl = document.getElementById('sys-source');
    if (srcEl) srcEl.innerHTML = `<span class="badge ${statusBadgeClass(src)}">${escapeHtml(src)}</span>`;
    AppStatus.setLastUpdate(lat.timestamp);
    AppStatus.setSource(src);
    AppStatus.setConnectionStatus('connected');
  } catch (_) {
    AppStatus.setLastUpdate(null);
    AppStatus.setSource(AppMode.getMode() === 'REAL' ? 'ESP32' : 'SIMULATOR');
    AppStatus.setConnectionStatus(AppMode.getMode() === 'REAL' ? 'waiting' : 'disconnected');
  }
}

// Export button
const exportBtn = document.getElementById('btn-export-all');
if (exportBtn) exportBtn.addEventListener('click', async () => {
  exportBtn.disabled = true;
  exportBtn.textContent = 'Exporting…';
  try {
    await GridGuardExport.fetchAndExport(EQUIPMENT_ID, 500, AppMode.getSource());
  } catch (err) {
    alert('Export failed: ' + err.message);
  } finally {
    exportBtn.disabled = false;
    exportBtn.textContent = 'Export CSV';
  }
});

// WebSocket status updates
GridGuardWS.on('telemetry', (data) => {
  if (data.source && data.source !== AppMode.getSource()) return;
  AppStatus.setLastUpdate(data.timestamp);
  AppStatus.setSource(inferSource(data.device_id, data.source));
  AppStatus.setConnectionStatus('connected');
  updateWsStatus();
});
GridGuardWS.on('disconnected', () => {
  AppStatus.setConnectionStatus('disconnected');
  updateWsStatus();
});
GridGuardWS.on('stale', () => AppStatus.setConnectionStatus('stale'));

window.addEventListener('gridguard:modechange', loadSystemInfo);

document.addEventListener('DOMContentLoaded', () => {
  loadSystemInfo();
  syncSettingsSimulator();
  GridGuardWS.connect();
  setTimeout(updateWsStatus, 2000); // allow WS to connect first

  const simSel = document.getElementById('settings-sim-scenario');
  const simStart = document.getElementById('btn-settings-sim-start');
  const simStop = document.getElementById('btn-settings-sim-stop');
  const simReset = document.getElementById('btn-settings-sim-reset');

  const runSim = async (fn, msg) => {
    try {
      await fn();
      await syncSettingsSimulator();
      if (window.GridGuardToast && msg) GridGuardToast.show(msg, 'success');
    } catch (err) {
      if (window.GridGuardToast) GridGuardToast.show(err.message, 'error');
    }
  };

  if (simStart) simStart.addEventListener('click', () => runSim(
    () => GridGuardAPI.simulatorStart({ scenario: simSel ? simSel.value : 'NORMAL', equipment_id: EQUIPMENT_ID }),
    'Simulator started'
  ));
  if (simStop) simStop.addEventListener('click', () => runSim(
    () => GridGuardAPI.simulatorStop(),
    'Simulator stopped'
  ));
  if (simReset) simReset.addEventListener('click', () => runSim(
    () => GridGuardAPI.simulatorReset(),
    'Simulator reset'
  ));
  if (simSel) simSel.addEventListener('change', () => runSim(
    () => GridGuardAPI.simulatorConfig({ scenario: simSel.value, equipment_id: EQUIPMENT_ID }),
    `Scenario set to ${simSel.value}`
  ));
});
