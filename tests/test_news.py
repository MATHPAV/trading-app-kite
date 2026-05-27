"""
Tests for the News Integration module (Task 6).

All tests use mocked HTTP calls — no real API requests.

Run:
    pytest tests/test_news.py -v
"""

from unittest.mock import MagicMock, patch

import pytest


# ---------------------------------------------------------------------------
# Finnhub tests
# ---------------------------------------------------------------------------


class TestFinnhubClient:
    def test_returns_headlines(self, monkeypatch):
        """Successful API call returns formatted headlines."""
        monkeypatch.setenv("FINNHUB_API_KEY", "test_key")

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = [
            {"headline": "Reliance Q4 beats estimates", "source": "ET", "datetime": "2026-05-25", "url": "http://x"},
            {"headline": "Reliance expands retail", "source": "Mint", "datetime": "2026-05-24", "url": "http://y"},
            {"headline": "Reliance AGM date set", "source": "BS", "datetime": "2026-05-23", "url": "http://z"},
        ]

        with patch("news.finnhub_client.requests.get", return_value=mock_resp):
            from news.finnhub_client import get_stock_news
            results = get_stock_news("RELIANCE", limit=3)

        assert len(results) == 3
        assert results[0]["headline"] == "Reliance Q4 beats estimates"
        assert results[0]["source"] == "ET"

    def test_returns_empty_on_api_failure(self, monkeypatch):
        """500 error returns [] without raising."""
        monkeypatch.setenv("FINNHUB_API_KEY", "test_key")

        mock_resp = MagicMock()
        mock_resp.status_code = 500

        with patch("news.finnhub_client.requests.get", return_value=mock_resp):
            from news.finnhub_client import get_stock_news
            results = get_stock_news("RELIANCE")

        assert results == []

    def test_returns_empty_on_missing_key(self, monkeypatch):
        """No API key → returns [] without calling API."""
        monkeypatch.setenv("FINNHUB_API_KEY", "")

        import news.finnhub_client as mod
        monkeypatch.setattr(mod, "FINNHUB_API_KEY", "")

        with patch("news.finnhub_client.requests.get") as mock_get:
            results = mod.get_stock_news("RELIANCE")

        assert results == []
        mock_get.assert_not_called()

    def test_symbol_converted_to_ns(self, monkeypatch):
        """RELIANCE → RELIANCE.NS in the API call."""
        monkeypatch.setenv("FINNHUB_API_KEY", "test_key")

        import news.finnhub_client as mod
        monkeypatch.setattr(mod, "FINNHUB_API_KEY", "test_key")

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = []

        with patch("news.finnhub_client.requests.get", return_value=mock_resp) as mock_get:
            mod.get_stock_news("RELIANCE")

        call_kwargs = mock_get.call_args
        params = call_kwargs.kwargs.get("params") or call_kwargs[1].get("params")
        assert params["symbol"] == "RELIANCE.NS"


# ---------------------------------------------------------------------------
# NSE Announcements tests
# ---------------------------------------------------------------------------


class TestNSEAnnouncements:
    def test_returns_announcements(self):
        """Successful API call returns formatted announcements."""
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = [
            {"subject": "Board Meeting Outcome", "body": "Details...", "date": "2026-05-25"},
            {"subject": "Dividend Declaration", "body": "Rs 10/share", "date": "2026-05-20"},
        ]

        with patch("news.nse_announcements.requests.get", return_value=mock_resp):
            from news.nse_announcements import get_announcements
            results = get_announcements("RELIANCE")

        assert len(results) == 2
        assert results[0]["subject"] == "Board Meeting Outcome"

    def test_returns_empty_on_failure(self):
        """Network error returns [] without raising."""
        with patch("news.nse_announcements.requests.get", side_effect=Exception("timeout")):
            from news.nse_announcements import get_announcements
            results = get_announcements("RELIANCE")

        assert results == []


# ---------------------------------------------------------------------------
# Macro News tests
# ---------------------------------------------------------------------------


class TestMacroNews:
    def test_fetches_from_both_feeds(self):
        """Both ET and Google News RSS feeds are called."""
        mock_feed = MagicMock()
        mock_feed.bozo = False
        mock_feed.entries = [
            {"title": "Nifty hits all-time high", "link": "http://x", "published": "2026-05-26"},
        ]
        mock_feed.feed = {"title": "ET Markets"}

        with patch("news.macro_news.feedparser.parse", return_value=mock_feed) as mock_parse:
            from news.macro_news import get_macro_headlines
            results = get_macro_headlines(limit=5)

        # feedparser.parse should be called twice (ET + Google)
        assert mock_parse.call_count == 2

    def test_returns_empty_on_failure(self):
        """feedparser error returns [] without raising."""
        with patch("news.macro_news.feedparser.parse", side_effect=Exception("parse error")):
            from news.macro_news import get_macro_headlines
            results = get_macro_headlines()

        assert results == []


# ---------------------------------------------------------------------------
# get_all_news integration tests
# ---------------------------------------------------------------------------


class TestGetAllNews:
    def test_combines_all_sources(self, monkeypatch):
        """get_all_news returns combined output from all three sources."""
        monkeypatch.setenv("FINNHUB_API_KEY", "test_key")

        import news.finnhub_client as fc
        monkeypatch.setattr(fc, "FINNHUB_API_KEY", "test_key")

        mock_finnhub_resp = MagicMock()
        mock_finnhub_resp.status_code = 200
        mock_finnhub_resp.json.return_value = [
            {"headline": "Stock news", "source": "ET", "datetime": "2026-05-26", "url": ""},
        ]

        mock_nse_resp = MagicMock()
        mock_nse_resp.status_code = 200
        mock_nse_resp.json.return_value = [
            {"subject": "Board meeting", "body": "", "date": "2026-05-25"},
        ]

        mock_feed = MagicMock()
        mock_feed.bozo = False
        mock_feed.entries = [
            {"title": "Macro headline", "link": "", "published": "2026-05-26"},
        ]
        mock_feed.feed = {"title": "ET"}

        with patch("news.finnhub_client.requests.get", return_value=mock_finnhub_resp):
            with patch("news.nse_announcements.requests.get", return_value=mock_nse_resp):
                with patch("news.macro_news.feedparser.parse", return_value=mock_feed):
                    from news import get_all_news
                    result = get_all_news("RELIANCE")

        assert "NEWS (last 7 days):" in result
        assert "NSE ANNOUNCEMENTS:" in result
        assert "MACRO NEWS:" in result

    def test_partial_on_one_failure(self, monkeypatch):
        """If one source fails, others still returned."""
        monkeypatch.setenv("FINNHUB_API_KEY", "test_key")

        import news.finnhub_client as fc
        monkeypatch.setattr(fc, "FINNHUB_API_KEY", "test_key")

        # Finnhub fails with network error
        mock_finnhub_get = MagicMock(side_effect=Exception("connection timeout"))

        # NSE succeeds
        mock_nse_resp = MagicMock()
        mock_nse_resp.status_code = 200
        mock_nse_resp.json.return_value = [
            {"subject": "Board meeting", "body": "", "date": "2026-05-25"},
        ]

        def mock_requests_get(*args, **kwargs):
            url = args[0] if args else kwargs.get("url", "")
            if "finnhub" in url:
                raise Exception("connection timeout")
            return mock_nse_resp

        # Macro succeeds
        mock_feed = MagicMock()
        mock_feed.bozo = False
        mock_feed.entries = [{"title": "Macro", "link": "", "published": ""}]
        mock_feed.feed = {"title": "ET"}

        with patch("news.finnhub_client.requests.get", side_effect=Exception("fail")):
            with patch("news.nse_announcements.requests.get", return_value=mock_nse_resp):
                with patch("news.macro_news.feedparser.parse", return_value=mock_feed):
                    from news import get_all_news
                    result = get_all_news("RELIANCE")

        # Finnhub failed → default text, but NSE and macro present
        assert "No recent news found" in result or "NEWS:" in result
        assert "NSE ANNOUNCEMENTS:" in result
        assert "MACRO NEWS:" in result
        # NSE content should be present
        assert "Board meeting" in result


# ---------------------------------------------------------------------------
# Format tests
# ---------------------------------------------------------------------------


class TestFormatForPrompt:
    def test_empty_list_returns_default(self):
        """Empty list → default 'no news' message."""
        from news.finnhub_client import format_for_prompt as fmt_finnhub
        from news.nse_announcements import format_for_prompt as fmt_nse
        from news.macro_news import format_for_prompt as fmt_macro

        assert "No recent news found" in fmt_finnhub([])
        assert "None" in fmt_nse([])
        assert "No macro headlines" in fmt_macro([])


# ---------------------------------------------------------------------------
# Prompt builder integration
# ---------------------------------------------------------------------------


class TestNewsInPromptBuilder:
    def test_news_in_user_message_not_system(self):
        """News context must appear in user message, not system block."""
        from scanner.prompt_builder import build_haiku_prompt

        messages = build_haiku_prompt(
            symbol="RELIANCE",
            stock_data={"close": 2847.5},
            rag_chunks=["chunk1"],
            market_context="Nifty BULLISH",
            news_context="NEWS: Reliance Q4 beats estimates",
        )

        # System block should NOT contain news
        system_text = messages[0]["content"][0]["text"]
        assert "Reliance Q4" not in system_text

        # User message SHOULD contain news
        user_text = messages[1]["content"]
        assert "Reliance Q4 beats estimates" in user_text
