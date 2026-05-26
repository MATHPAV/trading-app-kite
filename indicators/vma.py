"""
Volume Moving Average (VMA).

Formula: volume.rolling(period).mean()
Simple rolling average of volume — used to identify volume spikes.
"""

import logging

import pandas as pd

logger = logging.getLogger(__name__)

_DEFAULT_PERIOD = 20


def calculate(volume: pd.Series, period: int = _DEFAULT_PERIOD) -> pd.Series:
    """
    Calculate the rolling volume moving average.

    Args:
        volume: Volume Series, sorted ascending (oldest first).
        period: Rolling window size (default 20).

    Returns:
        pd.Series of VMA values, same index as volume.
        First (period - 1) values will be NaN.

    Raises:
        TypeError:  If volume is not a pd.Series.
        ValueError: If period < 1.
    """
    if not isinstance(volume, pd.Series):
        raise TypeError(f"volume must be a pd.Series, got {type(volume).__name__}")
    if not isinstance(period, int) or period < 1:
        raise ValueError(f"period must be a positive integer, got {period!r}")

    if volume.empty:
        return pd.Series(dtype=float, name=f"VMA_{period}")

    result = volume.rolling(window=period).mean()

    # Sanitise
    result = result.replace([float("inf"), float("-inf")], float("nan"))

    result.name = f"VMA_{period}"
    return result
