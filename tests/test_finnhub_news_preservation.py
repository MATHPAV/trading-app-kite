"""
Preservation property tests for Indian Stock News integration.

These tests verify working behavior that must NOT break.

Run:
    pytest tests/test_finnhub_news_preservation.py -v
"""

import logging
import time
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from unittest.mock import MagicMock, patch

import pytest


def _fresh_timestamp(minutes_ago: int = 30) -> str:
    """Return an RFC 2822 formatted timestamp that is recent (within staleness threshold)."""
    dt = datetime.now(tz=timezone.utc) - timedelta(minutes=minutes_ago)
    return format_datetime(dt)


# ---------------------------------------------------------------------------
# 2.2 — get_stock_news() with mocked 200 response returns formatted items
# ---------------------------------------------------------------------------


class TestGetStockNewsPreservation:
    """Verify get_stock_news() returns formatted items on 200 response."""

    def test_200_response_returns_formatted_items(self, monkeypatch):
        """Successful 200 response returns list of dicts with headline, source, datetime_str, url."""
        monkeypatch.setenv("INDIAN_API_KEY", "test_key_valid")

        import news.finnhub_client as mod
        monkeypatch.setattr(mod, "_last_call_time", 0.0)

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "recentNews": [
                {
                    "headline": "TCS Q4 profit rises 12%",
                    "date": "2026-05-20T10:00:00+0000",
                    "url": "https://example.com/tcs-q4",
                },
                {
                    "headline": "TCS wins $500M deal",
                    "date": "2026-05-19T08:00:00+0000",
                    "url": "https://example.com/tcs-deal",
                },
            ]
        }

        with patch("news.finnhub_client.requests.get", return_value=mock_resp):
            results = mod.get_stock_news("TCS", limit=3)

        assert len(results) == 2
        for item in results:
            assert "headline" in item
            assert "source" in item
            assert "datetime_str" in item
            assert "url" in item

        assert results[0]["headline"] == "TCS Q4 profit rises 12%"
        assert results[0]["source"] == "LiveMint"
        assert results[0]["datetime_str"] == "2026-05-20T10:00:00+0000"
        assert results[0]["url"] == "https://example.com/tcs-q4"

    def test_200_response_respects_limit(self, monkeypatch):
        """Limit parameter caps the number of returned items."""
        monkeypatch.setenv("INDIAN_API_KEY", "test_key_valid")

        import news.finnhub_client as mod
        monkeypatch.setattr(mod, "_last_call_time", 0.0)

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "recentNews": [
                {"headline": f"News {i}", "date": "2026-05-20", "url": ""}
                for i in range(10)
            ]
        }

        with patch("news.finnhub_client.requests.get", return_value=mock_resp):
            results = mod.get_stock_news("INFY", limit=2)

        assert len(results) == 2

    def test_200_empty_news_returns_empty(self, monkeypatch):
        """200 response with empty recentNews returns []."""
        monkeypatch.setenv("INDIAN_API_KEY", "test_key_valid")

        import news.finnhub_client as mod
        monkeypatch.setattr(mod, "_last_call_time", 0.0)

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"recentNews": []}

        with patch("news.finnhub_client.requests.get", return_value=mock_resp):
            results = mod.get_stock_news("INFY")

        assert results == []

    def test_rate_limiting_enforced(self, monkeypatch):
        """Rate limiting sleeps when calls are too close together."""
        monkeypatch.setenv("INDIAN_API_KEY", "test_key_valid")

        import news.finnhub_client as mod
        monkeypatch.setattr(mod, "_last_call_time", time.time())

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"recentNews": []}

        with patch("news.finnhub_client.requests.get", return_value=mock_resp):
            with patch("news.finnhub_client.time.sleep") as mock_sleep:
                mod.get_stock_news("RELIANCE")

        mock_sleep.assert_called_once()
        sleep_duration = mock_sleep.call_args[0][0]
        assert 0 < sleep_duration <= 1.0


# ---------------------------------------------------------------------------
# 2.3 — get_macro_headlines() with fresh RSS entries returns deduplicated, sorted results
# ---------------------------------------------------------------------------


class TestGetMacroHeadlinesPreservation:
    """Verify get_macro_headlines() deduplicates and sorts fresh entries."""

    def test_deduplicates_by_title(self):
        """Duplicate titles across feeds are removed."""
        fresh_pub_1 = _fresh_timestamp(10)
        fresh_pub_2 = _fresh_timestamp(20)
        fresh_pub_3 = _fresh_timestamp(5)

        mock_feed_et = MagicMock()
        mock_feed_et.bozo = False
        mock_feed_et.entries = [
            {"title": "Nifty hits 25000", "link": "http://et.com/1", "published": fresh_pub_1},
            {"title": "RBI holds rate", "link": "http://et.com/2", "published": fresh_pub_2},
        ]
        mock_feed_et.feed = {"title": "ET Markets"}

        mock_feed_google = MagicMock()
        mock_feed_google.bozo = False
        mock_feed_google.entries = [
            {"title": "Nifty hits 25000", "link": "http://google.com/1", "published": fresh_pub_1},
            {"title": "Sensex rallies 500 points", "link": "http://google.com/2", "published": fresh_pub_3},
        ]
        mock_feed_google.feed = {"title": "Google News"}

        def mock_parse(url):
            if "economictimes" in url:
                return mock_feed_et
            return mock_feed_google

        with patch("news.macro_news.feedparser.parse", side_effect=mock_parse):
            from news.macro_news import get_macro_headlines
            results = get_macro_headlines(limit=10)

        titles = [r["title"] for r in results]
        assert len(titles) == 3
        assert len(set(t.lower() for t in titles)) == 3

    def test_sorted_by_published_descending(self):
        """Results are sorted by published date descending."""
        fresh_pub_oldest = _fresh_timestamp(90)
        fresh_pub_newest = _fresh_timestamp(5)
        fresh_pub_middle = _fresh_timestamp(45)

        mock_feed_et = MagicMock()
        mock_feed_et.bozo = False
        mock_feed_et.entries = [
            {"title": "Older news", "link": "http://et.com/1", "published": fresh_pub_oldest},
            {"title": "Newest news", "link": "http://et.com/2", "published": fresh_pub_newest},
        ]
        mock_feed_et.feed = {"title": "ET Markets"}

        mock_feed_google = MagicMock()
        mock_feed_google.bozo = False
        mock_feed_google.entries = [
            {"title": "Middle news", "link": "http://google.com/1", "published": fresh_pub_middle},
        ]
        mock_feed_google.feed = {"title": "Google News"}

        def mock_parse(url):
            if "economictimes" in url:
                return mock_feed_et
            return mock_feed_google

        with patch("news.macro_news.feedparser.parse", side_effect=mock_parse):
            from news.macro_news import get_macro_headlines
            results = get_macro_headlines(limit=10)

        published_dates = [r["published"] for r in results]
        assert published_dates == sorted(published_dates, reverse=True)

    def test_respects_limit(self):
        """Limit parameter caps the number of returned items."""
        mock_feed = MagicMock()
        mock_feed.bozo = False
        mock_feed.entries = [
            {"title": f"News {i}", "link": f"http://x.com/{i}", "published": _fresh_timestamp(10 + i)}
            for i in range(8)
        ]
        mock_feed.feed = {"title": "ET Markets"}

        with patch("news.macro_news.feedparser.parse", return_value=mock_feed):
            from news.macro_news import get_macro_headlines
            results = get_macro_headlines(limit=3)

        assert len(results) == 3

    def test_returns_correct_fields(self):
        """Each result has title, source, published, url fields."""
        mock_feed = MagicMock()
        mock_feed.bozo = False
        mock_feed.entries = [
            {"title": "Market update", "link": "http://et.com/1", "published": _fresh_timestamp(15)},
        ]
        mock_feed.feed = {"title": "ET Markets"}

        with patch("news.macro_news.feedparser.parse", return_value=mock_feed):
            from news.macro_news import get_macro_headlines
            results = get_macro_headlines(limit=5)

        assert len(results) >= 1
        for item in results:
            assert "title" in item
            assert "source" in item
            assert "published" in item
            assert "url" in item


# ---------------------------------------------------------------------------
# 2.4 — LiveNewsAggregator.get_prioritized_news() categorizes into correct tiers
# ---------------------------------------------------------------------------


class TestLiveNewsAggregatorPreservation:
    """Verify get_prioritized_news() categorizes items into correct tiers."""

    def test_returns_all_four_tiers(self, monkeypatch):
        """Response contains tier1_critical, tier2_positions, tier3_watchlist, tier4_general."""
        monkeypatch.setenv("INDIAN_API_KEY", "test_key_valid")

        import news.finnhub_client as fc_mod
        monkeypatch.setattr(fc_mod, "_last_call_time", 0.0)

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "recentNews": [
                {"headline": "RELIANCE earnings beat", "date": "2026-05-26", "url": ""},
            ]
        }

        mock_feed = MagicMock()
        mock_feed.bozo = False
        mock_feed.entries = [
            {"title": "General market update", "link": "http://x.com", "published": _fresh_timestamp(15)},
        ]
        mock_feed.feed = {"title": "ET Markets"}

        with patch("news.finnhub_client.requests.get", return_value=mock_resp):
            with patch("news.macro_news.feedparser.parse", return_value=mock_feed):
                from news.live_news_aggregator import LiveNewsAggregator
                aggregator = LiveNewsAggregator()
                result = aggregator.get_prioritized_news(
                    open_positions=[{"symbol": "RELIANCE"}],
                    watchlist={"INFY": {}},
                )

        assert "tier1_critical" in result
        assert "tier2_positions" in result
        assert "tier3_watchlist" in result
        assert "tier4_general" in result

    def test_critical_keywords_go_to_tier1(self, monkeypatch):
        """News with critical keywords (RBI, market crash) goes to tier1_critical."""
        monkeypatch.setenv("INDIAN_API_KEY", "test_key_valid")

        import news.finnhub_client as fc_mod
        monkeypatch.setattr(fc_mod, "_last_call_time", 0.0)

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"recentNews": []}

        mock_feed = MagicMock()
        mock_feed.bozo = False
        mock_feed.entries = [
            {"title": "RBI rate cut causes market crash fears", "link": "http://x.com", "published": _fresh_timestamp(10)},
        ]
        mock_feed.feed = {"title": "ET Markets"}

        with patch("news.finnhub_client.requests.get", return_value=mock_resp):
            with patch("news.macro_news.feedparser.parse", return_value=mock_feed):
                from news.live_news_aggregator import LiveNewsAggregator
                aggregator = LiveNewsAggregator()
                result = aggregator.get_prioritized_news(
                    open_positions=[],
                    watchlist={},
                )

        assert len(result["tier1_critical"]) >= 1
        assert "rbi" in result["tier1_critical"][0]["title"].lower()

    def test_position_news_goes_to_tier2(self, monkeypatch):
        """News related to open positions goes to tier2_positions."""
        monkeypatch.setenv("INDIAN_API_KEY", "test_key_valid")

        import news.finnhub_client as fc_mod
        monkeypatch.setattr(fc_mod, "_last_call_time", 0.0)

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "recentNews": [
                {"headline": "RELIANCE expands retail operations", "date": "2026-05-26", "url": ""},
            ]
        }

        mock_feed = MagicMock()
        mock_feed.bozo = False
        mock_feed.entries = []
        mock_feed.feed = {"title": "ET Markets"}

        with patch("news.finnhub_client.requests.get", return_value=mock_resp):
            with patch("news.macro_news.feedparser.parse", return_value=mock_feed):
                from news.live_news_aggregator import LiveNewsAggregator
                aggregator = LiveNewsAggregator()
                result = aggregator.get_prioritized_news(
                    open_positions=[{"symbol": "RELIANCE"}],
                    watchlist={},
                )

        assert len(result["tier2_positions"]) >= 1

    def test_watchlist_news_goes_to_tier3(self, monkeypatch):
        """News related to watchlist stocks goes to tier3_watchlist."""
        monkeypatch.setenv("INDIAN_API_KEY", "test_key_valid")

        import news.finnhub_client as fc_mod
        monkeypatch.setattr(fc_mod, "_last_call_time", 0.0)

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "recentNews": [
                {"headline": "INFY announces new partnership", "date": "2026-05-26", "url": ""},
            ]
        }

        mock_feed = MagicMock()
        mock_feed.bozo = False
        mock_feed.entries = []
        mock_feed.feed = {"title": "ET Markets"}

        with patch("news.finnhub_client.requests.get", return_value=mock_resp):
            with patch("news.macro_news.feedparser.parse", return_value=mock_feed):
                from news.live_news_aggregator import LiveNewsAggregator
                aggregator = LiveNewsAggregator()
                result = aggregator.get_prioritized_news(
                    open_positions=[],
                    watchlist={"INFY": {}},
                )

        assert len(result["tier3_watchlist"]) >= 1

    def test_tier_limits_enforced(self, monkeypatch):
        """Per-tier limits are enforced (tier1: 3, tier2: 5, tier3: 5, tier4: 3)."""
        monkeypatch.setenv("INDIAN_API_KEY", "test_key_valid")

        import news.finnhub_client as fc_mod
        monkeypatch.setattr(fc_mod, "_last_call_time", 0.0)

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"recentNews": []}

        mock_feed = MagicMock()
        mock_feed.bozo = False
        mock_feed.entries = [
            {"title": f"Market crash fears grow amid recession {i}", "link": f"http://x.com/{i}", "published": _fresh_timestamp(10 + i)}
            for i in range(10)
        ]
        mock_feed.feed = {"title": "ET Markets"}

        with patch("news.finnhub_client.requests.get", return_value=mock_resp):
            with patch("news.macro_news.feedparser.parse", return_value=mock_feed):
                from news.live_news_aggregator import LiveNewsAggregator
                aggregator = LiveNewsAggregator()
                result = aggregator.get_prioritized_news(
                    open_positions=[],
                    watchlist={},
                )

        assert len(result["tier1_critical"]) <= 3
        assert len(result["tier2_positions"]) <= 5
        assert len(result["tier3_watchlist"]) <= 5
        assert len(result["tier4_general"]) <= 3


# ---------------------------------------------------------------------------
# 2.5 — Non-200/non-auth responses (500, 429) produce WARNING-level log (not ERROR)
# ---------------------------------------------------------------------------


class TestNon200WarningLogPreservation:
    """Verify non-200 responses (500, 429) produce WARNING log, not ERROR."""

    def test_500_produces_warning_not_error(self, monkeypatch, caplog):
        """HTTP 500 response logs at WARNING level, not ERROR."""
        monkeypatch.setenv("INDIAN_API_KEY", "test_key_valid")

        import news.finnhub_client as mod
        monkeypatch.setattr(mod, "_last_call_time", 0.0)

        mock_resp = MagicMock()
        mock_resp.status_code = 500

        with caplog.at_level(logging.DEBUG, logger="news.finnhub_client"):
            with patch("news.finnhub_client.requests.get", return_value=mock_resp):
                results = mod.get_stock_news("RELIANCE")

        assert results == []
        warning_logs = [r for r in caplog.records if r.levelno == logging.WARNING]
        assert len(warning_logs) >= 1
        assert "500" in warning_logs[0].message
        error_logs = [r for r in caplog.records if r.levelno == logging.ERROR]
        assert len(error_logs) == 0

    def test_429_produces_warning_not_error(self, monkeypatch, caplog):
        """HTTP 429 (rate limit) response logs at WARNING level, not ERROR."""
        monkeypatch.setenv("INDIAN_API_KEY", "test_key_valid")

        import news.finnhub_client as mod
        monkeypatch.setattr(mod, "_last_call_time", 0.0)

        mock_resp = MagicMock()
        mock_resp.status_code = 429

        with caplog.at_level(logging.DEBUG, logger="news.finnhub_client"):
            with patch("news.finnhub_client.requests.get", return_value=mock_resp):
                results = mod.get_stock_news("INFY")

        assert results == []
        warning_logs = [r for r in caplog.records if r.levelno == logging.WARNING]
        assert len(warning_logs) >= 1
        assert "429" in warning_logs[0].message
        error_logs = [r for r in caplog.records if r.levelno == logging.ERROR]
        assert len(error_logs) == 0

    def test_503_produces_warning_not_error(self, monkeypatch, caplog):
        """HTTP 503 (service unavailable) response logs at WARNING level, not ERROR."""
        monkeypatch.setenv("INDIAN_API_KEY", "test_key_valid")

        import news.finnhub_client as mod
        monkeypatch.setattr(mod, "_last_call_time", 0.0)

        mock_resp = MagicMock()
        mock_resp.status_code = 503

        with caplog.at_level(logging.DEBUG, logger="news.finnhub_client"):
            with patch("news.finnhub_client.requests.get", return_value=mock_resp):
                results = mod.get_stock_news("TCS")

        assert results == []
        warning_logs = [r for r in caplog.records if r.levelno == logging.WARNING]
        assert len(warning_logs) >= 1
        assert "503" in warning_logs[0].message
        error_logs = [r for r in caplog.records if r.levelno == logging.ERROR]
        assert len(error_logs) == 0
