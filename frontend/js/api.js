/**
 * api.js — GridGuard AI REST API client
 *
 * Single reusable fetch wrapper for all backend endpoints.
 * Configured from window.GRIDGUARD_CONFIG (set in each HTML page).
 *
 * No fake responses. If the backend is unavailable, errors propagate.
 */

'use strict';

// Default backend URL — overridden by config
const _DEFAULT_BASE = 'http://localhost:8000';

/** Return the configured backend base URL, stripped of trailing slash. */
function getBaseUrl() {
  const saved = localStorage.getItem('gridguard_backend_url');
  if (saved) return saved.replace(/\/+$/, '');
  if (window.location && window.location.protocol && window.location.protocol.startsWith('http')) {
    return window.location.origin.replace(/\/+$/, '');
  }
  const cfg = (window.GRIDGUARD_CONFIG || {});
  const url = cfg.backendUrl || _DEFAULT_BASE;
  return url.replace(/\/+$/, '');
}

/**
 * Core fetch wrapper.
 *
 * @param {string} path      - API path, e.g. "/api/health"
 * @param {object} options   - Standard fetch options (optional)
 * @param {number} timeoutMs - Request timeout in ms (default 10000)
 * @returns {Promise<any>}   - Parsed JSON response body
 * @throws {ApiError}        - On HTTP error or network failure
 */
async function apiFetch(path, options = {}, timeoutMs = 10000) {
  const url = getBaseUrl() + path;

  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);

  try {
    const response = await fetch(url, {
      ...options,
      signal: controller.signal,
      headers: {
        'Accept': 'application/json',
        'Content-Type': 'application/json',
        ...(options.headers || {}),
      },
    });

    clearTimeout(timer);

    if (response.status === 401 && new URL(url).origin === location.origin) {
      location.reload();
    }
    if (!response.ok) {
      let detail = `HTTP ${response.status}`;
      try {
        const errBody = await response.json();
        detail = errBody.detail || detail;
      } catch (_) { /* ignore parse error */ }
      throw new ApiError(detail, response.status);
    }

    return await response.json();
  } catch (err) {
    clearTimeout(timer);
    if (err instanceof ApiError) throw err;
    if (err.name === 'AbortError') {
      throw new ApiError('Request timed out. Is the backend running?', 0);
    }
    throw new ApiError(err.message || 'Network error', 0);
  }
}

/** Typed error from an API call. */
class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

// ---------------------------------------------------------------------------
// Named endpoint functions
// Each function calls apiFetch with the verified endpoint + query params.
// ---------------------------------------------------------------------------

/** GET /api/health */
async function apiHealth() {
  return apiFetch('/api/health');
}

/**
 * GET /api/telemetry/latest
 * @param {string} [equipmentId]
 */
async function apiTelemetryLatest(equipmentId, source) {
  const qs = buildQS({ equipment_id: equipmentId, source });
  return apiFetch(`/api/telemetry/latest${qs}`);
}

/**
 * GET /api/telemetry
 * @param {object} params - { equipment_id, limit, start_time, end_time }
 */
async function apiTelemetryHistory(params = {}) {
  const qs = buildQS(params);
  return apiFetch(`/api/telemetry${qs}`);
}

/**
 * GET /api/equipment
 */
async function apiEquipmentList() {
  return apiFetch('/api/equipment');
}

/**
 * GET /api/equipment/{id}
 * @param {string} equipmentId
 */
async function apiEquipmentById(equipmentId) {
  return apiFetch(`/api/equipment/${encodeURIComponent(equipmentId)}`);
}

/**
 * POST /api/v1/equipment
 * @param {object} payload
 */
async function apiRegisterEquipment(payload) {
  return apiFetch('/api/v1/equipment', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

/**
 * PATCH /api/v1/equipment/{equipment_id}
 * @param {string} equipmentId
 * @param {object} payload
 */
async function apiUpdateEquipment(equipmentId, payload) {
  return apiFetch(`/api/v1/equipment/${encodeURIComponent(equipmentId)}`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  });
}

/**
 * GET /api/alerts
 * @param {object} params - { equipment_id, severity, status, active_only, limit }
 */
async function apiAlerts(params = {}) {
  const qs = buildQS(params);
  return apiFetch(`/api/alerts${qs}`);
}

/**
 * PATCH /api/v1/alerts/{alert_id}/acknowledge
 * @param {string} alertId
 */
async function apiAcknowledgeAlert(alertId) {
  return apiFetch(`/api/v1/alerts/${encodeURIComponent(alertId)}/acknowledge`, {
    method: 'PATCH',
  });
}

/**
 * PATCH /api/v1/alerts/{alert_id}/resolve
 * @param {string} alertId
 */
async function apiResolveAlert(alertId) {
  return apiFetch(`/api/v1/alerts/${encodeURIComponent(alertId)}/resolve`, {
    method: 'PATCH',
  });
}

/**
 * GET /api/analytics/summary
 * @param {string} [equipmentId]
 */
async function apiAnalyticsSummary(equipmentId = 'MOTOR_001', source) {
  const qs = buildQS({ equipment_id: equipmentId, source });
  return apiFetch(`/api/analytics/summary${qs}`);
}

/**
 * GET /api/analytics/energy
 * @param {string} [equipmentId]
 * @param {string} [source]
 */
async function apiAnalyticsEnergy(equipmentId = 'MOTOR_001', source) {
  const qs = buildQS({ equipment_id: equipmentId, source });
  return apiFetch(`/api/analytics/energy${qs}`);
}

/**
 * GET /api/analytics/health
 * @param {string} [equipmentId]
 * @param {string} [source]
 */
async function apiAnalyticsHealth(equipmentId = 'MOTOR_001', source) {
  const qs = buildQS({ equipment_id: equipmentId, source });
  return apiFetch(`/api/analytics/health${qs}`);
}

/**
 * GET /api/forecast
 * @param {string} [equipmentId]
 * @param {string} [source]
 */
async function apiForecast(equipmentId = 'MOTOR_001', source) {
  const qs = buildQS({ equipment_id: equipmentId, source });
  return apiFetch(`/api/forecast${qs}`);
}

/** Simulator Control APIs */
async function apiSimulatorStatus() {
  return apiFetch('/api/v1/simulator/status');
}
async function apiSimulatorStart(payload) {
  return apiFetch('/api/v1/simulator/start', {
    method: 'POST',
    body: JSON.stringify(payload || {}),
  });
}
async function apiSimulatorStop() {
  return apiFetch('/api/v1/simulator/stop', { method: 'POST' });
}
async function apiSimulatorReset() {
  return apiFetch('/api/v1/simulator/reset', { method: 'POST' });
}
async function apiSimulatorConfig(payload) {
  return apiFetch('/api/v1/simulator/config', {
    method: 'PUT',
    body: JSON.stringify(payload),
  });
}

/**
 * GET /api/anomalies
 * @param {object} params - { equipment_id, limit }
 */
async function apiAnomalies(params = {}) {
  const qs = buildQS(params);
  return apiFetch(`/api/anomalies${qs}`);
}

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

/** Build a URL query string from a plain object, omitting null/undefined. */
function buildQS(params) {
  const pairs = [];
  for (const [k, v] of Object.entries(params)) {
    if (v !== null && v !== undefined && v !== '') {
      pairs.push(`${encodeURIComponent(k)}=${encodeURIComponent(v)}`);
    }
  }
  return pairs.length ? '?' + pairs.join('&') : '';
}

// ---------------------------------------------------------------------------
// Exports (global, since no module bundler)
// ---------------------------------------------------------------------------
window.GridGuardAPI = {
  ApiError,
  getBaseUrl,
  health:           apiHealth,
  telemetryLatest:  apiTelemetryLatest,
  telemetryHistory: apiTelemetryHistory,
  equipmentList:     apiEquipmentList,
  equipmentById:     apiEquipmentById,
  registerEquipment: apiRegisterEquipment,
  updateEquipment:   apiUpdateEquipment,
  alerts:           apiAlerts,
  acknowledgeAlert: apiAcknowledgeAlert,
  resolveAlert:     apiResolveAlert,
  analyticsSummary: apiAnalyticsSummary,
  analyticsEnergy:  apiAnalyticsEnergy,
  analyticsHealth:  apiAnalyticsHealth,
  forecast:         apiForecast,
  anomalies:        apiAnomalies,
  simulatorStatus:  apiSimulatorStatus,
  simulatorStart:   apiSimulatorStart,
  simulatorStop:    apiSimulatorStop,
  simulatorReset:   apiSimulatorReset,
  simulatorConfig:  apiSimulatorConfig,
};
