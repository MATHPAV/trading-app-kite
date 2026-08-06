"""
RSI-SPNP Regime Classifier — Naga Prasad methodology.

Defines market regime from RSI(14) and its Fast MA (EMA 2.618):
- BULLISH: RSI > 50 AND Fast MA > 50
- BEARISH: RSI < 50 AND Fast MA < 50
- MIXED: disagreement (RSI and Fast MA on opposite sides of 50)

The regime is used as a context gate for the Killer Web strategy:
- OL signals require bullish regime
- OH signals require bearish regime
- Mixed regime = no trade

Multi-timeframe:
- Monthly = long-term bias
- Weekly = noise filter / primary swing reference
- Daily = timing (only act when daily agrees with weekly/monthly)
"""

import logging

import pandas as pd

from indicators.rsi import calculate as calc_rsi
from indicators.rsi_fast_ma import calculate as calc_fast_ma

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def regime(close: pd.Series, rsi_period: int = 14, fast_ma_period: float = 2.618) -> pd.Series:
    """
    Compute RSI-SPNP regime series.

    Args:
        close: Closing price Series, sorted ascending.
        rsi_period: RSI period (default 14, Wilder smoothing).
        fast_ma_period: Fast MA period (default 2.618).

    Returns:
        pd.Series with values: "bullish", "bearish", or "mixed".
        NaN where RSI is not yet computed (warmup).
    """
    rsi_series = calc_rsi(close, rsi_period)
    fast_ma = calc_fast_ma(rsi_series, fast_ma_period)

    result = pd.Series("mixed", index=close.index, dtype="object")

    # Bullish: RSI > 50 AND Fast MA > 50
    bullish = (rsi_series > 50) & (fast_ma > 50)
    # Bearish: RSI < 50 AND Fast MA < 50
    bearish = (rsi_series < 50) & (fast_ma < 50)

    result[bullish] = "bullish"
    result[bearish] = "bearish"

    # NaN where RSI hasn't warmed up
    result[rsi_series.isna()] = None

    return result


def get_current_regime(close: pd.Series) -> str:
    """
    Get the current (latest bar) regime.

    Returns:
        "bullish", "bearish", or "mixed"
    """
    r = regime(close)
    # Get last non-null value
    valid = r.dropna()
    if valid.empty:
        return "mixed"
    return valid.iloc[-1]


def regime_with_details(close: pd.Series) -> dict:
    """
    Get current regime with supporting RSI values.

    Returns:
        Dict with: regime, rsi, fast_ma, rsi_above_50, fast_ma_above_50
    """
    rsi_series = calc_rsi(close)
    fast_ma = calc_fast_ma(rsi_series)

    latest_rsi = float(rsi_series.iloc[-1]) if not pd.isna(rsi_series.iloc[-1]) else None
    latest_fast_ma = float(fast_ma.iloc[-1]) if not pd.isna(fast_ma.iloc[-1]) else None

    if latest_rsi is None or latest_fast_ma is None:
        return {
            "regime": "mixed",
            "rsi": latest_rsi,
            "fast_ma": latest_fast_ma,
            "rsi_above_50": None,
            "fast_ma_above_50": None,
        }

    rsi_above = latest_rsi > 50
    fast_above = latest_fast_ma > 50

    if rsi_above and fast_above:
        current_regime = "bullish"
    elif not rsi_above and not fast_above:
        current_regime = "bearish"
    else:
        current_regime = "mixed"

    return {
        "regime": current_regime,
        "rsi": round(latest_rsi, 2),
        "fast_ma": round(latest_fast_ma, 2),
        "rsi_above_50": rsi_above,
        "fast_ma_above_50": fast_above,
    }
