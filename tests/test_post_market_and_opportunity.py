"""
Unit test suite for 7:30 PM Kite Token Check, 8:00 PM Daily Post-Market Review,
and Friday 8:00 PM Weekly Opportunity Loss Engine.
"""

import pytest
from unittest.mock import patch, MagicMock
from review.daily_post_market import check_kite_token_health, run_daily_post_market_review
from analytics.opportunity_loss import run_weekly_opportunity_analysis

def test_check_kite_token_health_valid(monkeypatch):
    mock_handler = MagicMock()
    mock_handler.is_authenticated.return_value = True

    with patch("data.kite_handler.KiteHandler", return_value=mock_handler), \
         patch("review.daily_post_market.send_message"):
        res = check_kite_token_health()
        assert res is True

def test_check_kite_token_health_invalid(monkeypatch):
    mock_handler = MagicMock()
    mock_handler.is_authenticated.return_value = False

    with patch("data.kite_handler.KiteHandler", return_value=mock_handler), \
         patch("review.daily_post_market.send_message") as mock_send:
        res = check_kite_token_health()
        assert res is False
        assert mock_send.call_count >= 1

def test_run_daily_post_market_review(monkeypatch):
    fake_open_trades = [
        {
            "id": 1,
            "symbol": "UJJIVANSFB",
            "entry_price": 40.0,
            "sl": 37.0,
            "sl_current": 37.0,
            "t1": 45.0,
            "t2": 50.0,
            "quantity": 100,
            "entry_date": "2026-08-01"
        }
    ]

    mock_handler = MagicMock()
    mock_handler.is_authenticated.return_value = True
    mock_handler.get_quote.return_value = {"ltp": 46.0}  # >= T1 (45.0) -> T1 Met — Hold for T2
    mock_handler.get_historical.return_value = None

    with patch("review.daily_post_market.get_open_trades", return_value=fake_open_trades), \
         patch("data.kite_handler.KiteHandler", return_value=mock_handler), \
         patch("review.daily_post_market.send_message"):
        reviews = run_daily_post_market_review("2026-08-16")
        assert len(reviews) == 1
        assert reviews[0]["target_status"] == "🎯 T1 Met — Hold for T2"

def test_run_weekly_opportunity_analysis(monkeypatch):
    with patch("scanner.scan_history._get_conn") as mock_conn:
        mock_db = MagicMock()
        mock_db.execute.return_value.fetchall.return_value = [
            {
                "symbol": "TCS",
                "haiku_score": 8.5,
                "haiku_verdict": "TAKE TRADE",
                "haiku_pattern": "VCP Breakout",
                "scan_date": "2026-08-10",
                "created_at": "2026-08-10 10:00:00"
            }
        ]
        mock_conn.return_value = mock_db

        with patch("journal.journal_db.get_open_trades", return_value=[]), \
             patch("journal.journal_db.get_closed_trades", return_value=[]):
            res = run_weekly_opportunity_analysis("2026-08-16", notify_telegram=False)
            assert "metric_1_filter_precision" in res
            assert "metric_2_selection_delta" in res
            assert "metric_3_execution_delta" in res
