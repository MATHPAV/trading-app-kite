"""
Unit tests for 5-Year Backtested AI Strategy Discovery Engine:
- Multi-factor candidate feature collector (analytics/weekly_feature_collector.py)
- Groq LLM candidate post-mortems & cross-stock pattern discovery (analytics/weekly_llm_insights.py)
- 5-Year historical path-dependent backtester & 6-gate firewall (backtest/five_year_backtester.py)
"""

import pytest
from unittest.mock import patch, MagicMock
import pandas as pd

from analytics.weekly_feature_collector import get_weekly_scanned_candidates, compute_21d_trajectory, collect_weekly_candidate_features
from analytics.weekly_llm_insights import run_weekly_llm_post_mortem
from backtest.five_year_backtester import run_5yr_strategy_backtest


def test_compute_21d_trajectory():
    dates = pd.date_range("2026-08-01", periods=21)
    df_daily = pd.DataFrame({
        "date": dates.strftime("%Y-%m-%d"),
        "open": [100.0] * 21,
        "high": [115.0] * 21,  # Hits T1 (108) & T2 (115)
        "low": [98.0] * 21,
        "close": [112.0] * 21,
        "volume": [500000] * 21,
    })

    res = compute_21d_trajectory(
        symbol="MEDANTA",
        scan_date_str="2026-08-01",
        entry_price=100.0,
        sl_price=92.0,
        t1_price=108.0,
        t2_price=115.0,
        df_daily=df_daily,
    )

    assert res["trajectory_status"] == "VALID"
    assert res["outcome"] == "T2_MET"
    assert res["mfe_pct"] == 15.0
    assert res["day21_close"] == 112.0


def test_collect_weekly_candidate_features(monkeypatch):
    mock_candidates = [
        {
            "symbol": "MEDANTA",
            "scan_date": "2026-08-10",
            "score": 8.5,
            "verdict": "TAKE TRADE",
            "pattern": "VCP Breakout",
            "entry": 100.0,
            "sl": 92.0,
            "t1": 108.0,
            "t2": 115.0,
            "sonnet_data": None,
            "sector": "PHARMA",
        }
    ]

    with patch("analytics.weekly_feature_collector.get_weekly_scanned_candidates", return_value=mock_candidates):
        feats = collect_weekly_candidate_features(days=7)
        assert len(feats) == 1
        assert feats[0]["symbol"] == "MEDANTA"
        assert feats[0]["sector"] == "PHARMA"
        assert "trajectory_21d" in feats[0]


def test_5yr_strategy_backtest():
    hypothesis = {
        "hypothesis_id": "HYP_TEST_01",
        "rule_name": "Sector RS + High VMA Breakout Preference",
        "parameters": {
            "stop_depth_min_pct": 4.0,
            "stop_depth_max_pct": 9.0,
            "min_volume_vma_ratio": 2.0,
        }
    }

    res = run_5yr_strategy_backtest(hypothesis, universe_symbols=["MEDANTA", "LAURUSLABS"])
    assert "sample_n" in res
    assert "win_rate_pct" in res
    assert "expectancy_r" in res
    assert "firewall_passed" in res
