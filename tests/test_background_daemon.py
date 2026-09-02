"""
Unit & Integration Tests for Resilient Background Alert Daemon
"""

import pytest
from unittest.mock import MagicMock, patch
from monitor.background_alert_daemon import (
    get_daemon_status,
    format_position_digest,
    dispatch_position_digest,
    evaluate_alerts,
    _FIRED_ALERTS,
    _DAEMON_STATUS,
)


@pytest.fixture(autouse=True)
def clear_fired_alerts():
    """Clear in-memory deduplication set before each test."""
    _FIRED_ALERTS.clear()
    yield
    _FIRED_ALERTS.clear()


def test_daemon_status_reporting():
    status = get_daemon_status()
    assert isinstance(status, dict)
    assert "is_alive" in status
    assert "auth_status" in status
    assert "alerts_sent_today" in status
    assert "open_positions_count" in status


def test_format_position_digest():
    mock_handler = MagicMock()
    mock_handler.get_quote.return_value = {"ltp": 505.0}

    open_trades = [
        {"symbol": "JUBLFOOD", "entry_price": 499.0, "sl": 495.0, "t1": 512.0}
    ]

    msg = format_position_digest(open_trades, mock_handler, "Test Digest")
    assert "Test Digest" in msg
    assert "JUBLFOOD" in msg
    assert "₹505.00" in msg
    assert "₹499.00" in msg
    assert "+1.20%" in msg


def test_dispatch_position_digest_with_trades(monkeypatch):
    mock_handler = MagicMock()
    mock_handler.get_quote.return_value = {"ltp": 1420.0}

    monkeypatch.setattr("monitor.background_alert_daemon.get_open_trades", lambda: [
        {"symbol": "MEDANTA", "entry_price": 1400.0, "sl": 1350.0, "t1": 1500.0}
    ])

    sent_messages = []
    monkeypatch.setattr("monitor.background_alert_daemon.send_message", lambda text: sent_messages.append(text) or True)

    result = dispatch_position_digest(mock_handler, "Mid-Day Digest")
    assert result is True
    assert len(sent_messages) == 1
    assert "MEDANTA" in sent_messages[0]
    assert "Mid-Day Digest" in sent_messages[0]


def test_dispatch_position_digest_no_trades(monkeypatch):
    mock_handler = MagicMock()
    monkeypatch.setattr("monitor.background_alert_daemon.get_open_trades", lambda: [])

    result = dispatch_position_digest(mock_handler)
    assert result is False


def test_evaluate_alerts_sl_breach(monkeypatch):
    mock_handler = MagicMock()
    mock_handler.get_quote.return_value = {"ltp": 490.0}  # Below SL 495.0

    monkeypatch.setattr("monitor.background_alert_daemon.get_open_trades", lambda: [
        {"symbol": "JUBLFOOD", "entry_price": 500.0, "sl": 495.0, "t1": 520.0}
    ])
    monkeypatch.setattr("monitor.background_alert_daemon.get_sonnet_watchlist", lambda: [])

    sent_messages = []
    monkeypatch.setattr("monitor.background_alert_daemon.send_message", lambda text: sent_messages.append(text) or True)

    sent_count = evaluate_alerts(mock_handler)
    assert sent_count == 1
    assert len(sent_messages) == 1
    assert "STOP-LOSS HIT" in sent_messages[0] or "SL" in sent_messages[0]
    assert "JUBLFOOD" in sent_messages[0]

    # Second pass should deduplicate and not resend
    sent_count_2 = evaluate_alerts(mock_handler)
    assert sent_count_2 == 0


def test_evaluate_alerts_t1_approaching(monkeypatch):
    mock_handler = MagicMock()
    # T1 is 100.0, LTP is 99.5 (0.5% away)
    mock_handler.get_quote.return_value = {"ltp": 99.5}

    monkeypatch.setattr("monitor.background_alert_daemon.get_open_trades", lambda: [
        {"symbol": "ABC", "entry_price": 90.0, "sl": 85.0, "t1": 100.0}
    ])
    monkeypatch.setattr("monitor.background_alert_daemon.get_sonnet_watchlist", lambda: [])

    sent_messages = []
    monkeypatch.setattr("monitor.background_alert_daemon.send_message", lambda text: sent_messages.append(text) or True)

    sent_count = evaluate_alerts(mock_handler)
    assert sent_count == 1
    assert "TARGET 1 APPROACHING" in sent_messages[0]
    assert "ABC" in sent_messages[0]


def test_evaluate_alerts_watchlist_entry(monkeypatch):
    mock_handler = MagicMock()
    # Recommended Entry: 200.0, CMP: 200.5 (within 0.25%)
    mock_handler.get_quote.return_value = {"ltp": 200.5}

    monkeypatch.setattr("monitor.background_alert_daemon.get_open_trades", lambda: [])
    monkeypatch.setattr("monitor.background_alert_daemon.get_sonnet_watchlist", lambda: [
        {"symbol": "TCS", "entry": 200.0, "sl": 190.0, "t1": 220.0, "score": 8}
    ])

    sent_messages = []
    monkeypatch.setattr("monitor.background_alert_daemon.send_message", lambda text: sent_messages.append(text) or True)

    sent_count = evaluate_alerts(mock_handler)
    assert sent_count == 1
    assert "ENTRY ZONE ALERT" in sent_messages[0]
    assert "TCS" in sent_messages[0]
