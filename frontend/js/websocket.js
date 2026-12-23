/**
 * websocket.js — GridGuard AI WebSocket client
 *
 * Connects to ws://host:port/ws/telemetry
 * Implements bounded exponential backoff reconnection.
 * Prevents duplicate connections.
 * Exposes a simple subscribe/unsubscribe event model.
 *
 * Backend message formats (verified against websocket.py):
 *   { type: "connected",  message: "...", timestamp: "..." }
 *   { type: "pong",       timestamp: "..." }
 *   { type: "telemetry",  timestamp: "...", data: { id, equipment_id, timestamp,
 *       voltage_v, current_a, power_w, temperature_c, energy_wh, status, alerts } }
 */

'use strict';

(function () {

  const WS_PATH    = '/ws/telemetry';
  const PING_MS    = 25000;   // send ping every 25s
  const MAX_BACKOFF= 30000;   // max reconnect delay 30s
  const STALE_MS   = 20000;   // mark data stale after 20s without a message

  let _ws          = null;
  let _reconnectTimer = null;
  let _pingTimer   = null;
  let _staleTimer  = null;
  let _attempt     = 0;
  let _running     = false;   // whether we WANT to be connected
  let _url         = null;
  let _sourceFilter = (window.AppMode ? window.AppMode.getSource() : null);

  // Event listeners: type → Set<Function>
  const _listeners = {
    telemetry:    new Set(),
    alert_event:  new Set(),
    connected:    new Set(),
    disconnected: new Set(),
    stale:        new Set(),
    fresh:        new Set(),
  };

  // ---------------------------------------------------------------------------
  // Public API
  // ---------------------------------------------------------------------------

  function connect() {
    _running = true;
    if (window.AppMode) _sourceFilter = AppMode.getSource();
    _doConnect();
  }

  function disconnect() {
    _running = false;
    _clearTimers();
    if (_ws) {
      _ws.onclose = null; // prevent reconnect on intentional close
      _ws.close();
      _ws = null;
    }
    _emit('disconnected', { reason: 'manual' });
  }

  function on(event, fn) {
    if (_listeners[event]) _listeners[event].add(fn);
  }

  function off(event, fn) {
    if (_listeners[event]) _listeners[event].delete(fn);
  }

  function isConnected() {
    return _ws !== null && _ws.readyState === WebSocket.OPEN;
  }

  function setSourceFilter(src) {
    _sourceFilter = src || null;
    if (isConnected()) {
      try {
        _ws.send(JSON.stringify({ type: 'subscribe', source: _sourceFilter }));
      } catch (_) { /* ignore */ }
    }
  }

  // ---------------------------------------------------------------------------
  // Internal
  // ---------------------------------------------------------------------------

  function _buildWsUrl() {
    const base = (window.GridGuardAPI ? window.GridGuardAPI.getBaseUrl() : 'http://localhost:8000');
    // Use wss:// when the backend is served over https://
    const wsProto = base.startsWith('https://') ? 'wss://' : 'ws://';
    const host = base.replace(/^https?:\/\//, '');
    const qs = _sourceFilter ? `?source=${encodeURIComponent(_sourceFilter)}` : '';
    return `${wsProto}${host}${WS_PATH}${qs}`;
  }

  function _doConnect() {
    if (!_running) return;
    if (_ws && _ws.readyState <= WebSocket.OPEN) return; // already connecting/open

    _clearTimers();

    try {
      _url = _buildWsUrl();
      _ws = new WebSocket(_url);
    } catch (e) {
      _scheduleReconnect();
      return;
    }

    _ws.onopen = function () {
      if (_url !== _buildWsUrl()) setSourceFilter(_sourceFilter);
      _attempt = 0;
      _emit('connected', {});
      _startPing();
      _resetStaleTimer();
    };

    _ws.onmessage = function (event) {
      let msg;
      try {
        msg = JSON.parse(event.data);
      } catch (_) {
        return; // ignore malformed messages
      }
      if (msg.type === 'telemetry') {
        if (_sourceFilter && msg.data && msg.data.source && msg.data.source !== _sourceFilter) {
          return; // enforce strict mode isolation
        }
        _resetStaleTimer();
        _emit('telemetry', msg.data);
        _emit('fresh', {});
      } else if (msg.type === 'alert_event') {
        _emit('alert_event', msg);
      } else if (msg.type === 'telemetry_status' && msg.is_stale) {
        _emit('stale', msg);
      } else if (msg.type === 'heartbeat' && msg.telemetry_status && msg.telemetry_status.is_stale) {
        _emit('stale', msg.telemetry_status);
      }
      // pong and connected messages do not reset the telemetry staleness timer
    };

    _ws.onerror = function () {
      // onerror is always followed by onclose — handle reconnect there
    };

    _ws.onclose = function (ev) {
      _ws = null;
      _clearTimers();
      _emit('disconnected', { code: ev.code, reason: ev.reason });
      if (_running) {
        _scheduleReconnect();
      }
    };
  }

  function _scheduleReconnect() {
    if (!_running) return;
    // Bounded exponential backoff: 1s, 2s, 4s, 8s, 16s, 30s, 30s, …
    const delay = Math.min(1000 * Math.pow(2, _attempt), MAX_BACKOFF);
    _attempt++;
    _reconnectTimer = setTimeout(_doConnect, delay);
  }

  function _startPing() {
    _clearPing();
    _pingTimer = setInterval(() => {
      if (isConnected()) {
        _ws.send(JSON.stringify({ type: 'ping' }));
      }
    }, PING_MS);
  }

  function _resetStaleTimer() {
    if (_staleTimer) clearTimeout(_staleTimer);
    _staleTimer = setTimeout(() => {
      _emit('stale', {});
    }, STALE_MS);
  }

  function _clearTimers() {
    _clearPing();
    if (_reconnectTimer) { clearTimeout(_reconnectTimer); _reconnectTimer = null; }
    if (_staleTimer)     { clearTimeout(_staleTimer);     _staleTimer = null; }
  }

  function _clearPing() {
    if (_pingTimer) { clearInterval(_pingTimer); _pingTimer = null; }
  }

  function _emit(event, data) {
    if (!_listeners[event]) return;
    for (const fn of _listeners[event]) {
      try { fn(data); } catch (_) { /* don't let one listener break others */ }
    }
  }

  // Stop when page is unloaded
  window.addEventListener('beforeunload', disconnect);

  // ---------------------------------------------------------------------------
  // Export
  // ---------------------------------------------------------------------------
  window.GridGuardWS = { connect, disconnect, on, off, isConnected, setSourceFilter };

})();
