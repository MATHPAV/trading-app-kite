"""
Institutional Candle Detector — OL (Open=Low) and OH (Open=High) candle identification.

Based on Naga Prasad's Killer Web strategy:
- OL (bullish): Open ≈ Low (within tolerance) AND close > open
- OH (bearish): Open ≈ High (within tolerance) AND close < open
- Body ratio >= 70% of total range (institutional footprint)
- Candle range >= 0.5 × ATR(14) (minimum significance)

A candle passing all three conditions is flagged as an institutional signal candle.
"""

import logging

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

TOL_OLOH: float = 0.001          # 0.1% tolerance for OL/OH
MIN_BODY_RATIO: float = 0.70     # Minimum body-to-range ratio
MIN_SIZE_ATR_MULT: float = 0.5   # Minimum range as multiple of ATR(14)
ATR_PERIOD: int = 14


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _atr(high: pd.Series, low: pd.Series, close: pd.Series, period: int = ATR_PERIOD) -> pd.Series:
    """Compute Average True Range (ATR)."""
    prev_close = close.shift(1)
    tr = pd.concat([
        high - low,
        (high - prev_close).abs(),
        (low - prev_close).abs(),
    ], axis=1).max(axis=1)
    return tr.ewm(span=period, adjust=False).mean()


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def detect(
    df: pd.DataFrame,
    tol: float = TOL_OLOH,
    min_body_ratio: float = MIN_BODY_RATIO,
    min_size_atr_mult: float = MIN_SIZE_ATR_MULT,
) -> pd.DataFrame:
    """
    Detect institutional candles in OHLCV data.

    Args:
        df: DataFrame with columns [open, high, low, close, volume].
            Must be sorted ascending by date.
        tol: Tolerance for OL/OH (default 0.001 = 0.1%).
        min_body_ratio: Minimum |close-open|/(high-low) ratio (default 0.70).
        min_size_atr_mult: Minimum candle range as ATR multiple (default 0.5).

    Returns:
        DataFrame with same index as df, containing columns:
        - is_OL: bool — True if bullish institutional candle (Open≈Low)
        - is_OH: bool — True if bearish institutional candle (Open≈High)
        - is_signal: bool — True if either OL or OH
        - signal_type: str — "OL", "OH", or ""
        - body_ratio: float — |close-open|/(high-low)
        - candle_range_atr: float — (high-low) / ATR(14)
    """
    if df.empty:
        return pd.DataFrame(
            columns=["is_OL", "is_OH", "is_signal", "signal_type", "body_ratio", "candle_range_atr"],
            index=df.index,
        )

    o = df["open"].astype(float)
    h = df["high"].astype(float)
    l = df["low"].astype(float)
    c = df["close"].astype(float)

    # ATR for size filter
    atr = _atr(h, l, c, ATR_PERIOD)

    # Body ratio: |close - open| / (high - low)
    candle_range = h - l
    body = (c - o).abs()
    # Guard: avoid division by zero for doji/no-range candles
    body_ratio = np.where(candle_range > 0, body / candle_range, 0.0)

    # Candle range as multiple of ATR
    candle_range_atr = np.where(atr > 0, candle_range / atr, 0.0)

    # OL condition: low >= open × (1 - tol) AND close > open
    is_ol_price = l >= o * (1 - tol)
    is_ol_direction = c > o

    # OH condition: high <= open × (1 + tol) AND close < open
    is_oh_price = h <= o * (1 + tol)
    is_oh_direction = c < o

    # Quality filters
    body_pass = body_ratio >= min_body_ratio
    size_pass = candle_range_atr >= min_size_atr_mult

    # Final signals
    is_OL = is_ol_price & is_ol_direction & body_pass & size_pass
    is_OH = is_oh_price & is_oh_direction & body_pass & size_pass
    is_signal = is_OL | is_OH

    # Build signal type string
    signal_type = np.where(is_OL, "OL", np.where(is_OH, "OH", ""))

    result = pd.DataFrame({
        "is_OL": is_OL,
        "is_OH": is_OH,
        "is_signal": is_signal,
        "signal_type": signal_type,
        "body_ratio": body_ratio,
        "candle_range_atr": candle_range_atr,
    }, index=df.index)

    return result


def get_latest_signal(df: pd.DataFrame, lookback: int = 5, trade_direction: str = "LONG") -> dict:
    """
    Get the most recent institutional signal candle within lookback bars,
    filtered by trade direction.

    For LONG trades: only OL (bullish) candles qualify as signal.
    For SHORT trades: only OH (bearish) candles qualify.
    If an opposite-direction candle is found, it's flagged as a contradiction.

    Args:
        df: OHLCV DataFrame.
        lookback: Number of recent bars to check (default 5).
        trade_direction: "LONG" or "SHORT" (default "LONG").

    Returns:
        Dict with signal info. Keys:
        - signal_type, signal_bar_idx, body_ratio, candle_range_atr,
          signal_low, signal_high, signal_close, candle_direction
        - direction_contradiction: True if most recent signal is opposite direction
        - contradiction_candle: info about the contradicting candle (if any)
        Returns empty dict if no institutional candle found at all.
    """
    signals = detect(df)
    recent = signals.tail(lookback)
    signal_bars = recent[recent["is_signal"]]

    if signal_bars.empty:
        return {}

    # Determine required direction
    required_type = "OL" if trade_direction == "LONG" else "OH"
    opposite_type = "OH" if trade_direction == "LONG" else "OL"

    # Get the most recent signal (any direction)
    last_idx = signal_bars.index[-1]
    last_row = signal_bars.loc[last_idx]
    last_ohlcv = df.loc[last_idx]
    last_type = last_row["signal_type"]

    # Determine candle direction
    candle_direction = "BULLISH" if last_type == "OL" else "BEARISH"

    # Check if it matches the trade direction
    if last_type == required_type:
        # Correct direction — valid signal
        return {
            "signal_type": last_type,
            "signal_bar_idx": last_idx,
            "body_ratio": float(last_row["body_ratio"]),
            "candle_range_atr": float(last_row["candle_range_atr"]),
            "signal_low": float(last_ohlcv["low"]),
            "signal_high": float(last_ohlcv["high"]),
            "signal_close": float(last_ohlcv["close"]),
            "candle_direction": candle_direction,
            "direction_contradiction": False,
            "contradiction_candle": None,
            "gap_pct_at_open": _compute_gap_pct(df, last_idx),
            "day_change_pct": float((last_ohlcv["close"] - last_ohlcv["open"]) / last_ohlcv["open"] * 100) if last_ohlcv["open"] != 0 else 0,
        }
    else:
        # Wrong direction — contradiction! Look for a correct-direction candle
        correct_signals = signal_bars[signal_bars["signal_type"] == required_type]

        if not correct_signals.empty:
            # Found a correct-direction signal (older)
            correct_idx = correct_signals.index[-1]
            correct_row = correct_signals.loc[correct_idx]
            correct_ohlcv = df.loc[correct_idx]
            correct_direction = "BULLISH" if correct_row["signal_type"] == "OL" else "BEARISH"

            return {
                "signal_type": correct_row["signal_type"],
                "signal_bar_idx": correct_idx,
                "body_ratio": float(correct_row["body_ratio"]),
                "candle_range_atr": float(correct_row["candle_range_atr"]),
                "signal_low": float(correct_ohlcv["low"]),
                "signal_high": float(correct_ohlcv["high"]),
                "signal_close": float(correct_ohlcv["close"]),
                "candle_direction": correct_direction,
                "direction_contradiction": True,
                "contradiction_candle": {
                    "type": last_type,
                    "date": str(last_idx),
                    "direction": candle_direction,
                },
                "gap_pct_at_open": _compute_gap_pct(df, correct_idx),
                "day_change_pct": float((correct_ohlcv["close"] - correct_ohlcv["open"]) / correct_ohlcv["open"] * 100) if correct_ohlcv["open"] != 0 else 0,
            }
        else:
            # No correct-direction signal exists — return null signal with contradiction
            return {
                "signal_type": None,
                "signal_bar_idx": None,
                "body_ratio": 0,
                "candle_range_atr": 0,
                "signal_low": None,
                "signal_high": None,
                "signal_close": None,
                "candle_direction": None,
                "direction_contradiction": True,
                "contradiction_candle": {
                    "type": last_type,
                    "date": str(last_idx),
                    "direction": candle_direction,
                },
                "gap_pct_at_open": 0,
                "day_change_pct": 0,
            }


def _compute_gap_pct(df: pd.DataFrame, bar_idx) -> float:
    """Compute gap percentage at open for a given bar."""
    try:
        pos = df.index.get_loc(bar_idx)
        if pos == 0:
            return 0
        prev_close = float(df.iloc[pos - 1]["close"])
        current_open = float(df.loc[bar_idx]["open"])
        if prev_close == 0:
            return 0
        return round((current_open - prev_close) / prev_close * 100, 2)
    except Exception:
        return 0
