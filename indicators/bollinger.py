"""
Bollinger Bands.

Formula:
  - Mid   = SMA(period)
  - Upper = Mid + std_dev × std(close, ddof=1, window=period)
  - Lower = Mid − std_dev × std(close, ddof=1, window=period)

Uses sample standard deviation (ddof=1) — matches TradingView exactly.
"""

import logging

import pandas as pd

logger = logging.getLogger(__name__)

_DEFAULT_PERIOD = 20
_DEFAULT_STD_DEV = 2.0


def calculate(
    close: pd.Series,
    period: int = _DEFAULT_PERIOD,
    std_dev: float = _DEFAULT_STD_DEV,
) -> dict[str, pd.Series]:
    """
    Calculate Bollinger Bands.

    Args:
        close:   Closing price Series, sorted ascending (oldest first).
        period:  SMA and rolling std period (default 20).
        std_dev: Number of standard deviations for bands (default 2.0).

    Returns:
        Dict with keys:
            "upper" — Upper band (pd.Series)
            "mid"   — Middle band / SMA (pd.Series)
            "lower" — Lower band (pd.Series)
        All Series share the same index as close.
        First (period - 1) values will be NaN.

    Raises:
        TypeError:  If close is not a pd.Series.
        ValueError: If period < 1 or std_dev <= 0.
    """
    if not isinstance(close, pd.Series):
        raise TypeError(f"close must be a pd.Series, got {type(close).__name__}")
    if not isinstance(period, int) or period < 1:
        raise ValueError(f"period must be a positive integer, got {period!r}")
    if std_dev <= 0:
        raise ValueError(f"std_dev must be positive, got {std_dev}")

    if close.empty:
        empty = pd.Series(dtype=float)
        return {"upper": empty, "mid": empty, "lower": empty}

    mid = close.rolling(window=period).mean()
    std = close.rolling(window=period).std(ddof=1)

    upper = mid + std_dev * std
    lower = mid - std_dev * std

    # Sanitise
    def _sanitise(s: pd.Series) -> pd.Series:
        return s.replace([float("inf"), float("-inf")], float("nan"))

    upper = _sanitise(upper)
    mid = _sanitise(mid)
    lower = _sanitise(lower)

    upper.name = "BB_Upper"
    mid.name = "BB_Mid"
    lower.name = "BB_Lower"

    return {"upper": upper, "mid": mid, "lower": lower}
