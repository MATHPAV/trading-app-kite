"""
MACD — Moving Average Convergence Divergence.

Components:
  - MACD line  = EMA(fast) − EMA(slow)
  - Signal line = EMA(signal_period) of MACD line
  - Histogram  = MACD line − Signal line

All EMAs use ewm(span=N, adjust=False).mean() — matches TradingView.
"""

import logging

import pandas as pd

logger = logging.getLogger(__name__)

_DEFAULT_FAST = 12
_DEFAULT_SLOW = 26
_DEFAULT_SIGNAL = 9


def calculate(
    close: pd.Series,
    fast: int = _DEFAULT_FAST,
    slow: int = _DEFAULT_SLOW,
    signal: int = _DEFAULT_SIGNAL,
) -> dict[str, pd.Series]:
    """
    Calculate MACD line, signal line, and histogram.

    Args:
        close:  Closing price Series, sorted ascending (oldest first).
        fast:   Fast EMA period (default 12).
        slow:   Slow EMA period (default 26).
        signal: Signal EMA period (default 9).

    Returns:
        Dict with keys:
            "macd"      — MACD line (pd.Series)
            "signal"    — Signal line (pd.Series)
            "histogram" — Histogram (pd.Series)
        All Series share the same index as close.

    Raises:
        TypeError:  If close is not a pd.Series.
        ValueError: If fast >= slow, or any period < 1.
    """
    if not isinstance(close, pd.Series):
        raise TypeError(f"close must be a pd.Series, got {type(close).__name__}")
    if fast < 1 or slow < 1 or signal < 1:
        raise ValueError(f"All periods must be >= 1, got fast={fast} slow={slow} signal={signal}")
    if fast >= slow:
        raise ValueError(f"fast ({fast}) must be less than slow ({slow})")

    if close.empty:
        empty = pd.Series(dtype=float)
        return {"macd": empty, "signal": empty, "histogram": empty}

    ema_fast = close.ewm(span=fast, adjust=False).mean()
    ema_slow = close.ewm(span=slow, adjust=False).mean()

    macd_line = ema_fast - ema_slow
    signal_line = macd_line.ewm(span=signal, adjust=False).mean()
    histogram = macd_line - signal_line

    # Sanitise
    def _sanitise(s: pd.Series) -> pd.Series:
        return s.replace([float("inf"), float("-inf")], float("nan"))

    macd_line = _sanitise(macd_line)
    signal_line = _sanitise(signal_line)
    histogram = _sanitise(histogram)

    macd_line.name = "MACD"
    signal_line.name = "MACD_Signal"
    histogram.name = "MACD_Hist"

    return {
        "macd": macd_line,
        "signal": signal_line,
        "histogram": histogram,
    }
