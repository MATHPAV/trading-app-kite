"""
Unit tests for Closed-Loop Discovery Pipeline (analytics/opportunity_audit.py -> backtest/five_year_backtester.py -> synthesis/knowledge_synthesizer.py).
"""

import pytest
from analytics.opportunity_audit import (
    analyze_missed_winners,
    feed_missed_winners_to_discovery_lab,
)


def test_feed_missed_winners_to_discovery_lab():
    """Verify closed-loop feedback pipeline runs backtests and returns structured payload."""
    res = feed_missed_winners_to_discovery_lab()
    assert isinstance(res, dict)
    assert "status" in res
    assert "backtests_run" in res
    assert "proposals_queued" in res
    assert res["status"] in ("SUCCESS", "NO_MISSED_WINNERS")
    assert res["backtests_run"] >= 0
