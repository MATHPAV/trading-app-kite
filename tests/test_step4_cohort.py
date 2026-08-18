"""
Unit tests for Step 4 Cohort Capture and Backfill
"""

import pytest
import sqlite3
from pathlib import Path
import pandas as pd

from scanner.cohort_capture import record_cohort_signal, backfill_cohort_outcomes, evaluate_path_shape, init_cohort_tables

def test_cohort_recording_and_backfill(tmp_path):
    test_db = tmp_path / "test_cohort.db"
    init_cohort_tables(test_db)

    signal = {
        "scan_date": "2026-08-16",
        "symbol": "UJJIVAN",
        "scan_price": 71.53,
        "sl_anchor": 69.00,
        "t1": 76.00,
        "t2": 85.00,
        "was_taken": 1,
        "haiku_score": 8.5,
        "sonnet_score": 9.0,
        "trig_pattern_break": 1,
        "ctx_nifty50_regime": "BULLISH",
    }

    cohort_id = record_cohort_signal(signal, test_db)
    assert cohort_id > 0

    # Dummy ohlcv fetcher returning 10 bars
    def dummy_fetcher(symbol, scan_date):
        dates = pd.date_range("2026-08-16", periods=10)
        # Price dips below 69.00 on bar 2, closes at 75.00 on bar 10 (SHAKEOUT_THEN_RUN)
        df = pd.DataFrame({
            "date": dates,
            "open": [71.5, 71.0, 68.5, 70.0, 72.0, 73.0, 74.0, 74.5, 75.0, 75.5],
            "high": [72.0, 71.5, 70.0, 72.5, 73.5, 74.5, 75.0, 75.5, 76.0, 76.5],
            "low":  [71.0, 68.0, 68.0, 69.5, 71.5, 72.5, 73.5, 74.0, 74.5, 75.0],
            "close": [71.2, 68.5, 70.0, 72.0, 73.0, 74.0, 74.5, 75.0, 75.2, 75.5],
            "volume": [1000] * 10
        })
        return df

    backfilled_cnt = backfill_cohort_outcomes(dummy_fetcher, test_db)
    assert backfilled_cnt == 1

    conn = sqlite3.connect(test_db)
    conn.row_factory = sqlite3.Row
    res = conn.execute("SELECT * FROM cohort_outcomes WHERE cohort_id = ?", (cohort_id,)).fetchone()
    assert res is not None
    assert res["path_shape"] == "SHAKEOUT_THEN_RUN"
    assert res["shakeout_then_run"] == 1
    conn.close()
