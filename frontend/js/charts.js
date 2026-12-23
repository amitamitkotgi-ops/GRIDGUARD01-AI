/**
 * charts.js — GridGuard AI lightweight canvas chart library
 *
 * Provides simple, dependency-free time-series line charts and bar charts
 * using HTML Canvas. No external chart library required.
 *
 * API:
 *   const chart = new LineChart(canvasId, options);
 *   chart.update(labels, datasets);  // redraw
 *   chart.clear();
 *   chart.resize();                  // call on container resize
 *
 * For rolling real-time charts, use RollingChart.
 */

'use strict';

// Internal number formatter for chart axis labels.
// Uses the global fmt() from app.js if available, otherwise formats inline.
function _fmtAxis(value, decimals) {
  if (value === null || value === undefined) return '';
  if (typeof fmt === 'function') return fmt(value, decimals);
  return Number(value).toFixed(decimals !== undefined ? decimals : 2);
}

// ---------------------------------------------------------------------------
// Theme-aware color helper
// ---------------------------------------------------------------------------
// Series colors stay constant (they must be readable in both themes).
// Grid, axis, and bg colors come from CSS custom properties so they
// update automatically when data-theme changes on <html>.

function _cssVar(name, fallback) {
  if (typeof getComputedStyle === 'undefined') return fallback;
  const val = getComputedStyle(document.documentElement)
                .getPropertyValue(name).trim();
  return val || fallback;
}

/** Return the current theme-aware chart palette. Called each time we draw. */
function _getChartPalette() {
  return {
    bg:   _cssVar('--chart-bg',   '#ffffff'),
    grid: _cssVar('--chart-grid', '#e4e7ed'),
    axis: _cssVar('--chart-axis', '#8492a6'),
  };
}

// Series colors — intentionally fixed, not theme-dependent.
// These are chosen to be readable on both light and dark backgrounds.
const CHART_COLORS = {
  power:       '#3b82f6',   // blue
  voltage:     '#10b981',   // emerald
  current:     '#f59e0b',   // amber
  temperature: '#ef4444',   // red
  energy:      '#8b5cf6',   // violet
  default:     '#64748b',   // slate
};

// ---------------------------------------------------------------------------
// Registry for theme-change redraws
// ---------------------------------------------------------------------------
const _allCharts = new Set();  // holds all active chart instances

window.GridGuardCharts = {
  /** Called by theme.js when the theme changes. */
  onThemeChange: function () {
    for (const chart of _allCharts) {
      if (chart._labels && chart._labels.length > 0) {
        chart._draw();
      }
    }
  }
};

// ---------------------------------------------------------------------------
// Base chart helpers
// ---------------------------------------------------------------------------

function getPixelRatio(ctx) {
  return window.devicePixelRatio || 1;
}

function setupCanvas(canvas) {
  const ratio = getPixelRatio();
  const rect   = canvas.getBoundingClientRect();
  canvas.width  = rect.width  * ratio;
  canvas.height = rect.height * ratio;
  canvas.getContext('2d').setTransform(ratio, 0, 0, ratio, 0, 0);
  return { w: rect.width, h: rect.height };
}

function niceStep(range, targetTicks) {
  if (range === 0) return 1;
  const roughStep = range / targetTicks;
  const magnitude = Math.pow(10, Math.floor(Math.log10(roughStep)));
  const steps = [1, 2, 2.5, 5, 10];
  for (const s of steps) {
    if (s * magnitude >= roughStep) return s * magnitude;
  }
  return 10 * magnitude;
}

// ---------------------------------------------------------------------------
// LineChart — general-purpose multi-series time-series chart
// ---------------------------------------------------------------------------
class LineChart {
  /**
   * @param {string} canvasId  - ID of the <canvas> element
   * @param {object} options
   *   paddingTop, paddingRight, paddingBottom, paddingLeft
   *   yLabel       - Y-axis unit label
   *   colors       - array of stroke colors per dataset
   *   lineWidth    - stroke width (default 2)
   *   yMin, yMax   - optional fixed axis bounds
   *   showDots     - show point dots (default false for performance)
   *   gridLines    - show grid (default true)
   */
  constructor(canvasId, options = {}) {
    this.canvas = document.getElementById(canvasId);
    if (!this.canvas) return;
    this.ctx    = this.canvas.getContext('2d');
    this.opts   = Object.assign({
      paddingTop:    28,
      paddingRight:  12,
      paddingBottom: 36,
      paddingLeft:   54,
      yLabel:        '',
      colors:        [CHART_COLORS.power, CHART_COLORS.voltage, CHART_COLORS.temperature],
      lineWidth:     2,
      showDots:      false,
      gridLines:     true,
      yMin:          undefined,
      yMax:          undefined,
    }, options);
    this._labels   = [];
    this._datasets = [];

    // Register for theme-change redraws
    _allCharts.add(this);

    // Resize observer
    if (typeof ResizeObserver !== 'undefined') {
      this._ro = new ResizeObserver(() => this.resize());
      this._ro.observe(this.canvas.parentElement || this.canvas);
    }

    // Interactive hover tooltip
    this._bindTooltip();
  }

  _bindTooltip() {
    if (!this.canvas || typeof document === 'undefined') return;
    let tip = document.getElementById('gridguard-chart-tooltip');
    if (!tip) {
      tip = document.createElement('div');
      tip.id = 'gridguard-chart-tooltip';
      tip.className = 'chart-tooltip';
      document.body.appendChild(tip);
    }

    this.canvas.addEventListener('mousemove', (ev) => {
      if (!this._labels || this._labels.length === 0 || !this._datasets || this._datasets.length === 0) {
        tip.style.display = 'none';
        return;
      }
      const rect = this.canvas.getBoundingClientRect();
      const o = this.opts;
      const plotW = rect.width - o.paddingLeft - o.paddingRight;
      if (plotW <= 10) return;

      const relX = ev.clientX - rect.left - o.paddingLeft;
      const ratio = Math.max(0, Math.min(1, relX / plotW));
      const idx = Math.round(ratio * Math.max(this._labels.length - 1, 0));
      const ts = this._labels[idx] || '';

      const lines = [`<strong>${ts}</strong>`];
      for (const ds of this._datasets) {
        const val = ds.data ? ds.data[idx] : null;
        const valStr = (val === null || val === undefined || !isFinite(val))
          ? 'N/A'
          : `${_fmtAxis(val, 3)}${o.yLabel ? ' ' + o.yLabel : ''}`;
        lines.push(`${ds.label || 'Value'}: ${valStr}`);
      }
      tip.innerHTML = lines.join('<br>');
      tip.style.display = 'block';
      tip.style.left = `${ev.clientX + 12}px`;
      tip.style.top = `${ev.clientY - 12}px`;
    });

    this.canvas.addEventListener('mouseleave', () => {
      tip.style.display = 'none';
    });
  }

  /** Update chart with new labels and datasets. Redraws immediately.
   * @param {string[]} labels   - X-axis label strings (timestamps)
   * @param {Array<{label:string, data:number[]}>} datasets
   */
  update(labels, datasets) {
    this._labels   = labels || [];
    this._datasets = datasets || [];
    if (!this._pendingFrame) {
      this._pendingFrame = requestAnimationFrame(() => {
        this._pendingFrame = null;
        this._draw();
      });
    }
  }

  clear() {
    this._labels = [];
    this._datasets = [];
    if (!this.canvas) return;
    const { w, h } = setupCanvas(this.canvas);
    this.ctx.clearRect(0, 0, w, h);
  }

  destroy() {
    cancelAnimationFrame(this._pendingFrame);
    _allCharts.delete(this);
    if (this._ro) this._ro.disconnect();
  }

  resize() {
    if (!this.canvas) return;
    if (this._labels.length) this._draw();
  }

  _draw() {
    if (!this.canvas) return;
    const { w, h } = setupCanvas(this.canvas);
    const ctx       = this.ctx;
    const o         = this.opts;
    const plotW     = w - o.paddingLeft - o.paddingRight;
    const plotH     = h - o.paddingTop  - o.paddingBottom;

    if (plotW < 10 || plotH < 10) return;

    // Clear
    // Fetch theme-aware palette on every draw
    const palette = _getChartPalette();

    ctx.clearRect(0, 0, w, h);
    ctx.fillStyle = palette.bg;
    ctx.fillRect(0, 0, w, h);

    // Collect all values to compute Y range
    const allValues = [];
    for (const ds of this._datasets) {
      for (const v of ds.data) {
        if (v !== null && v !== undefined && isFinite(v)) allValues.push(v);
      }
    }

    if (allValues.length === 0 || this._labels.length === 0) {
      ctx.fillStyle = palette.axis;
      ctx.font      = `12px ${getComputedStyle(document.body).fontFamily}`;
      ctx.textAlign = 'center';
      ctx.fillText('No data', w / 2, h / 2);
      return;
    }

    let yMin = o.yMin !== undefined ? o.yMin : Math.min(...allValues);
    let yMax = o.yMax !== undefined ? o.yMax : Math.max(...allValues);

    // Pad Y range
    const range = yMax - yMin;
    if (range === 0) { yMin -= 1; yMax += 1; }
    else { yMin -= range * 0.08; yMax += range * 0.08; }

    // Y axis ticks
    const yStep  = niceStep(yMax - yMin, 5);
    const yStart = Math.floor(yMin / yStep) * yStep;
    const yEnd   = Math.ceil(yMax / yStep)  * yStep;

    const xScale = plotW / Math.max(this._labels.length - 1, 1);
    const yScale = plotH / (yEnd - yStart);

    const toX = (i) => o.paddingLeft + i * xScale;
    const toY = (v) => o.paddingTop + plotH - (v - yStart) * yScale;

    // Grid lines + Y ticks
    ctx.strokeStyle = palette.grid;
    ctx.lineWidth   = 1;
    ctx.font        = `11px system-ui,sans-serif`;
    ctx.fillStyle   = palette.axis;
    ctx.textAlign   = 'right';

    for (let y = yStart; y <= yEnd + yStep * 0.001; y += yStep) {
      const py = Math.round(toY(y));
      if (py < o.paddingTop - 4 || py > h - o.paddingBottom + 4) continue;

      if (o.gridLines) {
        ctx.beginPath();
        ctx.moveTo(o.paddingLeft, py);
        ctx.lineTo(w - o.paddingRight, py);
        ctx.stroke();
      }

      ctx.fillText(_fmtAxis(y, yStep < 1 ? 2 : (yStep < 10 ? 1 : 0)), o.paddingLeft - 6, py + 4);
    }

    // Y axis label
    if (o.yLabel) {
      ctx.save();
      ctx.translate(12, o.paddingTop + plotH / 2);
      ctx.rotate(-Math.PI / 2);
      ctx.textAlign   = 'center';
      ctx.fillStyle   = palette.axis;
      ctx.font        = `11px system-ui,sans-serif`;
      ctx.fillText(o.yLabel, 0, 0);
      ctx.restore();
    }

    // X axis ticks — show evenly spaced subset
    const maxXLabels = Math.floor(plotW / 70);
    const xStep = Math.ceil(this._labels.length / maxXLabels);
    ctx.textAlign = 'center';
    ctx.fillStyle = palette.axis;

    for (let i = 0; i < this._labels.length; i += xStep) {
      const px = toX(i);
      ctx.fillText(this._labels[i], px, h - o.paddingBottom + 16);
    }

    // Clip to plot area
    ctx.save();
    ctx.beginPath();
    ctx.rect(o.paddingLeft, o.paddingTop, plotW + 1, plotH + 1);
    ctx.clip();

    // Draw each dataset
    for (let di = 0; di < this._datasets.length; di++) {
      const ds    = this._datasets[di];
      const color = o.colors[di % o.colors.length];
      ctx.strokeStyle = color;
      ctx.lineWidth   = o.lineWidth;
      ctx.beginPath();
      let started = false;
      for (let i = 0; i < ds.data.length; i++) {
        const v = ds.data[i];
        if (v === null || v === undefined || !isFinite(v)) { started = false; continue; }
        const px = toX(i);
        const py = toY(v);
        if (!started) { ctx.moveTo(px, py); started = true; }
        else ctx.lineTo(px, py);
      }
      ctx.stroke();

      // Fill under line (subtle)
      ctx.globalAlpha = 0.06;
      ctx.fillStyle = color;
      ctx.lineTo(toX(ds.data.length - 1), toY(yStart));
      ctx.lineTo(toX(0), toY(yStart));
      ctx.closePath();
      ctx.fill();
      ctx.globalAlpha = 1;

      // Dots
      if (o.showDots) {
        ctx.fillStyle = color;
        for (let i = 0; i < ds.data.length; i++) {
          const v = ds.data[i];
          if (v === null || v === undefined) continue;
          ctx.beginPath();
          ctx.arc(toX(i), toY(v), 3, 0, Math.PI * 2);
          ctx.fill();
        }
      }
    }

    ctx.restore();

    // Axis lines
    ctx.strokeStyle = palette.grid;
    ctx.lineWidth   = 1;
    ctx.beginPath();
    ctx.moveTo(o.paddingLeft, o.paddingTop);
    ctx.lineTo(o.paddingLeft, h - o.paddingBottom);
    ctx.lineTo(w - o.paddingRight, h - o.paddingBottom);
    ctx.stroke();
  }
}

// ---------------------------------------------------------------------------
// RollingChart — for real-time data with a fixed-length rolling window
// ---------------------------------------------------------------------------
class RollingChart {
  /**
   * @param {string} canvasId
   * @param {object} options   - same as LineChart plus:
   *   windowSize     - max number of points to keep (default 60)
   *   seriesConfig   - [{ label, color, field }] for multi-series from telemetry objects
   */
  constructor(canvasId, options = {}) {
    this._windowSize = options.windowSize || 60;
    this._points     = [];  // Array of { label, values: [v1, v2, ...] }
    this._chart      = new LineChart(canvasId, options);
    this._seriesConfig = options.seriesConfig || [{ label: 'Power (W)', color: CHART_COLORS.power }];
  }

  /**
   * Push a new data point.
   * @param {string} label  - X-axis label (time string)
   * @param {number[]} values - one value per series
   */
  push(label, values) {
    this._points.push({ label, values });
    if (this._points.length > this._windowSize) {
      this._points.shift();
    }
    this._redraw();
  }

  /**
   * Bulk-load an array of {label, values} objects (e.g. from history API).
   * Replaces existing data.
   */
  load(points) {
    this._points = points.slice(-this._windowSize);
    this._redraw();
  }

  clear() {
    this._points = [];
    this._chart.clear();
  }

  resize() {
    this._chart.resize();
  }

  _redraw() {
    const labels   = this._points.map(p => p.label);
    const datasets = this._seriesConfig.map((cfg, di) => ({
      label: cfg.label,
      data:  this._points.map(p => p.values[di]),
    }));
    this._chart.update(labels, datasets);
  }
}

// ---------------------------------------------------------------------------
// BarChart — for energy or summary histograms
// ---------------------------------------------------------------------------
class BarChart {
  constructor(canvasId, options = {}) {
    this.canvas = document.getElementById(canvasId);
    if (!this.canvas) return;
    this.ctx  = this.canvas.getContext('2d');
    this.opts = Object.assign({
      paddingTop:    20,
      paddingRight:  12,
      paddingBottom: 40,
      paddingLeft:   50,
      color:         CHART_COLORS.power,
      yLabel:        '',
      gridLines:     true,
    }, options);
    this._labels = [];
    this._values = [];

    _allCharts.add(this);

    if (typeof ResizeObserver !== 'undefined') {
      this._ro = new ResizeObserver(() => this.resize());
      this._ro.observe(this.canvas.parentElement || this.canvas);
    }
  }

  update(labels, values) {
    this._labels = labels || [];
    this._values = values || [];
    if (!this._pendingFrame) {
      this._pendingFrame = requestAnimationFrame(() => {
        this._pendingFrame = null;
        this._draw();
      });
    }
  }

  resize() { if (this._labels.length) this._draw(); }

  _draw() {
    if (!this.canvas) return;
    const { w, h } = setupCanvas(this.canvas);
    const ctx = this.ctx;
    const o   = this.opts;
    const plotW = w - o.paddingLeft - o.paddingRight;
    const plotH = h - o.paddingTop  - o.paddingBottom;

    const palette = _getChartPalette();

    ctx.clearRect(0, 0, w, h);
    ctx.fillStyle = palette.bg;
    ctx.fillRect(0, 0, w, h);

    if (!this._values.length) return;

    const yMax  = Math.max(...this._values) * 1.1 || 1;
    const yStep = niceStep(yMax, 5);
    const yEnd  = Math.ceil(yMax / yStep) * yStep;
    const yScale = plotH / yEnd;

    const barW = plotW / this._labels.length * 0.7;
    const gap  = plotW / this._labels.length;

    // Grid + Y ticks
    ctx.font = `11px system-ui,sans-serif`;
    ctx.fillStyle = palette.axis;
    ctx.textAlign = 'right';
    for (let y = 0; y <= yEnd; y += yStep) {
      const py = o.paddingTop + plotH - y * yScale;
      if (o.gridLines) {
        ctx.strokeStyle = palette.grid;
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(o.paddingLeft, py);
        ctx.lineTo(w - o.paddingRight, py);
        ctx.stroke();
      }
      ctx.fillText(_fmtAxis(y, yStep < 1 ? 1 : 0), o.paddingLeft - 6, py + 4);
    }

    // Bars
    ctx.fillStyle = this.opts.color;
    this._values.forEach((v, i) => {
      const bh = v * yScale;
      const bx = o.paddingLeft + gap * i + (gap - barW) / 2;
      const by = o.paddingTop + plotH - bh;
      ctx.fillRect(Math.round(bx), Math.round(by), Math.round(barW), Math.round(bh));
    });

    // X labels
    ctx.textAlign = 'center';
    ctx.fillStyle = palette.axis;
    this._labels.forEach((label, i) => {
      const cx = o.paddingLeft + gap * i + gap / 2;
      ctx.fillText(label, cx, h - o.paddingBottom + 16);
    });
  }
}

// ---------------------------------------------------------------------------
// Export
// ---------------------------------------------------------------------------
window.CHART_COLORS = CHART_COLORS;
window.LineChart    = LineChart;
window.RollingChart = RollingChart;
window.BarChart     = BarChart;
