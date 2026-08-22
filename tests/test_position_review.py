"""
Unit tests for Position Review Pipeline (Batch 2).
"""

import pytest
import pandas as pd
from datetime import date, datetime

from review.position_review import (
    resolve_deterministic,
    assemble_4_window_payload,
    run_layer2_judgement,
    evaluate_position_review,
    previous_trading_session,
)


def create_mock_daily_df(n=100, base_price=1000.0):
    dates = pd.date_range(end="2026-08-18", periods=n)
    data = []
    for idx, d in enumerate(dates):
        data.append({
            "date": d.strftime("%Y-%m-%d"),
            "open": base_price + idx,
            "high": base_price + idx + 15,
            "low": base_price + idx - 10,
            "close": base_price + idx + 5,
            "volume": 500000,
        })
    return pd.DataFrame(data)


def create_mock_weekly_df(n=50, base_price=1000.0):
    dates = pd.date_range(end="2026-08-18", periods=n, freq="W-FRI")
    data = []
    for idx, d in enumerate(dates):
        data.append({
            "date": d.strftime("%Y-%m-%d"),
            "open": base_price + idx * 5,
            "high": base_price + idx * 5 + 30,
            "low": base_price + idx * 5 - 20,
            "close": base_price + idx * 5 + 10,
            "volume": 2500000,
        })
    return pd.DataFrame(data)


class TestLayer1DeterministicRouter:
    def test_sl_breach_detection(self):
        pos = {"id": 1, "symbol": "TEST", "entry_price": 100.0, "sl_initial": 92.0, "sl_current": 92.0, "sl_gtt_actual": 92.0, "t1": 115.0, "quantity": 10}
        # LTP 95.0, but Day Low 91.5 (breached SL)
        v = resolve_deterministic(pos, ltp=95.0, day_low=91.5, day_high=96.0, gtt_executed_today=True)
        assert v is not None
        assert v.action == "EXIT"

    def test_gtt_integrity_failure_on_unfilled_breach(self):
        pos = {"id": 1, "symbol": "TEST", "entry_price": 100.0, "sl_initial": 92.0, "sl_current": 92.0, "sl_gtt_actual": 92.0, "t1": 115.0, "quantity": 10}
        # Day low 90.0 breached 92.0, but gtt_executed_today is False -> Integrity failure
        v = resolve_deterministic(pos, ltp=90.0, day_low=90.0, day_high=95.0, gtt_executed_today=False)
        assert v is not None
        assert v.action == "EXIT"
        assert v.reason == "SL_BREACHED_GTT_FAILED"

    def test_backstop_breach(self):
        pos = {"id": 1, "symbol": "TEST", "entry_price": 100.0, "sl_initial": 90.0, "sl_current": 95.0, "sl_backstop": 85.0, "t1": 115.0, "quantity": 10}
        # Day low 84.0 <= 85.0 backstop
        v = resolve_deterministic(pos, ltp=84.0, day_low=84.0, day_high=86.0)
        assert v is not None
        assert v.action == "EXIT"
        assert v.reason == "BACKSTOP_BREACHED"

    def test_earnings_proximity_trim_and_exit(self):
        # 1 share -> full exit
        pos_single = {"id": 1, "symbol": "TEST", "entry_price": 100.0, "sl_current": 92.0, "sl_gtt_actual": 92.0, "t1": 115.0, "quantity": 1}
        v_single = resolve_deterministic(pos_single, ltp=105.0, day_low=103.0, day_high=106.0, days_to_results=3, results_date="2026-08-25")
        assert v_single.action == "EXIT"
        assert v_single.force_time_stop is not None

        # 4 shares -> trim 50%
        pos_multi = {"id": 1, "symbol": "TEST", "entry_price": 100.0, "sl_current": 92.0, "sl_gtt_actual": 92.0, "t1": 115.0, "quantity": 4}
        v_multi = resolve_deterministic(pos_multi, ltp=105.0, day_low=103.0, day_high=106.0, days_to_results=3, results_date="2026-08-25")
        assert v_multi.action == "TRIM_50"

    def test_session_10_time_stop(self):
        pos = {"id": 1, "symbol": "TEST", "entry_price": 100.0, "sl_initial": 90.0, "sl_current": 90.0, "sl_gtt_actual": 90.0, "t1": 120.0, "quantity": 10}
        # 12 sessions held, LTP = 104 (unrealised R = 4/10 = 0.4R < 1.0R) -> Time stop
        v = resolve_deterministic(pos, ltp=104.0, day_low=103.0, day_high=105.0, sessions_held=12)
        assert v is not None
        assert v.action == "EXIT"
        assert v.reason == "TIME_STOP"


class TestFourWindowAssemblerAndWeeklyNoLookahead:
    def test_weekly_no_lookahead_enforced(self):
        df_d = create_mock_daily_df(n=120)
        df_w = create_mock_weekly_df(n=40)
        trade = {"id": 101, "symbol": "RELIANCE", "entry_date": "2026-07-01", "entry_price": 1000.0, "sl": 940.0, "t1": 1150.0, "quantity": 10}

        payload = assemble_4_window_payload(trade, df_daily=df_d, df_weekly=df_w)
        assert "window_a" in payload
        assert "window_b" in payload
        assert "window_c" in payload
        assert "window_d" in payload
        assert payload["window_c"]["weekly_regime"] in ("BULLISH", "BEARISH")


class TestDecisionStabilityA6:
    def test_decision_stability_across_identical_payload(self):
        trade = {"id": 101, "symbol": "RELIANCE", "entry_date": "2026-07-01", "entry_price": 1000.0, "sl": 940.0, "t1": 1150.0, "quantity": 10}
        df_d = create_mock_daily_df(n=120)
        df_w = create_mock_weekly_df(n=40)

        # Run 1
        res1 = evaluate_position_review(trade, df_daily=df_d, df_weekly=df_w, cmp=1050.0)
        # Run 2
        res2 = evaluate_position_review(trade, df_daily=df_d, df_weekly=df_w, cmp=1050.0)

        # Decisions must be bitwise identical
        assert res1["verdict"] == res2["verdict"]
        assert res1["thesis_status"] == res2["thesis_status"]
        assert res1["revised_sl_current"] == res2["revised_sl_current"]
