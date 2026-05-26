"""
Exponential Moving Average (EMA).

Formula: ewm(span=N, adjust=False).mean()
Matches TradingView EMA exactly.
"""

import logging

import pandas as pd

logger = logging.getLogger(__name__)


def calculate(close: pd.Series, period: int) -> pd.Series:
    """
    Calculate EMA for a given period.

    Args:
        close:  Closing price Series, sorted ascending (oldest first).
        period: EMA period (e.g. 9, 20, 50, 200).

    Returns:
        pd.Series of EMA values, same index as close.
        First (period - 1) values will be NaN until the EMA warms up.

    Raises:
        TypeError:  If close is not a pd.Series or period is not an int.
        ValueError: If period < 1.
    """
    if not isinstance(close, pd.Series):
        raise TypeError(f"close must be a pd.Series, got {type(close).__name__}")
    if not isinstance(period, int) or period < 1:
        raise ValueError(f"period must be a positive integer, got {period!r}")

    if close.empty:
        return pd.Series(dtype=float, name=f"EMA_{period}")

    result = close.ewm(span=period, adjust=False).mean()

    # Sanitise — replace inf with NaN
    result = result.replace([float("inf"), float("-inf")], float("nan"))

    result.name = f"EMA_{period}"
    return result
