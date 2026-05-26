"""
On-Balance Volume (OBV) — numpy vectorised.

Formula:
  direction = np.sign(np.diff(close))
  obv[0]    = volume[0]
  obv[i]    = obv[i-1] + direction[i-1] * volume[i]   for i >= 1

Equivalent to: cumsum of (sign(price_change) * volume) starting from volume[0].
Matches TradingView OBV direction.
"""

import logging

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


def calculate(close: pd.Series, volume: pd.Series) -> pd.Series:
    """
    Calculate On-Balance Volume using numpy vectorised operations.

    Args:
        close:  Closing price Series, sorted ascending (oldest first).
        volume: Volume Series, same index as close.

    Returns:
        pd.Series of OBV values, same index as close.
        No NaN values — OBV starts from volume[0].

    Raises:
        TypeError:  If close or volume are not pd.Series.
        ValueError: If close and volume have different lengths.
    """
    if not isinstance(close, pd.Series):
        raise TypeError(f"close must be a pd.Series, got {type(close).__name__}")
    if not isinstance(volume, pd.Series):
        raise TypeError(f"volume must be a pd.Series, got {type(volume).__name__}")
    if len(close) != len(volume):
        raise ValueError(
            f"close and volume must have the same length, "
            f"got {len(close)} and {len(volume)}"
        )

    if close.empty:
        return pd.Series(dtype=float, name="OBV", index=close.index)

    close_arr = close.to_numpy(dtype=float)
    volume_arr = volume.to_numpy(dtype=float)

    if len(close_arr) == 1:
        return pd.Series([volume_arr[0]], index=close.index, name="OBV")

    # direction: +1 if price up, -1 if price down, 0 if unchanged
    direction = np.sign(np.diff(close_arr))

    # OBV: first bar gets its full volume; subsequent bars add/subtract
    obv = np.empty(len(close_arr), dtype=float)
    obv[0] = volume_arr[0]
    obv[1:] = direction * volume_arr[1:]
    obv = np.cumsum(obv)

    result = pd.Series(obv, index=close.index, name="OBV")

    # Sanitise (shouldn't be needed but defensive)
    result = result.replace([float("inf"), float("-inf")], float("nan"))

    return result
