"""
ai_models/energy_forecasting/model.py
=======================================
WHAT:  Energy forecasting model — exponentially weighted moving average (EWMA).

WHY:   For a hackathon prototype with limited data, a simple, explainable
       baseline outperforms complex models because:
         - No training data needed beyond a few recent readings.
         - Always produces a reasonable estimate.
         - Easy to understand and explain to evaluators.
         - Degrades gracefully with little data.

       Deep learning (LSTM, Transformer) would require weeks of dense data
       and offer no demonstrable benefit at this prototype stage.

ALGORITHM:
       EWMA gives more weight to recent readings and less to older ones.
       Alpha (smoothing factor) controls how quickly old values decay.
         - Alpha = 0.3: moderate smoothing (default)
         - Alpha = 1.0: use only the most recent value (no history)
         - Alpha = 0.0: simple average of all values

       Forecast = EWMA of recent per-5s energy increments × 720 steps/hour

LIMITATIONS:
       - Cannot detect sudden load changes before they happen.
       - Accuracy degrades when operating scenario changes abruptly.
       - Should be replaced with a time-series model once weeks of real data
         are available (e.g. Facebook Prophet, simple ARIMA, or LSTM).
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# EWMA parameters
# ---------------------------------------------------------------------------
EWMA_ALPHA = 0.3          # Smoothing factor (0 < alpha <= 1)
MIN_READINGS_FOR_FORECAST = 3   # Need at least this many readings to forecast
FORECAST_HORIZON_SECONDS = 3600  # 1 hour forecast horizon
SAMPLE_INTERVAL_SECONDS = 5      # Expected interval between readings


def compute_ewma(values: list[float], alpha: float = EWMA_ALPHA) -> float:
    """Compute exponentially weighted moving average of a list of values.

    Args:
        values: List of numeric values (e.g. per-reading energy increments).
                Must have at least 1 element.
        alpha:  Smoothing factor. Higher = more weight on recent values.

    Returns:
        EWMA of the values (float).

    Example:
        >>> compute_ewma([0.025, 0.026, 0.024, 0.027], alpha=0.3)
        0.02527...
    """
    if not values:
        return 0.0
    ewma = values[0]
    for v in values[1:]:
        ewma = alpha * v + (1 - alpha) * ewma
    return ewma


def forecast_next_hour_wh(
    recent_energy_increments_wh: list[float],
    alpha: float = EWMA_ALPHA,
    sample_interval: float = SAMPLE_INTERVAL_SECONDS,
    forecast_horizon: float = FORECAST_HORIZON_SECONDS,
) -> float | None:
    """Forecast total energy consumption for the next hour.

    Algorithm:
        1. Compute EWMA of recent per-reading energy increments.
        2. Extrapolate to the forecast horizon:
           predicted_wh = ewma_per_reading × (horizon / interval)

    Args:
        recent_energy_increments_wh: Per-reading energy increments (Wh).
                                     Each value = energy consumed in one ~5s window.
        alpha:           EWMA smoothing factor.
        sample_interval: Seconds between readings (default 5).
        forecast_horizon: Seconds to forecast ahead (default 3600 = 1 hour).

    Returns:
        Predicted energy in Wh for the forecast horizon.
        None if there are insufficient readings.
    """
    if len(recent_energy_increments_wh) < MIN_READINGS_FOR_FORECAST:
        return None

    ewma_per_reading = compute_ewma(recent_energy_increments_wh, alpha)
    steps = forecast_horizon / sample_interval
    predicted_wh = ewma_per_reading * steps
    return round(predicted_wh, 4)
