/**
 * equipment.js — Equipment registry page
 */
'use strict';

const EQUIPMENT_ID = (window.GRIDGUARD_CONFIG || {}).equipmentId || 'MOTOR_001';

async function loadEquipmentPage() {
  const container = document.getElementById('equipment-container');
  if (!container) return;

  const source = AppMode.getSource();
  try {
    // Load all equipment and latest telemetry in parallel (strictly filtered by mode source)
    const [listResult, latestT] = await Promise.allSettled([
      GridGuardAPI.equipmentList(),
      GridGuardAPI.telemetryLatest(EQUIPMENT_ID, source),
    ]);

    const equipList = listResult.status === 'fulfilled' ? listResult.value.equipment : [];
    const latest = latestT.status === 'fulfilled' ? latestT.value : null;

    if (!equipList || equipList.length === 0) {
      container.innerHTML = `<div class="state-empty"><span>No equipment registered. Start the backend — it seeds MOTOR_001 automatically.</span></div>`;
      return;
    }

    // Update header status
    if (latest) {
      AppStatus.setLastUpdate(latest.timestamp);
      AppStatus.setSource(inferSource(latest.device_id, latest.source));
      if (secondsSince(latest.timestamp) < 20) {
        AppStatus.setConnectionStatus('connected');
      } else {
        AppStatus.setConnectionStatus('stale');
      }
    } else {
      AppStatus.setLastUpdate(null);
      AppStatus.setSource(AppMode.getMode() === 'REAL' ? 'ESP32' : 'SIMULATOR');
      AppStatus.setConnectionStatus(AppMode.getMode() === 'REAL' ? 'waiting' : 'disconnected');
    }

    // Load health and alerts for each equipment (strictly filtered by mode source)
    const healthResults = await Promise.allSettled(
      equipList.map(eq => GridGuardAPI.analyticsHealth(eq.equipment_id, source))
    );
    const alertResults = await Promise.allSettled(
      equipList.map(eq => GridGuardAPI.alerts({ equipment_id: eq.equipment_id, source, active_only: true, limit: 5 }))
    );

    const tbody = document.getElementById('equipment-table-body');
    const countEl = document.getElementById('equipment-table-count');
    if (countEl) countEl.textContent = `${equipList.length} asset${equipList.length !== 1 ? 's' : ''}`;
    if (tbody) {
      tbody.innerHTML = equipList.map(eq => {
        const eqLatest = (eq.equipment_id === EQUIPMENT_ID) ? latest : null;
        const adminStatus = (eq.status || 'ACTIVE').toUpperCase();
        const src = eqLatest ? inferSource(eqLatest.device_id, eqLatest.source) : (AppMode.getMode() === 'REAL' ? 'ESP32' : 'SIMULATOR');
        return `<tr>
          <td class="font-mono">${escapeHtml(eq.equipment_id)}</td>
          <td>${escapeHtml(eq.name)}</td>
          <td>${escapeHtml(eq.equipment_type)}</td>
          <td class="font-mono text-sm">${escapeHtml(eq.device_id || '—')}</td>
          <td><span class="badge ${statusBadgeClass(adminStatus)}">${escapeHtml(adminStatus)}</span></td>
          <td><span class="badge ${statusBadgeClass(src)}">${escapeHtml(src)}</span></td>
          <td class="col-number">${eqLatest ? fmt(eqLatest.voltage_v, 2) : '—'}</td>
          <td class="col-number">${eqLatest ? fmt(eqLatest.current_a, 2) : '—'}</td>
          <td class="col-number">${eqLatest ? fmt(eqLatest.power_w, 2) : '—'}</td>
          <td class="col-number">${eqLatest ? (eqLatest.temperature_c === null || eqLatest.temperature_c === undefined ? 'N/A' : fmt(eqLatest.temperature_c, 1)) : '—'}</td>
          <td class="col-ts">${eqLatest ? formatTimestamp(eqLatest.timestamp) : '—'}</td>
        </tr>`;
      }).join('');
    }

    container.innerHTML = equipList.map((eq, idx) => {
      const health = healthResults[idx].status === 'fulfilled' ? healthResults[idx].value : null;
      const alerts = alertResults[idx].status === 'fulfilled' ? alertResults[idx].value : null;
      const isCurrentEq = (eq.equipment_id === EQUIPMENT_ID);
      const eqLatest = isCurrentEq ? latest : null;

      const adminStatus = (eq.status || 'ACTIVE').toUpperCase();
      const telemetryState = eqLatest
        ? (secondsSince(eqLatest.timestamp) < 20 ? 'LIVE' : 'STALE')
        : 'NO TELEMETRY';
      const src = eqLatest ? inferSource(eqLatest.device_id, eqLatest.source) : (AppMode.getMode() === 'REAL' ? 'ESP32' : 'SIMULATOR');

      return `
      <div class="card" style="margin-bottom:var(--space-4)">
        <div class="equipment-card-header">
          <div class="equipment-icon-wrap" aria-hidden="true">
            <svg width="24" height="24" viewBox="0 0 20 20" fill="currentColor"><path d="M13 7H7v6h6V7z"/><path fill-rule="evenodd" d="M7 2a1 1 0 012 0v1h2V2a1 1 0 112 0v1h2a2 2 0 012 2v2h1a1 1 0 110 2h-1v2h1a1 1 0 110 2h-1v2a2 2 0 01-2 2h-2v1a1 1 0 11-2 0v-1H9v1a1 1 0 11-2 0v-1H5a2 2 0 01-2-2v-2H2a1 1 0 110-2h1V9H2a1 1 0 110-2h1V5a2 2 0 012-2h2V2zM5 5h10v10H5V5z" clip-rule="evenodd"/></svg>
          </div>
          <div style="flex:1;min-width:0">
            <div class="equipment-id">${escapeHtml(eq.equipment_id)}</div>
            <div class="equipment-name">${escapeHtml(eq.name)}</div>
            <div style="display:flex;gap:var(--space-2);flex-wrap:wrap;align-items:center">
              <span class="badge ${statusBadgeClass(adminStatus)}" title="Administrative status">ADMIN: ${escapeHtml(adminStatus)}</span>
              <span class="badge ${telemetryState === 'LIVE' ? 'badge-normal' : (telemetryState === 'STALE' ? 'badge-warning' : 'badge-offline')}" title="Live telemetry freshness">TELEMETRY: ${escapeHtml(telemetryState)}</span>
              <span class="badge ${statusBadgeClass(src)}">${escapeHtml(src)}</span>
              ${health ? `<span class="badge ${statusBadgeClass(health.risk_level)}">${escapeHtml(health.risk_level)} RISK</span>` : ''}
              ${alerts && alerts.active_count > 0
                ? `<span class="badge badge-warning">${alerts.active_count} active alert${alerts.active_count !== 1 ? 's' : ''}</span>`
                : ''}
            </div>
          </div>
          <button type="button" class="btn btn-secondary btn-sm" data-edit-equipment="${escapeHtml(eq.equipment_id)}">Edit</button>
        </div>
        <div class="card-body-compact" style="padding:var(--space-4)">
          <div class="grid-2">
            <!-- Equipment info -->
            <div>
              <div class="card-title text-xs mb-4" style="margin-bottom:var(--space-3)">SPECIFICATIONS</div>
              <div class="metric-list">
                <div class="metric-row"><span class="metric-label">Type</span><span class="metric-value">${escapeHtml(eq.equipment_type)}</span></div>
                <div class="metric-row"><span class="metric-label">Rated Voltage</span><span class="metric-value">${fmt(eq.rated_voltage, 1)} V</span></div>
                ${eq.rated_current_a !== null && eq.rated_current_a !== undefined ? `<div class="metric-row"><span class="metric-label">Rated Current</span><span class="metric-value">${fmt(eq.rated_current_a, 2)} A</span></div>` : ''}
                ${eq.rated_power_w !== null && eq.rated_power_w !== undefined ? `<div class="metric-row"><span class="metric-label">Rated Power</span><span class="metric-value">${fmt(eq.rated_power_w, 1)} W</span></div>` : ''}
                ${eq.location ? `<div class="metric-row"><span class="metric-label">Location</span><span class="metric-value">${escapeHtml(eq.location)}</span></div>` : ''}
                <div class="metric-row"><span class="metric-label">Device ID</span><span class="metric-value font-mono text-sm">${escapeHtml(eq.device_id || '—')}</span></div>
                <div class="metric-row"><span class="metric-label">Registered</span><span class="metric-value text-sm">${formatTimestamp(eq.created_at)}</span></div>
              </div>
            </div>
            <!-- Latest readings -->
            <div>
              <div class="card-title text-xs mb-4" style="margin-bottom:var(--space-3)">LATEST READINGS</div>
              ${eqLatest ? `
              <div class="metric-list">
                <div class="metric-row"><span class="metric-label">Voltage</span><span class="metric-value">${fmt(eqLatest.voltage_v, 3)} V</span></div>
                <div class="metric-row"><span class="metric-label">Current</span><span class="metric-value">${fmt(eqLatest.current_a, 3)} A</span></div>
                <div class="metric-row"><span class="metric-label">Power</span><span class="metric-value">${fmt(eqLatest.power_w, 2)} W</span></div>
                <div class="metric-row"><span class="metric-label">Temperature</span><span class="metric-value">${fmt(eqLatest.temperature_c, 1)} °C</span></div>
                <div class="metric-row"><span class="metric-label">Energy (cum.)</span><span class="metric-value">${fmt(eqLatest.energy_wh, 4)} Wh</span></div>
                <div class="metric-row"><span class="metric-label">Last seen</span><span class="metric-value text-sm">${formatTimestamp(eqLatest.timestamp)}</span></div>
              </div>` : `<div class="state-empty" style="padding:var(--space-4)"><span class="text-muted text-sm">No telemetry received yet</span></div>`}
            </div>
          </div>

          ${health ? `
          <div style="margin-top:var(--space-4);padding-top:var(--space-4);border-top:1px solid var(--color-border-light)">
            <div class="card-title text-xs" style="margin-bottom:var(--space-3)">HEALTH ASSESSMENT — RULE-BASED PROTOTYPE</div>
            <div style="display:flex;align-items:center;gap:var(--space-4)">
              <div style="flex-shrink:0">
                <span class="health-score-display risk-${escapeHtml(health.risk_level)}" style="font-size:var(--font-size-xl)">
                  ${health.health_score !== null && health.health_score !== undefined ? fmt(health.health_score, 0) + '/100' : '—'}
                </span>
              </div>
              <div style="flex:1">
                <div class="health-bar-track">
                  <div class="health-bar-fill risk-${escapeHtml(health.risk_level)}"
                       style="width:${health.health_score !== null ? Math.max(0, Math.min(100, health.health_score)) : 0}%"></div>
                </div>
                ${health.risk_factors && health.risk_factors.length > 0
                  ? `<div class="text-xs text-muted mt-2">${health.risk_factors.slice(0, 2).map(f => escapeHtml(f)).join(' • ')}</div>`
                  : '<div class="text-xs text-muted mt-2">No risk factors identified</div>'}
              </div>
            </div>
          </div>` : ''}

          ${alerts && alerts.alerts && alerts.alerts.length > 0 ? `
          <div style="margin-top:var(--space-4);padding-top:var(--space-4);border-top:1px solid var(--color-border-light)">
            <div class="card-title text-xs" style="margin-bottom:var(--space-3)">RECENT ALERTS</div>
            ${alerts.alerts.slice(0, 3).map(a => `
              <div class="alert-compact">
                <div class="alert-severity-bar ${escapeHtml(a.severity)}"></div>
                <div class="alert-compact-text">
                  <div class="alert-compact-type">${escapeHtml(a.alert_type)} — <span class="badge ${statusBadgeClass(a.severity)}">${escapeHtml(a.severity)}</span></div>
                  <div class="alert-compact-msg">${escapeHtml(a.message)}</div>
                </div>
                <div class="alert-compact-ts">${formatTimestamp(a.timestamp)}</div>
              </div>`).join('')}
            <div style="padding:var(--space-2) 0">
              <a href="alerts.html" class="btn btn-secondary btn-sm">View all alerts →</a>
            </div>
          </div>` : ''}
        </div>
      </div>`;
    }).join('');

    container.querySelectorAll('[data-edit-equipment]').forEach(btn => {
      btn.addEventListener('click', () => {
        const eq = equipList.find(item => item.equipment_id === btn.dataset.editEquipment);
        if (eq) openEquipmentForm('edit', eq);
      });
    });

  } catch (err) {
    container.innerHTML = `<div class="state-error"><span>⚠ Failed to load equipment: ${escapeHtml(err.message)}</span></div>`;
  }
}

function showEquipmentFeedback(message, isError = false) {
  const el = document.getElementById('equipment-feedback');
  if (!el) return;
  el.style.display = 'block';
  el.className = isError ? 'state-error' : 'card';
  el.style.padding = 'var(--space-3) var(--space-4)';
  el.textContent = message;
}

function openEquipmentForm(mode, eq = null) {
  const card = document.getElementById('equipment-form-card');
  const title = document.getElementById('equipment-form-title');
  const modeEl = document.getElementById('eq-form-mode');
  const idInput = document.getElementById('eq-input-id');
  if (!card) return;

  modeEl.value = mode;
  card.style.display = 'block';

  if (mode === 'edit' && eq) {
    title.textContent = `Edit Equipment — ${eq.equipment_id}`;
    idInput.value = eq.equipment_id;
    idInput.disabled = true;
    document.getElementById('eq-input-name').value = eq.name || '';
    document.getElementById('eq-input-type').value = eq.equipment_type || 'DC_MOTOR';
    document.getElementById('eq-input-device').value = eq.device_id || '';
    document.getElementById('eq-input-status').value = (eq.status || 'ACTIVE').toUpperCase();
    document.getElementById('eq-input-location').value = eq.location || '';
    document.getElementById('eq-input-rated-v').value = eq.rated_voltage ?? 12.0;
    document.getElementById('eq-input-rated-a').value = eq.rated_current_a ?? '';
    document.getElementById('eq-input-rated-w').value = eq.rated_power_w ?? '';
    document.getElementById('eq-input-min-v').value = eq.min_voltage_v ?? '';
    document.getElementById('eq-input-max-v').value = eq.max_voltage_v ?? '';
    document.getElementById('eq-input-max-t').value = eq.max_temperature_c ?? '';
  } else {
    title.textContent = 'Register New DC Equipment';
    document.getElementById('equipment-form').reset();
    idInput.disabled = false;
    document.getElementById('eq-input-type').value = 'DC_MOTOR';
    document.getElementById('eq-input-rated-v').value = '12.0';
    document.getElementById('eq-input-status').value = 'ACTIVE';
  }
}

function _optNum(id) {
  const raw = document.getElementById(id).value.trim();
  return raw === '' ? null : Number(raw);
}

async function handleEquipmentSubmit(event) {
  event.preventDefault();
  const mode = document.getElementById('eq-form-mode').value;
  const equipmentId = document.getElementById('eq-input-id').value.trim();
  const minV = _optNum('eq-input-min-v');
  const maxV = _optNum('eq-input-max-v');

  if (minV !== null && maxV !== null && minV > maxV) {
    showEquipmentFeedback('Validation error: Min Voltage cannot exceed Max Voltage.', true);
    return;
  }

  const payload = {
    name: document.getElementById('eq-input-name').value.trim(),
    equipment_type: document.getElementById('eq-input-type').value.trim(),
    device_id: document.getElementById('eq-input-device').value.trim() || null,
    status: document.getElementById('eq-input-status').value,
    location: document.getElementById('eq-input-location').value.trim() || null,
    rated_voltage: Number(document.getElementById('eq-input-rated-v').value),
    rated_current_a: _optNum('eq-input-rated-a'),
    rated_power_w: _optNum('eq-input-rated-w'),
    min_voltage_v: minV,
    max_voltage_v: maxV,
    max_temperature_c: _optNum('eq-input-max-t'),
  };

  try {
    if (mode === 'edit') {
      await GridGuardAPI.updateEquipment(equipmentId, payload);
      showEquipmentFeedback(`Equipment '${equipmentId}' updated successfully.`);
    } else {
      payload.equipment_id = equipmentId;
      await GridGuardAPI.registerEquipment(payload);
      showEquipmentFeedback(`Equipment '${equipmentId}' registered successfully.`);
    }
    document.getElementById('equipment-form-card').style.display = 'none';
    await loadEquipmentPage();
  } catch (err) {
    showEquipmentFeedback(`Error: ${err.message}`, true);
  }
}

// WebSocket: update last-seen on new telemetry for active mode
GridGuardWS.on('telemetry', function (data) {
  if (data.source && data.source !== AppMode.getSource()) return;
  AppStatus.setLastUpdate(data.timestamp);
  AppStatus.setSource(inferSource(data.device_id, data.source));
  if (secondsSince(data.timestamp) < 20) AppStatus.setConnectionStatus('connected');
});
GridGuardWS.on('disconnected', () => AppStatus.setConnectionStatus('disconnected'));
GridGuardWS.on('stale', () => AppStatus.setConnectionStatus('stale'));

window.addEventListener('gridguard:modechange', () => {
  loadEquipmentPage();
});

document.addEventListener('DOMContentLoaded', () => {
  loadEquipmentPage();
  GridGuardWS.connect();

  const toggleBtn = document.getElementById('btn-toggle-register');
  if (toggleBtn) toggleBtn.addEventListener('click', () => openEquipmentForm('create'));

  const cancelBtn = document.getElementById('btn-cancel-form');
  if (cancelBtn) {
    cancelBtn.addEventListener('click', () => {
      document.getElementById('equipment-form-card').style.display = 'none';
    });
  }

  const form = document.getElementById('equipment-form');
  if (form) form.addEventListener('submit', handleEquipmentSubmit);
});
