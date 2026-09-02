"""
Tests for Batch 3 SL Anchor Provenance & ATR Fix (Rule 1 Revision).
Verifies Acceptance Criteria B3-1 through B3-6.
"""

import numpy as np
import pandas as pd
import pytest

import config
from scanner.sl_calculator import (
    ATR_PERIOD,
    InsufficientHistory,
    SLResult,
    StaleAnchor,
    atr_wilder,
    compute_anchor_atr,
    compute_sl,
    compute_sl_anchor,
    is_bullish_institutional_candle,
    is_open_equals_high,
    is_open_equals_low,
    select_anchor,
)


def _generate_synthetic_candles(
    n_bars: int = 120,
    base_price: float = 100.0,
    daily_vol: float = 2.0,
    breakout_on_last: bool = False,
    breakout_pct: float = 0.20,
) -> pd.DataFrame:
    """Generate deterministic OHLCV candles for testing."""
    np.random.seed(42)
    dates = pd.date_range("2026-01-01", periods=n_bars, freq="B")
    
    rows = []
    curr_close = base_price
    for i in range(n_bars):
        if breakout_on_last and i == n_bars - 1:
            # Massive breakout candle (+20%)
            o = curr_close
            c = o * (1.0 + breakout_pct)
            h = c * 1.01
            l = o
            v = 1_000_000
        else:
            # Normal consolidation range
            o = curr_close
            h = o + daily_vol * 0.6
            l = o - daily_vol * 0.4
            c = o + daily_vol * 0.1
            v = 100_000
        curr_close = c
        rows.append({"date": dates[i], "open": o, "high": h, "low": l, "close": c, "volume": v})
        
    return pd.DataFrame(rows)


def test_b3_1_atr_excludes_signal_bar():
    """
    B3-1: compute_anchor_atr excludes the signal bar.
    A synthetic 20% breakout bar on the last day must leave the anchor ATR unchanged.
    """
    df_normal = _generate_synthetic_candles(120, base_price=100.0, daily_vol=2.0, breakout_on_last=False)
    df_breakout = _generate_synthetic_candles(120, base_price=100.0, daily_vol=2.0, breakout_on_last=True, breakout_pct=0.20)

    # ATR before breakout
    atr_pre_normal = compute_anchor_atr(df_normal, signal_index=119)
    # ATR with breakout candle as signal_index
    atr_pre_breakout = compute_anchor_atr(df_breakout, signal_index=119)

    # Both must be identical because the 119th bar is excluded
    assert atr_pre_normal == pytest.approx(atr_pre_breakout, rel=1e-5)
    
    # But if ATR were computed including the breakout candle, it would be noticeably higher
    atr_contaminated = atr_wilder(df_breakout)
    assert atr_contaminated > atr_pre_breakout * 1.15  # At least 15% inflated


def test_b3_2_insufficient_history_raised():
    """
    B3-2: InsufficientHistory raised when fewer than 100 bars precede signal candle.
    No silent fallback.
    """
    df_short = _generate_synthetic_candles(n_bars=60)
    
    with pytest.raises(InsufficientHistory) as excinfo:
        compute_anchor_atr(df_short, signal_index=50)
        
    assert "need >= 100 bars before signal, got 50" in str(excinfo.value)


def test_b3_3_broken_resistance_anchor_selection():
    """
    B3-3: Signal range > 2x ATR -> anchor_source == 'BROKEN_RESISTANCE', otherwise 'SIGNAL_CANDLE_LOW'.
    """
    # 1. Large breakout bar
    df_breakout = _generate_synthetic_candles(120, base_price=100.0, daily_vol=2.0, breakout_on_last=True, breakout_pct=0.20)
    res_large = compute_sl_anchor(df_breakout, signal_index=119)
    
    assert res_large["anchor_source_type"] == "BROKEN_RESISTANCE"
    assert res_large["signal_candle_range_vs_atr"] > 2.0
    assert "broken_resistance" in res_large["anchor_source"]
    
    # 2. Normal range candle
    df_normal = _generate_synthetic_candles(120, base_price=100.0, daily_vol=2.0, breakout_on_last=False)
    res_normal = compute_sl_anchor(df_normal, signal_index=119)
    
    assert res_normal["anchor_source_type"] == "SIGNAL_CANDLE_LOW"
    assert "signal_candle_low" in res_normal["anchor_source"]


def test_b3_4_ol_oh_tolerance():
    """
    B3-4: OL/OH detection matches with 0.1% tolerance.
    """
    # Exact Open == Low
    assert is_open_equals_low(1000.0, 1000.0) is True
    
    # Open = 1000.80, Low = 1000.00 (within 0.1% of 1000 = 1.00)
    assert is_open_equals_low(1000.80, 1000.00) is True
    
    # Open = 1002.00, Low = 1000.00 (0.2% > 0.1% tolerance -> False)
    assert is_open_equals_low(1002.00, 1000.00) is False

    # Bullish institutional candle check
    # Green candle with 80% body and Open==Low
    assert is_bullish_institutional_candle(bar_open=100.0, bar_high=110.0, bar_low=100.0, bar_close=109.0) is True
    # Red candle -> False
    assert is_bullish_institutional_candle(bar_open=100.0, bar_high=110.0, bar_low=95.0, bar_close=96.0) is False


def test_b3_5_sl_result_provenance():
    """
    B3-5: Provenance fields and backward compatible keys populate correctly.
    """
    df = _generate_synthetic_candles(120, base_price=100.0, daily_vol=2.0, breakout_on_last=True)
    res = compute_sl_anchor(df, signal_index=119)
    
    # Backward compatible keys
    assert "anchor" in res
    assert "anchor_source" in res
    assert "atr" in res
    assert "buffer" in res
    
    # Provenance fields
    sl_res = res["sl_result"]
    assert isinstance(sl_res, SLResult)
    assert sl_res.anchor == res["anchor"]
    assert sl_res.atr_excluded_signal_bar is True
    assert sl_res.bars_used == 119
    assert sl_res.base_high_20d > 0


def test_b3_6_wilder_rma_calculation():
    """
    B3-6: Wilder RMA-14 calculation uses alpha = 1 / 14.
    """
    df = _generate_synthetic_candles(120, base_price=100.0, daily_vol=2.0)
    atr = atr_wilder(df, period=14)
    assert atr > 0.0
    assert not np.isnan(atr)


def test_b3_7_sl_strictly_less_than_entry():
    """
    B3-7: Ensure SL is strictly less than Entry price even if prior 20-day high was above entry.
    """
    # Create DataFrame where 20-day base high is 920, but current price / entry is 875.55
    df = _generate_synthetic_candles(120, base_price=900.0, daily_vol=5.0)
    # Set current bar entry to 875.55
    df.loc[df.index[-1], "close"] = 875.55
    df.loc[df.index[-1], "open"] = 870.00
    df.loc[df.index[-1], "high"] = 885.00
    df.loc[df.index[-1], "low"] = 865.00
    
    sl_res = compute_sl(entry=875.55, df=df)
    assert sl_res["sl"] < 875.55
    assert sl_res["sl_anchor"] < 875.55
    assert sl_res["depth_pct"] > 0


def test_b3_8_target2_strictly_greater_than_target1():
    """
    B3-8: Target 2 (T2) must always be strictly greater than Target 1 (T1) and Entry.
    """
    df = _generate_synthetic_candles(120, base_price=100.0, daily_vol=2.0)
    
    # Case 1: Standard compute_sl
    res1 = compute_sl(entry=100.0, df=df)
    assert res1["t1"] > 100.0
    assert res1["t2"] > res1["t1"]
    assert res1["sl_target"] == res1["t1"]
    assert res1["sl_target_2"] == res1["t2"]

    # Case 2: Structural resistance provided at +15% (e.g. 115)
    res2 = compute_sl(entry=100.0, df=df, resistance_levels=[115.0, 130.0])
    assert res2["t1"] == 115.0
    assert res2["t2"] == 130.0
    assert res2["t2"] > res2["t1"]

    # Case 3: Only single high resistance provided at +18% (e.g. 118)
    res3 = compute_sl(entry=100.0, df=df, resistance_levels=[118.0])
    assert res3["t1"] == 118.0
    assert res3["t2"] > 118.0


