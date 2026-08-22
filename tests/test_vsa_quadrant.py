"""
Unit tests for VSA Quadrant Classifier (SPREAD_vs_PRICE_MOVEMENT_QUADRANTS.md).
"""

import pytest
import pandas as pd
import numpy as np

from indicators.vsa_quadrant import compute_bar_quadrant, compute_quadrant_sequence


def create_dummy_history(n=30, base_price=100.0, atr=5.0, avg_move=4.0, avg_vol=100000):
    """Create synthetic price history with known ATR and average move."""
    dates = pd.date_range(end="2026-08-15", periods=n)
    data = []
    for d in dates:
        data.append({
            "date": d.strftime("%Y-%m-%d"),
            "open": base_price,
            "high": base_price + (atr / 2.0),
            "low": base_price - (atr / 2.0),
            "close": base_price + (avg_move / 2.0),
            "volume": avg_vol,
        })
    return pd.DataFrame(data)


class TestVSAQuadrantClassification:
    def test_q1_wide_spread_large_move(self):
        # ATR ~ 5.0, Avg Move ~ 4.0
        # Wide: spread > 1.5 * 5.0 = 7.5 (e.g. spread = 12.0)
        # Large: move > 0.5 * 4.0 = 2.0 (e.g. move = 10.0)
        df_prev = create_dummy_history()
        bar = {"open": 100.0, "high": 112.0, "low": 100.0, "close": 110.0, "volume": 150000}
        q, confirmed, vol_ratio = compute_bar_quadrant(bar, df_prev)
        assert q == "Q1"
        assert confirmed is True  # 150k >= 1.2 * 100k
        assert vol_ratio == 1.5

    def test_q2_narrow_spread_large_move_accumulation(self):
        # Q2 = ACCUMULATION (The Buy Signal)
        # Narrow: spread < 1.0 * 5.0 = 5.0 (e.g. spread = 4.0)
        # Large: move > 0.5 * 4.0 = 2.0 (e.g. move = 3.5)
        df_prev = create_dummy_history()
        bar = {"open": 100.0, "high": 104.0, "low": 100.0, "close": 103.5, "volume": 60000}
        q, confirmed, vol_ratio = compute_bar_quadrant(bar, df_prev)
        assert q == "Q2"
        assert confirmed is True  # 60k < 1.0 * 100k (low volume effort confirms accumulation)
        assert vol_ratio == 0.6

    def test_q3_narrow_spread_small_move_consolidation(self):
        # Narrow: spread < 5.0 (e.g. spread = 2.0)
        # Small: move <= 2.0 (e.g. move = 0.5)
        df_prev = create_dummy_history()
        bar = {"open": 100.0, "high": 101.5, "low": 99.5, "close": 100.5, "volume": 40000}
        q, confirmed, vol_ratio = compute_bar_quadrant(bar, df_prev)
        assert q == "Q3"
        assert confirmed is True

    def test_q4_wide_spread_small_move_distribution(self):
        # Q4 = DISTRIBUTION (Churn)
        # Wide: spread > 7.5 (e.g. spread = 15.0)
        # Small: move <= 2.0 (e.g. move = 1.0)
        df_prev = create_dummy_history()
        bar = {"open": 100.0, "high": 115.0, "low": 100.0, "close": 101.0, "volume": 200000}
        q, confirmed, vol_ratio = compute_bar_quadrant(bar, df_prev)
        assert q == "Q4"
        assert confirmed is True  # 200k >= 1.2 * 100k

    def test_quadrant_sequence_generation(self):
        df_hist = create_dummy_history(n=40)
        seq_res = compute_quadrant_sequence(df_hist, entry_date="2026-08-01")
        assert "quadrant_sequence" in seq_res
        assert len(seq_res["quadrant_sequence"]) > 0
        assert "quadrant_summary" in seq_res
