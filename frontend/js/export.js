/**
 * export.js — CSV export for telemetry history
 *
 * Uses actual telemetry data from the API.
 * No fabricated values. Handles empty datasets, proper CSV escaping.
 */
'use strict';

(function () {

  /**
   * Escape a value for CSV: wrap in quotes if it contains comma, quote, or newline.
   * Double internal quotes.
   */
  function csvEscape(value) {
    const s = String(value === null || value === undefined ? '' : value);
    if (s.includes(',') || s.includes('"') || s.includes('\n') || s.includes('\r')) {
      return '"' + s.replace(/"/g, '""') + '"';
    }
    return s;
  }

  /**
   * Build a CSV string from an array of telemetry rows.
   * @param {Array} rows - TelemetryResponse objects
   * @returns {string} CSV content
   */
  function buildCsv(rows) {
    const headers = [
      'timestamp',
      'equipment_id',
      'device_id',
      'source',
      'voltage_v',
      'current_a',
      'power_w',
      'temperature_c',
      'energy_wh',
      'status',
      'received_at',
    ];

    const lines = [headers.join(',')];

    for (const row of rows) {
      lines.push([
        csvEscape(row.timestamp),
        csvEscape(row.equipment_id),
        csvEscape(row.device_id),
        csvEscape(row.source),
        csvEscape(row.voltage_v),
        csvEscape(row.current_a),
        csvEscape(row.power_w),
        csvEscape(row.temperature_c),
        csvEscape(row.energy_wh),
        csvEscape(row.status),
        csvEscape(row.received_at),
      ].join(','));
    }

    return lines.join('\r\n');
  }

  /**
   * Download a CSV file in the browser.
   * @param {string} content - CSV string
   * @param {string} filename
   */
  function downloadCsv(content, filename) {
    const blob = new Blob([content], { type: 'text/csv;charset=utf-8;' });
    const url  = URL.createObjectURL(blob);
    const a    = document.createElement('a');
    a.href     = url;
    a.download = filename;
    a.style.display = 'none';
    document.body.appendChild(a);
    a.click();
    setTimeout(() => {
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
    }, 100);
  }

  /**
   * Build a sensible filename with equipment ID and date range.
   * @param {string} equipmentId
   * @param {Array} rows
   */
  function buildFilename(equipmentId, rows, source = null) {
    const srcTag = source ? `_${source}` : '';
    if (!rows || rows.length === 0) return `gridguard_${equipmentId}${srcTag}_telemetry.csv`;
    // rows from API are newest-first; last row is oldest
    const newest = rows[0].timestamp;
    const oldest = rows[rows.length - 1].timestamp;
    const fmt2 = (iso) => {
      try {
        const d = new Date(iso);
        return d.toISOString().replace(/[T:]/g, '-').replace(/\..+$/, '').replace(/-/g, '').slice(0, 15);
      } catch (_) { return 'unknown'; }
    };
    return `gridguard_${equipmentId}${srcTag}_telemetry_${fmt2(oldest)}_to_${fmt2(newest)}.csv`;
  }

  /**
   * Export telemetry rows to CSV. Called from analytics page or dashboard.
   * @param {Array} rows
   * @param {string} [equipmentId]
   * @param {string|null} [source]
   */
  function exportTelemetry(rows, equipmentId = 'MOTOR_001', source = null) {
    const activeSrc = source || (window.AppMode ? window.AppMode.getSource() : null);
    const filtered = activeSrc ? (rows || []).filter(r => r.source === activeSrc) : (rows || []);
    if (filtered.length === 0) {
      alert('No telemetry data to export for the active mode.');
      return;
    }
    const csv      = buildCsv(filtered);
    const filename = buildFilename(equipmentId, filtered, activeSrc);
    downloadCsv(csv, filename);
  }

  /**
   * Fetch history then export — for use from pages that don't pre-load history.
   * @param {string} equipmentId
   * @param {number} [limit]
   * @param {string|null} [source]
   */
  async function fetchAndExport(equipmentId = 'MOTOR_001', limit = 500, source = null) {
    try {
      const activeSrc = source || (window.AppMode ? window.AppMode.getSource() : null);
      const rows = await GridGuardAPI.telemetryHistory({
        equipment_id: equipmentId,
        source: activeSrc,
        limit,
      });
      exportTelemetry(rows, equipmentId, activeSrc);
    } catch (err) {
      alert('Export failed: ' + err.message);
    }
  }

  window.GridGuardExport = { exportTelemetry, fetchAndExport };

})();
