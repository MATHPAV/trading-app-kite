"""
Tests for the Alerts module (Task 8).

All tests mock HTTP calls — no real Telegram or network requests.

Run:
    pytest tests/test_alerts.py -v
"""

import time
from unittest.mock import MagicMock, patch

import pytest


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def clear_cooldowns():
    """Reset cooldowns before each test."""
    from alerts.event_alerts import reset_all_cooldowns
    reset_all_cooldowns()
    yield
    reset_all_cooldowns()


def _make_tick_buffer(prices: list[float], volume: int = 100000) -> list[dict]:
    """Build a tick buffer from a list of prices."""
    return [{"price": p, "volume": volume, "timestamp": ""} for p in prices]


# ---------------------------------------------------------------------------
# telegram_bot tests
# ---------------------------------------------------------------------------


class TestTelegramBot:
    def test_send_message_returns_true_on_success(self, monkeypatch):
        import alerts.telegram_bot as bot
        monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "test_token")
        monkeypatch.setenv("TELEGRAM_CHAT_ID", "12345")

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"ok": True}

        with patch("alerts.telegram_bot.requests.post", return_value=mock_resp):
            result = bot.send_message("Hello")

        assert result is True

    def test_send_message_returns_false_on_failure(self, monkeypatch):
        import alerts.telegram_bot as bot
        monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "test_token")
        monkeypatch.setenv("TELEGRAM_CHAT_ID", "12345")

        mock_resp = MagicMock()
        mock_resp.status_code = 500

        with patch("alerts.telegram_bot.requests.post", return_value=mock_resp):
            result = bot.send_message("Hello")

        assert result is False

    def test_send_message_returns_false_when_not_configured(self):
        import alerts.telegram_bot as bot
        with patch("alerts.telegram_bot._get_credentials", return_value=("", "")):
            result = bot.send_message("Hello")
            assert result is False

    def test_is_configured_true_when_both_set(self):
        import alerts.telegram_bot as bot
        with patch("alerts.telegram_bot._get_credentials", return_value=("token", "12345")):
            assert bot.is_configured() is True

    def test_is_configured_false_when_token_missing(self):
        import alerts.telegram_bot as bot
        with patch("alerts.telegram_bot._get_credentials", return_value=("", "12345")):
            assert bot.is_configured() is False


# ---------------------------------------------------------------------------
# event_alerts tests
# ---------------------------------------------------------------------------


class TestEventAlerts:
    def test_strong_signal_rising_price_rising_volume(self):
        from alerts.event_alerts import check_entry_alert

        # Rising prices, high volume (> 1.2x)
        ticks = _make_tick_buffer(
            [2840, 2842, 2844, 2846, 2848, 2850, 2852, 2854, 2856, 2858],
            volume=200000,  # High volume per tick
        )

        alert = check_entry_alert(
            symbol="RELIANCE",
            cmp=2858.0,
            entry=2860.0,  # within 0.5%
            tick_buffer=ticks,
            avg_volume=5_000_000,  # avg daily volume
        )

        assert alert is not None
        assert alert.signal == "Strong"
        assert alert.direction == "Rising"

    def test_caution_signal_rising_price_falling_volume(self):
        from alerts.event_alerts import check_entry_alert

        # Rising prices, low volume (< 0.8x)
        ticks = _make_tick_buffer(
            [2840, 2842, 2844, 2846, 2848, 2850, 2852, 2854, 2856, 2858],
            volume=5000,  # Very low volume
        )

        alert = check_entry_alert(
            symbol="RELIANCE",
            cmp=2858.0,
            entry=2860.0,
            tick_buffer=ticks,
            avg_volume=5_000_000,
        )

        assert alert is not None
        assert alert.signal == "Caution"
        assert alert.direction == "Rising"

    def test_warning_signal_falling_price_rising_volume(self):
        from alerts.event_alerts import check_entry_alert

        # Falling prices, high volume
        ticks = _make_tick_buffer(
            [2870, 2868, 2866, 2864, 2862, 2860, 2858, 2856, 2854, 2852],
            volume=200000,
        )

        alert = check_entry_alert(
            symbol="RELIANCE",
            cmp=2852.0,
            entry=2860.0,
            tick_buffer=ticks,
            avg_volume=5_000_000,
        )

        assert alert is not None
        assert alert.signal == "Warning"
        assert alert.direction == "Falling"

    def test_neutral_signal_falling_price_falling_volume(self):
        from alerts.event_alerts import check_entry_alert

        # Falling prices, low volume
        ticks = _make_tick_buffer(
            [2870, 2868, 2866, 2864, 2862, 2860, 2858, 2856, 2854, 2852],
            volume=5000,
        )

        alert = check_entry_alert(
            symbol="RELIANCE",
            cmp=2852.0,
            entry=2860.0,
            tick_buffer=ticks,
            avg_volume=5_000_000,
        )

        assert alert is not None
        assert alert.signal == "Neutral"
        assert alert.direction == "Falling"

    def test_no_alert_outside_proximity(self):
        from alerts.event_alerts import check_entry_alert

        # CMP is 5% away from entry — outside 0.5% threshold
        ticks = _make_tick_buffer([2700, 2705, 2710], volume=100000)

        alert = check_entry_alert(
            symbol="RELIANCE",
            cmp=2710.0,
            entry=2860.0,  # 5.6% away
            tick_buffer=ticks,
            avg_volume=5_000_000,
        )

        assert alert is None

    def test_cooldown_prevents_duplicate_alert(self):
        from alerts.event_alerts import check_entry_alert

        ticks = _make_tick_buffer([2855, 2856, 2857, 2858], volume=200000)

        # First call — should fire
        alert1 = check_entry_alert("RELIANCE", 2858.0, 2860.0, ticks, 5_000_000)
        assert alert1 is not None

        # Second call immediately — should be blocked by cooldown
        alert2 = check_entry_alert("RELIANCE", 2858.0, 2860.0, ticks, 5_000_000)
        assert alert2 is None

    def test_cooldown_expires_after_30_min(self, monkeypatch):
        from alerts import event_alerts

        ticks = _make_tick_buffer([2855, 2856, 2857, 2858], volume=200000)

        # First call fires
        alert1 = event_alerts.check_entry_alert("RELIANCE", 2858.0, 2860.0, ticks, 5_000_000)
        assert alert1 is not None

        # Simulate 31 minutes passing
        event_alerts._cooldowns["RELIANCE"] = time.time() - 1900

        # Should fire again
        alert2 = event_alerts.check_entry_alert("RELIANCE", 2858.0, 2860.0, ticks, 5_000_000)
        assert alert2 is not None

    def test_sl_hit_returns_true_when_cmp_below_sl(self):
        from alerts.event_alerts import check_sl_hit

        assert check_sl_hit("RELIANCE", 2715.0, 2720.0) is True

    def test_target_hit_returns_t1_when_cmp_above_t1(self):
        from alerts.event_alerts import check_target_hit

        result = check_target_hit("RELIANCE", 2960.0, 2950.0, 3100.0)
        assert result == "T1"

    def test_target_hit_returns_t2_when_cmp_above_t2(self):
        from alerts.event_alerts import check_target_hit

        result = check_target_hit("RELIANCE", 3150.0, 2950.0, 3100.0)
        assert result == "T2"

    def test_sl_not_hit_returns_false(self):
        from alerts.event_alerts import check_sl_hit

        assert check_sl_hit("RELIANCE", 2800.0, 2720.0) is False


# ---------------------------------------------------------------------------
# scheduled_alerts tests
# ---------------------------------------------------------------------------


class TestScheduledAlerts:
    def test_morning_brief_formats_correctly(self):
        from alerts.scheduled_alerts import format_morning_brief

        results = [
            {
                "symbol": "RELIANCE",
                "recommendation": "Hold",
                "cmp": 2850.0,
                "reason": "Thesis intact.",
                "sl_approaching": False,
                "target_approaching": True,
                "updated_sl": 2720.0,
            },
        ]

        text = format_morning_brief(results, date_str="27 May 2026")

        assert "Morning Brief" in text
        assert "RELIANCE" in text
        assert "Hold" in text
        assert "🎯 Target approaching!" in text

    def test_morning_brief_returns_no_positions_when_empty(self):
        from alerts.scheduled_alerts import format_morning_brief

        text = format_morning_brief([], date_str="27 May 2026")
        assert "No open positions" in text

    def test_evening_summary_formats_correctly(self):
        from alerts.scheduled_alerts import format_evening_summary

        haiku = {
            "RELIANCE": {"verdict": "SONNET_REVIEW", "pattern": "Triangle", "score": 8},
            "INFY": {"verdict": "SONNET_REVIEW", "pattern": "Flag", "score": 6},
            "TCS": {"verdict": "SKIP", "pattern": "None", "score": 3},
        }
        sonnet = {
            "RELIANCE": {"verdict": "TAKE TRADE", "pattern": "Ascending Triangle", "score": 8.5},
            "INFY": {"verdict": "WAIT", "pattern": "Flag", "score": 6},
        }

        text = format_evening_summary(haiku, sonnet, portfolio_pnl=34200, date_str="27 May 2026")

        assert "EOD Summary" in text
        assert "Take Trade: 1" in text
        assert "Wait/Watch: 1" in text
        assert "RELIANCE" in text
        assert "+₹34,200" in text

    def test_evening_summary_counts_verdicts_correctly(self):
        from alerts.scheduled_alerts import format_evening_summary

        haiku = {
            "A": {"verdict": "SONNET_REVIEW", "pattern": "X", "score": 8},
            "B": {"verdict": "SONNET_REVIEW", "pattern": "Y", "score": 7},
            "C": {"verdict": "SONNET_REVIEW", "pattern": "Z", "score": 6},
            "D": {"verdict": "SKIP", "pattern": "W", "score": 2},
            "E": {"verdict": "SKIP", "pattern": "V", "score": 1},
        }
        sonnet = {
            "A": {"verdict": "TAKE TRADE", "pattern": "X", "score": 8},
            "B": {"verdict": "TAKE TRADE", "pattern": "Y", "score": 7},
            "C": {"verdict": "WAIT", "pattern": "Z", "score": 6},
        }

        text = format_evening_summary(haiku, sonnet, date_str="27 May 2026")

        assert "5 stocks" in text
        assert "Take Trade: 2" in text
        assert "Wait/Watch: 1" in text

