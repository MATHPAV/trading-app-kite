"""
Relative Strength Index (RSI) — Wilder smoothing.

Formula: ewm(alpha=1/period, min_periods=period, adjust=False)
Matches TradingView RSI exactly.
"""

import logging

import pandas as pd

logger = logging.getLogger(__name__)

_DEFAULT_PERIOD = 14


def calculate(close: pd.Series, period: int = _DEFAULT_PERIOD) -> pd.Series:
    """
    Calculate RSI using Wilder smoothing.

    Args:
        close:  Closing price Series, sorted ascending (oldest first).
        period: RSI period (default 14).

    Returns:
        pd.Series of RSI values in range [0, 100], same index as close.
        First `period` values will be NaN (warmup).

    Raises:
        TypeError:  If close is not a pd.Series.
        ValueError: If period < 1.
    """
    if not isinstance(close, pd.Series):
        raise TypeError(f"close must be a pd.Series, got {type(close).__name__}")
    if not isinstance(period, int) or period < 1:
        raise ValueError(f"period must be a positive integer, got {period!r}")

    if close.empty:
        return pd.Series(dtype=float, name="RSI")

    delta = close.diff()

    gain = delta.clip(lower=0)
    loss = (-delta).clip(lower=0)

    avg_gain = gain.ewm(
        alpha=1 / period,
        min_periods=period,
        adjust=False,
    ).mean()
    avg_loss = loss.ewm(
        alpha=1 / period,
        min_periods=period,
        adjust=False,
    ).mean()

    # Where avg_loss == 0, RSI = 100 (all gains, no losses)
    rs = avg_gain / avg_loss.replace(0, float("nan"))
    rsi = 100 - (100 / (1 + rs))

    # When avg_loss was 0, rs is NaN → fill those positions with 100
    rsi = rsi.where(avg_loss != 0, other=100.0)

    # Sanitise
    rsi = rsi.replace([float("inf"), float("-inf")], float("nan"))
    rsi = rsi.clip(lower=0, upper=100)

    rsi.name = "RSI"
    return rsi
