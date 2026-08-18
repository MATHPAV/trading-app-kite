"""
Unit tests for Step 3: Pre-AI Earnings Filter, SL Overrides, and GTT Audit
"""

import pytest
from datetime import date
import pandas as pd

from filters.earnings_filter import EarningsFilter
from review.overrides import compute_gtt_backstop, audit_open_position_sl, audit_gtt_orders
from journal.journal_db import log_filter_rejection, get_filter_rejections

def test_earnings_filter_hierarchy():
    # 1. Level 1 Exact blocked
    ef = EarningsFilter(blackout_sessions=15, exact_dates_map={"RAMCOSYS": "2026-08-20"})
    df = pd.DataFrame({"date": ["2026-08-16"], "open": [100], "high": [105], "low": [98], "close": [102], "volume": [1000]})
    df.attrs["symbol"] = "RAMCOSYS"
    assert ef.apply(df) == False

    # 2. Level 1 Exact clear
    ef_clear = EarningsFilter(blackout_sessions=15, exact_dates_map={"RELIANCE": "2026-10-30"})
    df.attrs["symbol"] = "RELIANCE"
    assert ef_clear.apply(df) == True

    # 3. Level 4 Unknown -> Degraded path (Passes with earnings_degraded=True)
    ef_unknown = EarningsFilter(blackout_sessions=15)
    df.attrs["symbol"] = "UNKNOWN_STOCK"
    assert ef_unknown.apply(df) == True
    assert df.attrs.get("earnings_degraded") == True

def test_filter_rejections_logging():
    rejections_before = len(get_filter_rejections())
    log_id = log_filter_rejection("2026-08-16", "TEST_SYM", "EARNINGS_PROXIMITY", 4.0, 15.0)
    assert log_id > 0
    rejections_after = len(get_filter_rejections())
    assert rejections_after == rejections_before + 1

def test_gtt_backstop_computation():
    # Entry 100, SL 90 (risk 10). Backstop = 100 - (1.5 * 10) = 85
    assert compute_gtt_backstop(100.0, 90.0) == 85.0
    # Entry 812.80, SL 773.06 (risk 39.74). Backstop = 812.80 - (1.5 * 39.74) = 753.19
    assert compute_gtt_backstop(812.80, 773.06) == 753.19

def test_position_sl_audit():
    trade = {"id": 1, "symbol": "RAMCOSYS", "entry_price": 812.80, "sl": 773.06, "quantity": 100}
    # CMP above SL
    res1 = audit_open_position_sl(trade, 800.0)
    assert res1["status_action"] == "INTACT"

    # CMP below SL but above backstop
    res2 = audit_open_position_sl(trade, 765.0)
    assert res2["status_action"] == "ARMED_CASCADE_CHECK"

    # CMP below 1.5x backstop (753.19)
    res3 = audit_open_position_sl(trade, 700.0)
    assert res3["status_action"] == "EMERGENCY_EXIT_BACKSTOP"
