"""
Tests for the Trade Journal module (Task 7).

Uses tmp_path for SQLite database — no persistent state between tests.

Run:
    pytest tests/test_journal.py -v
"""

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def use_tmp_db(tmp_path, monkeypatch):
    """Redirect journal_db to use a temporary database."""
    import journal.journal_db as db_mod
    db_path = tmp_path / "test_journal.db"
    monkeypatch.setattr(db_mod, "_db_path_override", db_path)
    yield db_path


def _sample_trade(**overrides) -> dict:
    """Build a sample trade dict with required fields."""
    trade = {
        "symbol": "RELIANCE",
        "entry_date": "2026-05-20",
        "entry_price": 2800.0,
        "sl": 2720.0,
        "t1": 2950.0,
        "t2": 3100.0,
        "quantity": 50,
        "pattern": "Ascending Triangle",
        "sector": "Energy",
        "market_condition": "Bullish",
    }
    trade.update(overrides)
    return trade


def _populate_closed_trades(n: int = 25):
    """Insert n closed trades for win rate testing."""
    from journal.journal_db import log_trade, update_outcome

    for i in range(n):
        trade = _sample_trade(
            symbol=f"STOCK_{i}",
            pattern="Ascending Triangle" if i % 2 == 0 else "Flag",
            sector="IT" if i % 3 == 0 else "Energy",
            market_condition="Bullish" if i < 15 else "Bearish",
        )
        trade_id = log_trade(trade)
        # 60% win rate: first 15 hit T1, next 10 hit SL
        outcome = "T1_HIT" if i < 15 else "SL_HIT"
        exit_price = 2950.0 if outcome == "T1_HIT" else 2720.0
        update_outcome(trade_id, outcome, exit_price, "2026-05-25")


# ---------------------------------------------------------------------------
# journal_db tests
# ---------------------------------------------------------------------------


class TestJournalDB:
    def test_log_trade_returns_id(self):
        from journal.journal_db import log_trade

        trade_id = log_trade(_sample_trade())
        assert isinstance(trade_id, int)
        assert trade_id > 0

    def test_log_trade_missing_required_field_raises(self):
        from journal.journal_db import log_trade

        incomplete = {"symbol": "RELIANCE"}  # missing entry_date, etc.
        with pytest.raises(ValueError):
            log_trade(incomplete)

    def test_get_open_trades_returns_open_only(self):
        from journal.journal_db import log_trade, get_open_trades, update_outcome

        id1 = log_trade(_sample_trade(symbol="OPEN_STOCK"))
        id2 = log_trade(_sample_trade(symbol="CLOSED_STOCK"))
        update_outcome(id2, "T1_HIT", 2950.0, "2026-05-25")

        open_trades = get_open_trades()
        symbols = [t["symbol"] for t in open_trades]
        assert "OPEN_STOCK" in symbols
        assert "CLOSED_STOCK" not in symbols

    def test_get_closed_trades_returns_closed_only(self):
        from journal.journal_db import log_trade, get_closed_trades, update_outcome

        id1 = log_trade(_sample_trade(symbol="OPEN_STOCK"))
        id2 = log_trade(_sample_trade(symbol="CLOSED_STOCK"))
        update_outcome(id2, "SL_HIT", 2720.0, "2026-05-25")

        closed = get_closed_trades()
        symbols = [t["symbol"] for t in closed]
        assert "CLOSED_STOCK" in symbols
        assert "OPEN_STOCK" not in symbols

    def test_update_outcome_calculates_pnl(self):
        from journal.journal_db import log_trade, get_trade, update_outcome

        trade_id = log_trade(_sample_trade(entry_price=2800.0, quantity=50))
        update_outcome(trade_id, "T1_HIT", 2950.0, "2026-05-25")

        trade = get_trade(trade_id)
        # pnl = (2950 - 2800) * 50 = 7500
        assert trade["pnl"] == pytest.approx(7500.0)
        assert trade["status"] == "closed"
        assert trade["outcome"] == "T1_HIT"

    def test_update_outcome_returns_false_for_missing_id(self):
        from journal.journal_db import update_outcome

        result = update_outcome(99999, "SL_HIT", 2700.0, "2026-05-25")
        assert result is False

    def test_get_win_rates_returns_empty_below_20_trades(self):
        from journal.journal_db import log_trade, update_outcome, get_win_rates

        # Insert only 5 closed trades
        for i in range(5):
            tid = log_trade(_sample_trade(symbol=f"S{i}"))
            update_outcome(tid, "T1_HIT", 2950.0, "2026-05-25")

        result = get_win_rates()
        assert result == {}

    def test_get_win_rates_calculates_correctly(self):
        from journal.journal_db import get_win_rates

        _populate_closed_trades(25)
        rates = get_win_rates()

        assert "overall_win_rate" in rates
        assert rates["total_trades"] == 25
        assert rates["total_wins"] == 15
        assert rates["overall_win_rate"] == pytest.approx(60.0)
        assert "by_pattern" in rates
        assert "by_sector" in rates
        assert "by_market_condition" in rates

    def test_get_roi_metrics_empty(self):
        from journal.journal_db import get_roi_metrics

        metrics = get_roi_metrics()
        assert metrics["monthly_roi"] == 0.0
        assert metrics["monthly_pnl"] == 0.0
        assert metrics["ytd_roi"] == 0.0
        assert metrics["ytd_pnl"] == 0.0
        assert metrics["total_roi"] == 0.0
        assert metrics["monthly_breakdown"] == []

    def test_get_roi_metrics_calculates_monthly_and_ytd(self):
        from datetime import date
        from journal.journal_db import log_trade, update_outcome, get_roi_metrics

        # Trade 1: Current month (2026-08) -> Entry 2000, Qty 10 (Inv 20,000), Exit 2200 (P&L +2,000)
        id1 = log_trade(_sample_trade(entry_price=2000.0, quantity=10, entry_date="2026-08-01"))
        update_outcome(id1, "T1_HIT", 2200.0, "2026-08-10")

        # Trade 2: Previous month same year (2026-07) -> Entry 1000, Qty 10 (Inv 10,000), Exit 900 (P&L -1,000)
        id2 = log_trade(_sample_trade(entry_price=1000.0, quantity=10, entry_date="2026-07-01"))
        update_outcome(id2, "SL_HIT", 900.0, "2026-07-15")

        # Trade 3: Previous year (2025-12) -> Entry 1000, Qty 10 (Inv 10,000), Exit 1200 (P&L +2,000)
        id3 = log_trade(_sample_trade(entry_price=1000.0, quantity=10, entry_date="2025-12-01"))
        update_outcome(id3, "T1_HIT", 1200.0, "2025-12-20")

        target_date = date(2026, 8, 13)
        metrics = get_roi_metrics(target_date)

        # Monthly (2026-08): P&L +2000, Inv 20000 -> ROI = 10.0%
        assert metrics["monthly_pnl"] == 2000.0
        assert metrics["monthly_invested"] == 20000.0
        assert metrics["monthly_roi"] == 10.0
        assert metrics["monthly_trades_count"] == 1

        # YTD (2026): P&L (+2000 - 1000 = 1000), Inv (20000 + 10000 = 30000) -> ROI = 3.33%
        assert metrics["ytd_pnl"] == 1000.0
        assert metrics["ytd_invested"] == 30000.0
        assert metrics["ytd_roi"] == 3.33
        assert metrics["ytd_trades_count"] == 2

        # Total: P&L (+2000 - 1000 + 2000 = 3000), Inv (20000 + 10000 + 10000 = 40000) -> ROI = 7.5%
        assert metrics["total_pnl"] == 3000.0
        assert metrics["total_invested"] == 40000.0
        assert metrics["total_roi"] == 7.5
        assert metrics["total_trades_count"] == 3

        # Breakdown verification
        bd_months = [item["month"] for item in metrics["monthly_breakdown"]]
        assert bd_months == ["2026-08", "2026-07", "2025-12"]


# ---------------------------------------------------------------------------
# journal_intelligence tests
# ---------------------------------------------------------------------------


class TestJournalIntelligence:
    def _mock_client(self, response_text: str):
        client = MagicMock()
        mock_resp = MagicMock()
        mock_content = MagicMock()
        mock_content.text = response_text
        mock_resp.content = [mock_content]
        client.messages.create.return_value = mock_resp
        return client

    def test_analyse_position_returns_recommendation(self):
        from journal.journal_intelligence import analyse_position

        response = json.dumps({
            "symbol": "RELIANCE",
            "cmp": 2850.0,
            "sl_distance_pct": 4.5,
            "t1_distance_pct": 3.5,
            "sl_approaching": False,
            "target_approaching": True,
            "thesis_valid": True,
            "recommendation": "Hold",
            "reason": "Thesis intact, approaching target.",
            "updated_sl": 2750.0,
            "updated_t1": 2950.0,
            "risk_level": "Low",
        })

        client = self._mock_client(response)
        trade = _sample_trade()
        live_data = {"ltp": 2850.0, "volume": 3000000}

        result = analyse_position(trade, live_data, "", client)

        assert result["recommendation"] == "Hold"
        assert result["symbol"] == "RELIANCE"

    def test_analyse_position_returns_hold_on_failure(self):
        from journal.journal_intelligence import analyse_position

        client = MagicMock()
        client.messages.create.side_effect = Exception("API error")

        trade = _sample_trade()
        live_data = {"ltp": 2850.0, "volume": 3000000}

        result = analyse_position(trade, live_data, "", client)

        assert result["recommendation"] == "Hold"
        assert "error" in result

    def test_sl_approaching_flagged_within_2pct(self):
        from journal.journal_intelligence import analyse_position

        response = json.dumps({
            "symbol": "RELIANCE",
            "cmp": 2740.0,
            "sl_distance_pct": 0.7,
            "t1_distance_pct": 7.7,
            "sl_approaching": True,
            "target_approaching": False,
            "thesis_valid": True,
            "recommendation": "Hold",
            "reason": "SL approaching but thesis valid.",
            "updated_sl": 2720.0,
            "updated_t1": 2950.0,
            "risk_level": "High",
        })

        client = self._mock_client(response)
        trade = _sample_trade(sl=2720.0)
        live_data = {"ltp": 2740.0, "volume": 2000000}

        result = analyse_position(trade, live_data, "", client)
        assert result["sl_approaching"] is True

    def test_target_approaching_flagged_within_3pct(self):
        from journal.journal_intelligence import analyse_position

        response = json.dumps({
            "symbol": "RELIANCE",
            "cmp": 2870.0,
            "sl_distance_pct": 5.4,
            "t1_distance_pct": 2.7,
            "sl_approaching": False,
            "target_approaching": True,
            "thesis_valid": True,
            "recommendation": "Hold",
            "reason": "Approaching T1.",
            "updated_sl": 2780.0,
            "updated_t1": 2950.0,
            "risk_level": "Low",
        })

        client = self._mock_client(response)
        trade = _sample_trade(t1=2950.0)
        live_data = {"ltp": 2870.0, "volume": 4000000}

        result = analyse_position(trade, live_data, "", client)
        assert result["target_approaching"] is True


# ---------------------------------------------------------------------------
# self_learning tests
# ---------------------------------------------------------------------------


class TestSelfLearning:
    def test_compute_win_rates_returns_empty_below_minimum(self):
        from journal.self_learning import compute_win_rates
        from journal.journal_db import log_trade, update_outcome

        # Only 5 trades
        for i in range(5):
            tid = log_trade(_sample_trade(symbol=f"S{i}"))
            update_outcome(tid, "T1_HIT", 2950.0, "2026-05-25")

        result = compute_win_rates()
        assert result == {}

    def test_update_knowledge_md_writes_file(self, tmp_path, monkeypatch):
        import journal.self_learning as sl_mod

        edge_path = tmp_path / "personal_edge.md"
        monkeypatch.setattr(sl_mod, "_PERSONAL_EDGE_PATH", edge_path)

        win_rates = {
            "overall_win_rate": 60.0,
            "total_trades": 25,
            "total_wins": 15,
            "by_pattern": {
                "Ascending Triangle": {"wins": 10, "total": 13, "win_rate": 76.9},
                "Flag": {"wins": 5, "total": 12, "win_rate": 41.7},
            },
            "by_sector": {
                "IT": {"wins": 6, "total": 9, "win_rate": 66.7},
                "Energy": {"wins": 9, "total": 16, "win_rate": 56.3},
            },
            "by_market_condition": {
                "Bullish": {"wins": 12, "total": 15, "win_rate": 80.0},
                "Bearish": {"wins": 3, "total": 10, "win_rate": 30.0},
            },
        }

        from journal.self_learning import update_knowledge_md
        result = update_knowledge_md(win_rates)

        assert result is True
        assert edge_path.exists()
        content = edge_path.read_text(encoding="utf-8")
        assert "Personal Edge" in content
        assert "Ascending Triangle" in content
        assert "Win Rate" in content

    def test_get_live_context_returns_empty_when_no_data(self):
        from journal.self_learning import get_live_context

        result = get_live_context({})
        assert result == ""

    def test_get_live_context_formats_correctly(self):
        from journal.self_learning import get_live_context

        win_rates = {
            "overall_win_rate": 60.0,
            "total_trades": 25,
            "total_wins": 15,
            "by_pattern": {
                "Ascending Triangle": {"wins": 10, "total": 13, "win_rate": 76.9},
                "Flag": {"wins": 2, "total": 6, "win_rate": 33.3},
            },
            "by_sector": {
                "IT": {"wins": 6, "total": 9, "win_rate": 66.7},
            },
            "by_market_condition": {},
        }

        result = get_live_context(win_rates)

        assert "PERSONAL EDGE" in result
        assert "25 trades" in result
        assert "Ascending Triangle" in result
        assert "Best setups" in result
