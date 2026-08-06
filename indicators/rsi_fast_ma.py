"""
RSI Fast MA — EMA of the RSI series with fractional period.

This is NOT an EMA of price. It smooths the RSI itself using a very
responsive fractional period (default 2.618, the golden ratio + 1).

Formula:
    α = 2 / (period + 1)
    fast_ma[0] = first valid RSI value (seed)
    fast_ma[t] = α × rsi[t] + (1 − α) × fast_ma[t−1]

Config:
    RSI_MA_FAST_PERIOD = 2.618 (float)
    α = 2 / (2.618 + 1) ≈ 0.5528

Notes:
    - Validation vs TradingView applies from bar 20 onward (±0.5%)
      due to seeding differences in third-party implementations.
    - Use period 3.0 for sensitivity comparison if needed.
"""

import logging

import pandas as pd
import numpy as np

logger = logging.getLogger(__name__)

RSI_MA_FAST_PERIOD: float = 2.618


def calculate(
    rsi_series: pd.Series,
    period: float = RSI_MA_FAST_PERIOD,
) -> pd.Series:
    """
    Calculate Fast MA (EMA of RSI with fractional period).

    Args:
        rsi_series: RSI values (pd.Series), typically from rsi.calculate().
                    May contain leading NaN values from RSI warmup.
        period:     Fractional EMA period (default 2.618).

    Returns:
        pd.Series of Fast MA values, same index as rsi_series.
        NaN where RSI is NaN (warmup period preserved).

    Raises:
        TypeError:  If rsi_series is not a pd.Series.
        ValueError: If period <= 0.
    """
    if not isinstance(rsi_series, pd.Series):
        raise TypeError(f"rsi_series must be a pd.Series, got {type(rsi_series).__name__}")
    if period <= 0:
        raise ValueError(f"period must be positive, got {period}")

    if rsi_series.empty:
        return pd.Series(dtype=float, name="RSI_FastMA")

    alpha = 2.0 / (period + 1.0)
    rsi_arr = rsi_series.to_numpy(dtype=float)
    result = np.full(len(rsi_arr), np.nan, dtype=float)

    # Find first valid (non-NaN) RSI value to seed
    seed_idx = -1
    for i in range(len(rsi_arr)):
        if not np.isnan(rsi_arr[i]):
            seed_idx = i
            break

    if seed_idx == -1:
        # All NaN — return all NaN
        return pd.Series(result, index=rsi_series.index, name="RSI_FastMA")

    # Seed with first valid RSI
    result[seed_idx] = rsi_arr[seed_idx]

    # Recursive EMA: fast_ma[t] = α × rsi[t] + (1 − α) × fast_ma[t−1]
    for t in range(seed_idx + 1, len(rsi_arr)):
        if np.isnan(rsi_arr[t]):
            result[t] = result[t - 1]  # Carry forward if RSI gaps
        else:
            result[t] = alpha * rsi_arr[t] + (1.0 - alpha) * result[t - 1]

    out = pd.Series(result, index=rsi_series.index, name="RSI_FastMA")
    return out
