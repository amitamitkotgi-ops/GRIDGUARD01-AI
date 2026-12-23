/**
 * theme.js — GridGuard AI theme manager
 *
 * Responsibilities:
 *  1. Apply saved theme (or OS preference) before the page renders — no flash.
 *  2. Toggle between light / dark on button click.
 *  3. Persist choice to localStorage.
 *  4. Notify chart instances to redraw with correct palette.
 *  5. Wire the toggle button once the DOM is ready.
 *
 * USAGE: Load this script as early as possible — ideally the FIRST script tag,
 * before any other JS and before </head> — to prevent a flash of the wrong theme.
 *
 *   <script src="js/theme.js"></script>   ← in <head>, no defer/async
 *
 * The toggle button must have id="theme-toggle" anywhere in the page.
 */

'use strict';

(function () {

  const STORAGE_KEY = 'gridguard_theme';  // 'light' | 'dark'
  const ATTR        = 'data-theme';

  // ---------------------------------------------------------------------------
  // 1. Read saved preference or fall back to OS preference
  // ---------------------------------------------------------------------------
  function getPreferredTheme() {
    const saved = localStorage.getItem(STORAGE_KEY);
    if (saved === 'light' || saved === 'dark') return saved;
    return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
  }

  // ---------------------------------------------------------------------------
  // 2. Apply theme to <html> element immediately (before body paints)
  // ---------------------------------------------------------------------------
  function applyTheme(theme) {
    document.documentElement.setAttribute(ATTR, theme);
  }

  // Apply immediately on script load — this is the "no-flash" step
  const _initial = getPreferredTheme();
  applyTheme(_initial);

  // ---------------------------------------------------------------------------
  // 3. Toggle
  // ---------------------------------------------------------------------------
  function currentTheme() {
    return document.documentElement.getAttribute(ATTR) || 'light';
  }

  function toggleTheme() {
    const next = currentTheme() === 'dark' ? 'light' : 'dark';
    applyTheme(next);
    localStorage.setItem(STORAGE_KEY, next);
    _updateToggleLabel();
    _notifyCharts(next);
  }

  // ---------------------------------------------------------------------------
  // 4. Update aria-label on the toggle button
  // ---------------------------------------------------------------------------
  function _updateToggleLabel() {
    const btn = document.getElementById('theme-toggle');
    if (!btn) return;
    const isDark = currentTheme() === 'dark';
    btn.setAttribute('aria-label', isDark ? 'Switch to light mode' : 'Switch to dark mode');
    btn.setAttribute('aria-pressed', String(isDark));
    // title tooltip
    btn.title = isDark ? 'Light mode' : 'Dark mode';
  }

  // ---------------------------------------------------------------------------
  // 5. Notify chart instances to redraw (populated by charts.js)
  // ---------------------------------------------------------------------------
  function _notifyCharts(theme) {
    if (window.GridGuardCharts && typeof window.GridGuardCharts.onThemeChange === 'function') {
      window.GridGuardCharts.onThemeChange(theme);
    }
  }

  // ---------------------------------------------------------------------------
  // 6. Wire toggle button once DOM is ready
  // ---------------------------------------------------------------------------
  function _wireToggle() {
    const btn = document.getElementById('theme-toggle');
    if (!btn) return;

    btn.addEventListener('click', toggleTheme);

    // Keyboard: also respond to Enter and Space (already default for <button>)
    _updateToggleLabel();
  }

  // DOMContentLoaded may have already fired if this script is deferred
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', _wireToggle);
  } else {
    _wireToggle();
  }

  // Also respond to OS theme changes (if user hasn't explicitly chosen)
  window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', function (e) {
    // Only follow the OS if the user hasn't overridden
    if (!localStorage.getItem(STORAGE_KEY)) {
      const next = e.matches ? 'dark' : 'light';
      applyTheme(next);
      _updateToggleLabel();
      _notifyCharts(next);
    }
  });

  // ---------------------------------------------------------------------------
  // 7. Expose public API
  // ---------------------------------------------------------------------------
  window.GridGuardTheme = {
    toggle:  toggleTheme,
    current: currentTheme,
    apply:   applyTheme,
  };

})();
