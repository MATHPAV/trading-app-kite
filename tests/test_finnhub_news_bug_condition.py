"""
Bug Condition Tests — Indian Stock News Fix

These tests verify the expected behavior for auth failures, staleness, and health status.

Run:
    pytest tests/test_finnhub_news_bug_condition.py -v
"""

import logging
from datetime import datetime, timedelta
from email.utils import format_datetime
from unittest.mock import MagicMock, patch

import pytest


class TestIndianAPIAuth401:
    """IndianAPI returns 401 → ERROR log with auth-specific message."""

    def test_401_logs_error_with_auth_message(self, monkeypatch, caplog):
        monkeypatch.setenv("INDIAN_API_KEY", "expired_key")

        import news.finnhub_client as mod
        monkeypatch.setattr(mod, "_last_call_time", 0.0)

        mock_resp = MagicMock()
        mock_resp.status_code = 401

        with patch("news.finnhub_client.requests.get", return_value=mock_resp):
            with caplog.at_level(logging.DEBUG, logger="news.finnhub_client"):
                result = mod.get_stock_news("HIRECT")

        assert result == []
        error_records = [r for r in caplog.records if r.levelno == logging.ERROR]
        assert len(error_records) > 0, (
            f"Expected ERROR log for 401, got: {[(r.levelname, r.message) for r in caplog.records]}"
        )
        error_messages = " ".join(r.message for r in error_records)
        assert "authentication failed" in error_messages.lower()


class TestIndianAPIAuth403:
    """IndianAPI returns 403 → ERROR log with auth-specific message."""

    def test_403_logs_error_with_auth_message(self, monkeypatch, caplog):
        monkeypatch.setenv("INDIAN_API_KEY", "invalid_key")

        import news.finnhub_client as mod
        monkeypatch.setattr(mod, "_last_call_time", 0.0)

        mock_resp = MagicMock()
        mock_resp.status_code = 403

        with patch("news.finnhub_client.requests.get", return_value=mock_resp):
            with caplog.at_level(logging.DEBUG, logger="news.finnhub_client"):
                result = mod.get_stock_news("MOTHERSON")

        assert result == []
        error_records = [r for r in caplog.records if r.levelno == logging.ERROR]
        assert len(error_records) > 0
        error_messages = " ".join(r.message for r in error_records)
        auth_keywords = ["authentication", "auth", "expired", "invalid", "forbidden"]
        has_auth_keyword = any(kw in error_messages.lower() for kw in auth_keywords)
        assert has_auth_keyword


class TestRSSStalenessFiltering:
    """RSS entries older than 2h are filtered out."""

    def test_stale_entries_excluded(self):
        from datetime import timezone
        stale_time = datetime.now(tz=timezone.utc) - timedelta(hours=25)
        stale_published = format_datetime(stale_time)

        mock_feed = MagicMock()
        mock_feed.bozo = False
        mock_feed.feed = {"title": "Economic Times Markets"}
        mock_feed.entries = [
            {"title": "Old market news from 25 hours ago", "link": "http://example.com/old1", "published": stale_published},
            {"title": "Another stale headline", "link": "http://example.com/old2", "published": stale_published},
        ]

        with patch("news.macro_news.feedparser.parse", return_value=mock_feed):
            from news.macro_news import get_macro_headlines
            results = get_macro_headlines(limit=10)

        assert len(results) == 0


class TestAggregatorStatusField:
    """Aggregator response contains `status` field with source health."""

    def test_response_contains_status_field(self, monkeypatch):
        from datetime import timezone
        monkeypatch.setenv("INDIAN_API_KEY", "expired_key")

        import news.finnhub_client as mod
        monkeypatch.setattr(mod, "_last_call_time", 0.0)

        mock_resp = MagicMock()
        mock_resp.status_code = 403

        stale_time = datetime.now(tz=timezone.utc) - timedelta(hours=5)
        stale_published = format_datetime(stale_time)

        mock_feed = MagicMock()
        mock_feed.bozo = False
        mock_feed.feed = {"title": "Economic Times Markets"}
        mock_feed.entries = [
            {"title": "Stale macro headline", "link": "http://example.com/stale", "published": stale_published},
        ]

        with patch("news.finnhub_client.requests.get", return_value=mock_resp):
            with patch("news.macro_news.feedparser.parse", return_value=mock_feed):
                from news.live_news_aggregator import LiveNewsAggregator
                aggregator = LiveNewsAggregator()
                result = aggregator.get_prioritized_news(
                    open_positions=[{"symbol": "HIRECT"}],
                    watchlist={"MOTHERSON": {}},
                    limit_total=16,
                )

        assert "status" in result
        status = result["status"]
        assert isinstance(status, dict)
