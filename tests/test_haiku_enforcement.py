"""
Fixture tests for Haiku enforcement logic.

Tests the safety-critical paths:
1. Invalid reason_category → adjustment zeroed
2. Indicator vocabulary in reason → adjustment zeroed
3. Missing reason_category → adjustment zeroed
4. Boundary promotion blocked (non-NEWS/SECTOR category)
5. Boundary demotion allowed and flagged
6. Malformed JSON → graceful fallback
7. Valid adjustment passes through unchanged
8. Zero adjustment never triggers enforcement
"""

import json
import pytest
from unittest.mock import patch, MagicMock

import sys
sys.path.insert(0, ".")


@pytest.fixture(autouse=True)
def disable_groq(monkeypatch):
    """Force Anthropic path for all tests by disabling Groq."""
    monkeypatch.setattr("scanner.haiku_scanner._is_groq_available", lambda: False)


def _make_mock_response(result_dict: dict):
    """Create a mock Anthropic API response."""
    mock_resp = MagicMock()
    mock_resp.content = [MagicMock(text=json.dumps(result_dict))]
    mock_resp.usage = MagicMock()
    mock_resp.usage.input_tokens = 100
    mock_resp.usage.output_tokens = 50
    mock_resp.usage.cache_read_input_tokens = 0
    mock_resp.usage.cache_creation_input_tokens = 0
    return mock_resp


def _make_stock_data(code_score_total: int = 7, code_verdict: str = "SONNET_REVIEW"):
    """Create stock_data dict with _code_score attached."""
    return {
        "symbol": "TESTSTOCK",
        "close": 100.0,
        "rsi_14": 55,
        "volume_ratio": 1.8,
        "_code_score": {
            "track": "MOMENTUM",
            "track_code": "M",
            "total_score": code_score_total,
            "verdict": code_verdict,
            "sub_scores": {"trend": 2, "volume_quality": 3, "location": 1, "setup": 1},
            "details": ["Above 200 EMA (+1)"],
        },
    }


class TestInvalidCategoryRejection:
    """Adjustment with invalid reason_category must be zeroed."""

    def test_unknown_category_zeroed(self):
        from scanner.haiku_scanner import scan_single

        haiku_output = {
            "symbol": "TESTSTOCK",
            "code_score": 7,
            "adjustment": -1,
            "reason_category": "VIBES",  # Invalid
            "adjustment_reason": "Just feels wrong",
            "final_score": 6,
            "verdict": "WATCH",
            "track": "MOMENTUM",
            "key_strength": "test",
            "key_risk": "test",
        }

        mock_client = MagicMock()
        mock_client.messages.create.return_value = _make_mock_response(haiku_output)

        stock_data = _make_stock_data(code_score_total=7, code_verdict="SONNET_REVIEW")

        result, cost = scan_single(
            symbol="TESTSTOCK",
            stock_data=stock_data,
            rag_chunks=[],
            market_context="Nifty FLAT",
            client=mock_client,
        )

        assert result["adjustment"] == 0
        assert result["adjustment_rejected"] is True
        assert "Invalid reason_category" in result["adjustment_reject_reason"]

    def test_empty_category_zeroed(self):
        from scanner.haiku_scanner import scan_single

        haiku_output = {
            "symbol": "TESTSTOCK",
            "code_score": 7,
            "adjustment": 1,
            "reason_category": "",  # Empty
            "adjustment_reason": "Strong sector momentum",
            "final_score": 8,
            "verdict": "SONNET_REVIEW",
            "track": "MOMENTUM",
            "key_strength": "test",
            "key_risk": "test",
        }

        mock_client = MagicMock()
        mock_client.messages.create.return_value = _make_mock_response(haiku_output)

        stock_data = _make_stock_data(code_score_total=7, code_verdict="SONNET_REVIEW")

        result, cost = scan_single(
            symbol="TESTSTOCK",
            stock_data=stock_data,
            rag_chunks=[],
            market_context="Nifty FLAT",
            client=mock_client,
        )

        assert result["adjustment"] == 0
        assert result["adjustment_rejected"] is True


class TestIndicatorVocabRejection:
    """Adjustment reason containing indicator vocabulary must be zeroed."""

    def test_rsi_in_reason_rejected(self):
        from scanner.haiku_scanner import scan_single

        haiku_output = {
            "symbol": "TESTSTOCK",
            "code_score": 7,
            "adjustment": -1,
            "reason_category": "OTHER",
            "adjustment_reason": "RSI divergence suggests weakness ahead",
            "final_score": 6,
            "verdict": "WATCH",
            "track": "MOMENTUM",
            "key_strength": "test",
            "key_risk": "test",
        }

        mock_client = MagicMock()
        mock_client.messages.create.return_value = _make_mock_response(haiku_output)

        stock_data = _make_stock_data(code_score_total=7, code_verdict="SONNET_REVIEW")

        result, cost = scan_single(
            symbol="TESTSTOCK",
            stock_data=stock_data,
            rag_chunks=[],
            market_context="Nifty FLAT",
            client=mock_client,
        )

        assert result["adjustment"] == 0
        assert result["adjustment_rejected"] is True
        assert "indicator vocabulary" in result["adjustment_reject_reason"]

    def test_ema_crossover_in_reason_rejected(self):
        from scanner.haiku_scanner import scan_single

        haiku_output = {
            "symbol": "TESTSTOCK",
            "code_score": 5,
            "adjustment": 1,
            "reason_category": "OTHER",
            "adjustment_reason": "EMA crossover confirms the breakout",
            "final_score": 6,
            "verdict": "WATCH",
            "track": "MOMENTUM",
            "key_strength": "test",
            "key_risk": "test",
        }

        mock_client = MagicMock()
        mock_client.messages.create.return_value = _make_mock_response(haiku_output)

        stock_data = _make_stock_data(code_score_total=5, code_verdict="WATCH")

        result, cost = scan_single(
            symbol="TESTSTOCK",
            stock_data=stock_data,
            rag_chunks=[],
            market_context="Nifty FLAT",
            client=mock_client,
        )

        assert result["adjustment"] == 0
        assert result["adjustment_rejected"] is True

    def test_macd_in_reason_rejected(self):
        from scanner.haiku_scanner import scan_single

        haiku_output = {
            "symbol": "TESTSTOCK",
            "code_score": 6,
            "adjustment": 1,
            "reason_category": "MTF",
            "adjustment_reason": "MACD histogram expanding on weekly",
            "final_score": 7,
            "verdict": "SONNET_REVIEW",
            "track": "MOMENTUM",
            "key_strength": "test",
            "key_risk": "test",
        }

        mock_client = MagicMock()
        mock_client.messages.create.return_value = _make_mock_response(haiku_output)

        stock_data = _make_stock_data(code_score_total=6, code_verdict="WATCH")

        result, cost = scan_single(
            symbol="TESTSTOCK",
            stock_data=stock_data,
            rag_chunks=[],
            market_context="Nifty FLAT",
            client=mock_client,
        )

        assert result["adjustment"] == 0
        assert result["adjustment_rejected"] is True


class TestBoundaryPromotionBlocked:
    """Promotion across verdict boundary only allowed for NEWS/SECTOR."""

    def test_other_category_promotion_blocked(self):
        from scanner.haiku_scanner import scan_single

        # Code says WATCH (score 5), Haiku tries to promote to SONNET_REVIEW with OTHER category
        haiku_output = {
            "symbol": "TESTSTOCK",
            "code_score": 5,
            "adjustment": 1,
            "reason_category": "OTHER",
            "adjustment_reason": "Looks strong overall",
            "final_score": 6,
            "verdict": "SONNET_REVIEW",
            "track": "MOMENTUM",
            "key_strength": "test",
            "key_risk": "test",
        }

        mock_client = MagicMock()
        mock_client.messages.create.return_value = _make_mock_response(haiku_output)

        stock_data = _make_stock_data(code_score_total=5, code_verdict="WATCH")

        result, cost = scan_single(
            symbol="TESTSTOCK",
            stock_data=stock_data,
            rag_chunks=[],
            market_context="Nifty FLAT",
            client=mock_client,
        )

        # Promotion should be blocked — verdict stays WATCH
        assert result.get("boundary_promotion_blocked") is True
        assert result["verdict"] == "WATCH"

    def test_mtf_category_promotion_blocked(self):
        from scanner.haiku_scanner import scan_single

        haiku_output = {
            "symbol": "TESTSTOCK",
            "code_score": 5,
            "adjustment": 1,
            "reason_category": "MTF",
            "adjustment_reason": "Weekly regime aligns",
            "final_score": 6,
            "verdict": "SONNET_REVIEW",
            "track": "MOMENTUM",
            "key_strength": "test",
            "key_risk": "test",
        }

        mock_client = MagicMock()
        mock_client.messages.create.return_value = _make_mock_response(haiku_output)

        stock_data = _make_stock_data(code_score_total=5, code_verdict="WATCH")

        result, cost = scan_single(
            symbol="TESTSTOCK",
            stock_data=stock_data,
            rag_chunks=[],
            market_context="Nifty FLAT",
            client=mock_client,
        )

        assert result.get("boundary_promotion_blocked") is True
        assert result["verdict"] == "WATCH"

    def test_news_category_promotion_allowed(self):
        from scanner.haiku_scanner import scan_single

        haiku_output = {
            "symbol": "TESTSTOCK",
            "code_score": 5,
            "adjustment": 1,
            "reason_category": "NEWS",
            "adjustment_reason": "Positive earnings surprise announced today",
            "final_score": 6,
            "verdict": "SONNET_REVIEW",
            "track": "MOMENTUM",
            "key_strength": "Earnings beat",
            "key_risk": "test",
        }

        mock_client = MagicMock()
        mock_client.messages.create.return_value = _make_mock_response(haiku_output)

        stock_data = _make_stock_data(code_score_total=5, code_verdict="WATCH")

        result, cost = scan_single(
            symbol="TESTSTOCK",
            stock_data=stock_data,
            rag_chunks=[],
            market_context="Nifty FLAT",
            client=mock_client,
        )

        # NEWS promotion should be allowed
        assert result.get("boundary_promotion_blocked") is not True
        assert result["verdict"] == "SONNET_REVIEW"


class TestBoundaryDemotionFlagged:
    """Demotion across boundary should be allowed but flagged."""

    def test_demotion_allowed_and_flagged(self):
        from scanner.haiku_scanner import scan_single

        # Code says SONNET_REVIEW (score 7), Haiku demotes with valid NEWS reason
        haiku_output = {
            "symbol": "TESTSTOCK",
            "code_score": 7,
            "adjustment": -1,
            "reason_category": "NEWS",
            "adjustment_reason": "Company under SEBI investigation reported today",
            "final_score": 6,
            "verdict": "WATCH",
            "track": "MOMENTUM",
            "key_strength": "test",
            "key_risk": "Regulatory risk",
        }

        mock_client = MagicMock()
        mock_client.messages.create.return_value = _make_mock_response(haiku_output)

        stock_data = _make_stock_data(code_score_total=7, code_verdict="SONNET_REVIEW")

        result, cost = scan_single(
            symbol="TESTSTOCK",
            stock_data=stock_data,
            rag_chunks=[],
            market_context="Nifty FLAT",
            client=mock_client,
        )

        # Demotion allowed
        assert result["verdict"] == "WATCH"
        assert result["boundary_cross"] is True


class TestZeroAdjustmentNoEnforcement:
    """Zero adjustment should never trigger enforcement logic."""

    def test_zero_adjustment_passes_through(self):
        from scanner.haiku_scanner import scan_single

        haiku_output = {
            "symbol": "TESTSTOCK",
            "code_score": 7,
            "adjustment": 0,
            "reason_category": "",  # Would normally be invalid — but adj=0 so irrelevant
            "adjustment_reason": "No red flags detected",
            "final_score": 7,
            "verdict": "SONNET_REVIEW",
            "track": "MOMENTUM",
            "key_strength": "test",
            "key_risk": "test",
        }

        mock_client = MagicMock()
        mock_client.messages.create.return_value = _make_mock_response(haiku_output)

        stock_data = _make_stock_data(code_score_total=7, code_verdict="SONNET_REVIEW")

        result, cost = scan_single(
            symbol="TESTSTOCK",
            stock_data=stock_data,
            rag_chunks=[],
            market_context="Nifty FLAT",
            client=mock_client,
        )

        assert result["adjustment_rejected"] is False
        assert result["verdict"] == "SONNET_REVIEW"


class TestValidAdjustmentPassesThrough:
    """A valid adjustment with proper category should pass unchanged."""

    def test_valid_volume_character_demotion(self):
        from scanner.haiku_scanner import scan_single

        haiku_output = {
            "symbol": "TESTSTOCK",
            "code_score": 7,
            "adjustment": -1,
            "reason_category": "VOLUME_CHARACTER",
            "adjustment_reason": "Block deal reported on NSE, not organic buying",
            "final_score": 6,
            "verdict": "WATCH",
            "track": "MOMENTUM",
            "key_strength": "test",
            "key_risk": "Block deal",
        }

        mock_client = MagicMock()
        mock_client.messages.create.return_value = _make_mock_response(haiku_output)

        stock_data = _make_stock_data(code_score_total=7, code_verdict="SONNET_REVIEW")

        result, cost = scan_single(
            symbol="TESTSTOCK",
            stock_data=stock_data,
            rag_chunks=[],
            market_context="Nifty FLAT",
            client=mock_client,
        )

        assert result["adjustment_rejected"] is False
        assert result["adjustment"] == -1
        assert result["verdict"] == "WATCH"


class TestMalformedJSON:
    """Malformed JSON from Haiku should be handled gracefully."""

    def test_garbage_response_returns_skip(self):
        from scanner.haiku_scanner import scan_single

        mock_resp = MagicMock()
        mock_resp.content = [MagicMock(text="This is not JSON at all {broken")]
        mock_resp.usage = MagicMock()
        mock_resp.usage.input_tokens = 100
        mock_resp.usage.output_tokens = 50
        mock_resp.usage.cache_read_input_tokens = 0
        mock_resp.usage.cache_creation_input_tokens = 0

        mock_client = MagicMock()
        mock_client.messages.create.return_value = mock_resp

        stock_data = _make_stock_data(code_score_total=7, code_verdict="SONNET_REVIEW")

        result, cost = scan_single(
            symbol="TESTSTOCK",
            stock_data=stock_data,
            rag_chunks=[],
            market_context="Nifty FLAT",
            client=mock_client,
        )

        assert result["verdict"] == "SKIP"
        assert result.get("error") is not None

    def test_partial_json_missing_fields(self):
        from scanner.haiku_scanner import scan_single

        # Valid JSON but missing adjustment fields
        haiku_output = {
            "symbol": "TESTSTOCK",
            "verdict": "SONNET_REVIEW",
        }

        mock_client = MagicMock()
        mock_client.messages.create.return_value = _make_mock_response(haiku_output)

        stock_data = _make_stock_data(code_score_total=7, code_verdict="SONNET_REVIEW")

        result, cost = scan_single(
            symbol="TESTSTOCK",
            stock_data=stock_data,
            rag_chunks=[],
            market_context="Nifty FLAT",
            client=mock_client,
        )

        # Should handle gracefully — adjustment=0, no crash
        assert result["symbol"] == "TESTSTOCK"
        assert result["adjustment_rejected"] is False  # adj=0, so no enforcement triggered
