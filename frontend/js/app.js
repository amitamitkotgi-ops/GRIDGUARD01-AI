/**
 * app.js — GridGuard AI application shell
 *
 * Handles:
 *  - Sidebar navigation and mobile toggle
 *  - Active page highlighting
 *  - Header connection/source status updates
 *  - Stale-data banner
 *  - Shared DOM helpers used by all pages
 */

'use strict';

// ---------------------------------------------------------------------------
// Navigation
// ---------------------------------------------------------------------------
(function initNav() {
  const toggle = document.getElementById('nav-toggle');
  const sidebar = document.getElementById('app-sidebar');
  const overlay = document.getElementById('sidebar-overlay');

  if (!sidebar) return;

  function openSidebar() {
    sidebar.classList.add('open');
    if (overlay) overlay.classList.add('visible');
    if (toggle) toggle.setAttribute('aria-expanded', 'true');
  }
  function closeSidebar() {
    sidebar.classList.remove('open');
    if (overlay) overlay.classList.remove('visible');
    if (toggle) toggle.setAttribute('aria-expanded', 'false');
  }

  if (toggle) toggle.addEventListener('click', () => {
    sidebar.classList.contains('open') ? closeSidebar() : openSidebar();
  });

  if (overlay) overlay.addEventListener('click', closeSidebar);

  // Highlight active nav link based on current page
  const currentPage = window.location.pathname.split('/').pop() || 'index.html';
  document.querySelectorAll('.nav-link').forEach(link => {
    const href = link.getAttribute('href') || '';
    const linkPage = href.split('/').pop();
    if (linkPage === currentPage || (currentPage === '' && linkPage === 'index.html')) {
      link.classList.add('active');
      link.setAttribute('aria-current', 'page');
    }
  });

  // Close sidebar when nav link is clicked on mobile
  document.querySelectorAll('.nav-link').forEach(link => {
    link.addEventListener('click', closeSidebar);
  });
})();

// ---------------------------------------------------------------------------
// Global Operating Mode (DEMO = simulator only | REAL = hardware only)
// ---------------------------------------------------------------------------
const AppMode = (function () {
  const MODE_KEY = 'gridguard_mode';

  function getMode() {
    const saved = (localStorage.getItem(MODE_KEY) || 'DEMO').toUpperCase();
    return saved === 'REAL' ? 'REAL' : 'DEMO';
  }

  function getSource() {
    return getMode() === 'REAL' ? 'hardware' : 'simulator';
  }

  function getLabel() {
    return getMode() === 'REAL' ? 'REAL HARDWARE MODE' : 'DEMO MODE';
  }

  function _renderHeaderSelector() {
    const row = document.querySelector('.header-status-row');
    if (!row) return;

    let wrap = document.getElementById('global-mode-selector');
    if (!wrap) {
      wrap = document.createElement('div');
      wrap.id = 'global-mode-selector';
      wrap.className = 'mode-selector';
      wrap.setAttribute('role', 'group');
      wrap.setAttribute('aria-label', 'Operating mode');
      wrap.innerHTML = `
        <button type="button" class="mode-btn" id="btn-mode-demo" data-mode="DEMO">DEMO MODE</button>
        <button type="button" class="mode-btn" id="btn-mode-real" data-mode="REAL">REAL HARDWARE</button>
      `;
      row.insertBefore(wrap, row.firstChild);

      wrap.querySelectorAll('.mode-btn').forEach(btn => {
        btn.addEventListener('click', () => setMode(btn.dataset.mode));
      });
    }

    const mode = getMode();
    const demoBtn = document.getElementById('btn-mode-demo');
    const realBtn = document.getElementById('btn-mode-real');
    if (demoBtn) demoBtn.className = 'mode-btn' + (mode === 'DEMO' ? ' active-demo' : '');
    if (realBtn) realBtn.className = 'mode-btn' + (mode === 'REAL' ? ' active-real' : '');
  }

  function setMode(targetMode) {
    const next = targetMode === 'REAL' ? 'REAL' : 'DEMO';
    const current = getMode();
    if (next === current) return;

    const label = next === 'REAL'
      ? 'REAL HARDWARE MODE (ESP32 telemetry only, simulator controls hidden)'
      : 'DEMO MODE (simulator telemetry only)';
    if (!window.confirm(`Switch to ${label}?`)) {
      return;
    }

    localStorage.setItem(MODE_KEY, next);
    _renderHeaderSelector();
    if (window.GridGuardWS && typeof window.GridGuardWS.setSourceFilter === 'function') {
      window.GridGuardWS.setSourceFilter(getSource());
    }
    window.dispatchEvent(new CustomEvent('gridguard:modechange', {
      detail: { mode: next, source: getSource() },
    }));
  }

  document.addEventListener('DOMContentLoaded', _renderHeaderSelector);
  _renderHeaderSelector();

  return { getMode, getSource, getLabel, setMode };
})();
window.AppMode = AppMode;

// ---------------------------------------------------------------------------
// Header status management
// ---------------------------------------------------------------------------
const AppStatus = (function () {

  const elConn   = document.getElementById('header-conn-status');
  const elSource = document.getElementById('header-source');
  const elLast   = document.getElementById('header-last-update');
  const staleBar = document.getElementById('stale-bar');

  function setConnectionStatus(status) {
    // status: 'connected' | 'disconnected' | 'stale' | 'waiting'
    if (!elConn) return;
    const labels = {
      connected:    '● CONNECTED',
      disconnected: '○ DISCONNECTED',
      stale:        '◐ STALE',
      waiting:      '◌ WAITING FOR FIRST DATA',
    };
    const classes = {
      connected:    'connected',
      disconnected: 'disconnected',
      stale:        'stale',
      waiting:      'disconnected',
    };
    elConn.textContent = labels[status] || labels.disconnected;
    elConn.className = 'header-status-item ' + (classes[status] || 'disconnected');
    if (status === 'stale' && staleBar) {
      staleBar.classList.add('visible');
    } else if (staleBar) {
      staleBar.classList.remove('visible');
    }
  }

  function setSource(source) {
    // source: 'SIMULATOR' | 'ESP32' | 'UNKNOWN'
    if (!elSource) return;
    elSource.textContent = source;
    elSource.className = 'badge ' + (source === 'SIMULATOR' ? 'badge-sim' : (source === 'ESP32' ? 'badge-info' : 'badge-offline'));
  }

  function setLastUpdate(isoString) {
    if (!elLast) return;
    if (!isoString) { elLast.textContent = 'No data yet'; return; }
    elLast.textContent = formatTimestamp(isoString);
  }

  return { setConnectionStatus, setSource, setLastUpdate };
})();

// ---------------------------------------------------------------------------
// DOM utility helpers
// ---------------------------------------------------------------------------

/**
 * Safely set text content of an element, escaping HTML.
 * @param {string} id
 * @param {string|number|null} value
 * @param {string} [fallback]
 */
function setText(id, value, fallback = '—') {
  const el = document.getElementById(id);
  if (!el) return;
  el.textContent = (value !== null && value !== undefined && value !== '') ? String(value) : fallback;
}

/**
 * Format a float value to fixed decimal places.
 * Returns '—' if value is null/undefined.
 */
function fmt(value, decimals = 2) {
  if (value === null || value === undefined) return '—';
  return Number(value).toFixed(decimals);
}

/**
 * Format a datetime ISO string to a local readable string.
 */
function formatTimestamp(isoString) {
  if (!isoString) return '—';
  try {
    const d = new Date(isoString);
    if (isNaN(d.getTime())) return isoString;
    return d.toLocaleString(undefined, {
      month: 'short', day: 'numeric',
      hour: '2-digit', minute: '2-digit', second: '2-digit',
    });
  } catch (_) { return isoString; }
}

/**
 * Format a datetime ISO string as HH:MM:SS (for chart axes).
 */
function formatTime(isoString) {
  if (!isoString) return '';
  try {
    const d = new Date(isoString);
    if (isNaN(d.getTime())) return '';
    return d.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit', second: '2-digit' });
  } catch (_) { return ''; }
}

/**
 * Returns seconds elapsed since an ISO timestamp.
 */
function secondsSince(isoString) {
  if (!isoString) return Infinity;
  try {
    return (Date.now() - new Date(isoString).getTime()) / 1000;
  } catch (_) { return Infinity; }
}

/**
 * Determine operating status badge class from status string.
 * Maps backend status values to design-system classes.
 */
function statusBadgeClass(status) {
  if (!status) return 'badge-offline';
  const s = status.toUpperCase();
  if (s === 'NORMAL' || s === 'ACTIVE' || s === 'OK') return 'badge-normal';
  if (s === 'WARNING' || s === 'WARN') return 'badge-warning';
  if (s === 'CRITICAL' || s === 'ERROR' || s === 'ALARM') return 'badge-critical';
  if (s === 'SIMULATOR' || s === 'SIM') return 'badge-sim';
  return 'badge-offline';
}

// ---------------------------------------------------------------------------
// Global Toast Notifications
// ---------------------------------------------------------------------------
window.GridGuardToast = (function () {
  function show(message, type = 'info', durationMs = 3200) {
    if (typeof document === 'undefined') return;
    let container = document.getElementById('gridguard-toast-container');
    if (!container) {
      container = document.createElement('div');
      container.id = 'gridguard-toast-container';
      container.className = 'toast-container';
      container.setAttribute('aria-live', 'polite');
      document.body.appendChild(container);
    }
    const item = document.createElement('div');
    item.className = `toast-item ${type}`;
    const span = document.createElement('span');
    span.textContent = String(message);
    item.appendChild(span);
    container.appendChild(item);
    setTimeout(() => {
      item.remove();
    }, durationMs);
  }
  return { show };
})();

/**
 * Infer data source from device_id string.
 * Returns 'SIMULATOR', 'ESP32', or 'UNKNOWN'.
 */
function inferSource(deviceId, explicitSource) {
  if (explicitSource === 'hardware') return 'ESP32';
  if (explicitSource === 'simulator') return 'SIMULATOR';
  if (!deviceId) return 'UNKNOWN';
  const d = deviceId.toLowerCase();
  if (d.includes('sim') || d.includes('simulator')) return 'SIMULATOR';
  if (d.includes('esp32') || d.includes('esp_')) return 'ESP32';
  return 'SIMULATOR';
}

/**
 * Escape text for safe insertion into the DOM.
 */
function escapeHtml(text) {
  const d = document.createElement('div');
  d.appendChild(document.createTextNode(String(text || '')));
  return d.innerHTML;
}

/**
 * Show a loading skeleton in a container.
 */
function showLoading(containerId, message = 'Loading…') {
  const el = document.getElementById(containerId);
  if (!el) return;
  el.innerHTML = `<div class="state-loading"><div class="spinner"></div><span>${escapeHtml(message)}</span></div>`;
}

/**
 * Show an empty state in a container.
 */
function showEmpty(containerId, message = 'No data available.') {
  const el = document.getElementById(containerId);
  if (!el) return;
  el.innerHTML = `<div class="state-empty"><span>${escapeHtml(message)}</span></div>`;
}

/**
 * Show an error state in a container.
 */
function showError(containerId, message = 'Failed to load data.') {
  const el = document.getElementById(containerId);
  if (!el) return;
  el.innerHTML = `<div class="state-error"><span>⚠ ${escapeHtml(message)}</span></div>`;
}

// ---------------------------------------------------------------------------
// Export shared globals
// ---------------------------------------------------------------------------
window.AppStatus  = AppStatus;
window.fmt        = fmt;
window.setText    = setText;
window.formatTimestamp = formatTimestamp;
window.formatTime = formatTime;
window.secondsSince = secondsSince;
window.statusBadgeClass = statusBadgeClass;
window.inferSource = inferSource;
window.escapeHtml = escapeHtml;
window.showLoading = showLoading;
window.showEmpty   = showEmpty;
window.showError   = showError;
