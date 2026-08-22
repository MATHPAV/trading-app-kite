"""
Unit tests for Opportunity Loss & Trade Audit Engine (analytics/opportunity_audit.py).
"""

import sqlite3
import pytest
from pathlib import Path
from analytics.opportunity_audit import (
    init_audit_tables,
    analyze_missed_winners,
    analyze_opposite_trades,
    run_full_trade_audit,
)


def test_init_audit_tables():
    """Verify trade_audit_records table exists in SQLite database."""
    init_audit_tables()
    from analytics.opportunity_audit import DB_PATH
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    table_info = cur.execute("PRAGMA table_info(trade_audit_records)").fetchall()
    conn.close()
    cols = [col[1] for col in table_info]
    assert "symbol" in cols
    assert "audit_type" in cols
    assert "root_cause_analysis" in cols


def test_analyze_missed_winners():
    """Verify missed winners analysis returns structured list."""
    missed = analyze_missed_winners()
    assert isinstance(missed, list)
    assert len(missed) > 0
    sample = missed[0]
    assert "symbol" in sample
    assert "pnl_impact_inr" in sample
    assert "r_impact" in sample
    assert "root_cause" in sample


def test_analyze_opposite_trades():
    """Verify opposite / divergent trades audit returns structured list."""
    divergent = analyze_opposite_trades()
    assert isinstance(divergent, list)
    assert len(divergent) > 0
    sample = divergent[0]
    assert "symbol" in sample
    assert "tool_recommendation" in sample
    assert "divergence_type" in sample
    assert "root_cause" in sample


def test_run_full_trade_audit():
    """Verify master runner executes cleanly and returns summary dictionary."""
    res = run_full_trade_audit()
    assert isinstance(res, dict)
    assert "missed_winners_count" in res
    assert "total_missed_inr" in res
    assert "divergent_count" in res
    assert "override_pnl_inr" in res
    assert res["missed_winners_count"] >= 0
