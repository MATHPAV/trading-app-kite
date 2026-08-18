"""
Unit tests for Step 5: Path Builder, Position Review M1, and Knowledge Synthesizer M3
"""

import pytest
import sqlite3
from pathlib import Path
import pandas as pd

from market_data.path_builder import build_forward_path
from review.position_review import evaluate_position_review
from synthesis.knowledge_synthesizer import synthesize_knowledge

def test_path_builder():
    dates = pd.date_range("2026-08-01", periods=10)
    df_ohlcv = pd.DataFrame({
        "date": dates,
        "open": [100, 102, 105, 108, 110, 112, 115, 114, 113, 116],
        "high": [103, 106, 109, 112, 115, 118, 120, 116, 115, 118],
        "low":  [99, 101, 104, 107, 109, 111, 113, 112, 111, 114],
        "close": [102, 105, 108, 110, 112, 115, 114, 113, 116, 117],
    })

    res = build_forward_path(df_ohlcv, "2026-08-01", 100.0, 90.0, 120.0)
    assert res["mfe_pct"] == 20.0  # Max high 120 vs entry 100
    assert res["path_shape"] == "DIRECT_RUN"
    assert res["days_held"] == 10

def test_position_review_evaluation():
    trade = {
        "id": 50,
        "symbol": "MEDANTA",
        "entry_date": "2026-07-31",
        "entry_price": 1415.87,
        "sl": 1298.81,
        "t1": 1623.98,
        "quantity": 70,
    }

    dates = pd.date_range("2026-07-31", periods=15)
    df_daily = pd.DataFrame({
        "date": dates,
        "open": [1415.0] * 15,
        "high": [1500.0] * 15,
        "low": [1380.0] * 15,
        "close": [1450.0] * 15,
    })

    rev = evaluate_position_review(trade, df_daily, days_to_results=20, gtt_status="ACTIVE")
    assert rev["verdict"] == "HOLD"
    assert rev["window_a"]["dist_to_sl_pct"] > 0

def test_knowledge_synthesis(tmp_path):
    test_db = tmp_path / "test_synth.db"
    test_edge_md = tmp_path / "personal_edge.md"

    conn = sqlite3.connect(test_db)
    conn.execute("""
    CREATE TABLE trades (
        id INTEGER PRIMARY KEY, symbol TEXT, entry_price REAL, sl REAL,
        sl_current REAL, t1 REAL, t2 REAL, quantity INTEGER, status TEXT, pnl REAL
    )
    """)
    conn.execute("INSERT INTO trades VALUES (1, 'SBI', 1000, 950, 950, 1100, 1200, 10, 'closed', 1000.0)")
    conn.execute("INSERT INTO trades VALUES (2, 'INFY', 1500, 1400, 1400, 1600, 1700, 10, 'closed', -500.0)")
    conn.commit()
    conn.close()

    res = synthesize_knowledge(test_db, test_edge_md)
    assert res["status"] == "SUCCESS"
    assert res["total_closed"] == 2
    assert test_edge_md.exists()
