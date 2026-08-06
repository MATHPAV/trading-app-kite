"""
Tests for the AI Scanner (Task 5).

All tests use a mocked Anthropic client — no real API calls.

Run:
    pytest tests/test_scanner.py -v -m "not integration"
"""

import json
from unittest.mock import MagicMock, patch

import pytest


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _mock_anthropic_response(
    text: str,
    input_tokens: int = 500,
    output_tokens: int = 100,
    cache_read: int = 400,
    cache_write: int = 50,
):
    """Build a mock Anthropic API response."""
    mock_response = MagicMock()
    mock_content = MagicMock()
    mock_content.text = text
    mock_response.content = [mock_content]

    mock_usage = MagicMock()
    mock_usage.input_tokens = input_tokens
    mock_usage.output_tokens = output_tokens
    mock_usage.cache_read_input_tokens = cache_read
    mock_usage.cache_creation_input_tokens = cache_write
    mock_response.usage = mock_usage

    return mock_response


def _mock_client(response_text: str = None):
    """Build a mock Anthropic client that returns a valid JSON response."""
    if response_text is None:
        response_text = json.dumps({
            "symbol": "RELIANCE",
            "cmp": 2847.5,
            "score": 7.5,
            "verdict": "TAKE TRADE",
            "bias": "BULLISH",
            "pattern": "Ascending Triangle",
            "key_strength": "Volume breakout",
            "key_risk": "Resistance at 2900",
        })

    client = MagicMock()
    client.messages.create.return_value = _mock_anthropic_response(response_text)
    return client


def _mock_rag_retriever():
    """Build a mock RAG retriever."""
    retriever = MagicMock()
    retriever.retrieve.return_value = [
        "Ascending triangle: bullish continuation pattern.",
        "Volume confirms breakout when > 1.5x average.",
        "RSI between 50-70 indicates healthy momentum.",
    ]
    return retriever


# ---------------------------------------------------------------------------
# Haiku Scanner tests
# ---------------------------------------------------------------------------


class TestHaikuVerdictNormalisation:
    def test_buy_normalised_to_sonnet_review(self):
        from scanner.haiku_scanner import normalise_verdict

        assert normalise_verdict("BUY") == "SONNET_REVIEW"
        assert normalise_verdict("buy") == "SONNET_REVIEW"
        assert normalise_verdict("STRONG BUY") == "SONNET_REVIEW"
        assert normalise_verdict("ENTRY") == "SONNET_REVIEW"
        assert normalise_verdict("SONNET_REVIEW") == "SONNET_REVIEW"
        assert normalise_verdict("TAKE TRADE") == "SONNET_REVIEW"

    def test_watch_normalised(self):
        from scanner.haiku_scanner import normalise_verdict

        assert normalise_verdict("WAIT") == "WATCH"
        assert normalise_verdict("WATCH") == "WATCH"
        assert normalise_verdict("HOLD") == "WATCH"
        assert normalise_verdict("MONITOR") == "WATCH"

    def test_skip_normalised(self):
        from scanner.haiku_scanner import normalise_verdict

        assert normalise_verdict("SKIP") == "SKIP"
        assert normalise_verdict("SELL") == "SKIP"
        assert normalise_verdict("AVOID") == "SKIP"
        assert normalise_verdict("REJECT") == "SKIP"

    def test_unknown_defaults_to_skip(self):
        from scanner.haiku_scanner import normalise_verdict

        assert normalise_verdict("MAYBE") == "SKIP"
        assert normalise_verdict("") == "SKIP"


class TestHaikuJsonFenceStripping:
    def test_strips_json_fence(self):
        from scanner.haiku_scanner import _strip_json_fences

        raw = '```json\n{"score": 7}\n```'
        assert _strip_json_fences(raw) == '{"score": 7}'

    def test_strips_plain_fence(self):
        from scanner.haiku_scanner import _strip_json_fences

        raw = '```\n{"score": 7}\n```'
        assert _strip_json_fences(raw) == '{"score": 7}'

    def test_no_fence_unchanged(self):
        from scanner.haiku_scanner import _strip_json_fences

        raw = '{"score": 7}'
        assert _strip_json_fences(raw) == '{"score": 7}'


class TestHaikuScanSingle:
    @pytest.fixture(autouse=True)
    def _disable_groq(self, monkeypatch):
        monkeypatch.setattr("scanner.haiku_scanner._is_groq_available", lambda: False)

    def test_score_is_float(self):
        """Score in result must be a float."""
        from scanner.haiku_scanner import scan_single

        client = _mock_client()
        result, cost = scan_single(
            symbol="RELIANCE",
            stock_data={"close": 2847.5, "rsi": 62},
            rag_chunks=["chunk1"],
            market_context="Nifty BULLISH",
            client=client,
        )

        assert isinstance(result["score"], float)

    def test_cache_tokens_tracked(self):
        """Cache read/write tokens must be in the result."""
        from scanner.haiku_scanner import scan_single

        client = _mock_client()
        result, cost = scan_single(
            symbol="RELIANCE",
            stock_data={"close": 2847.5},
            rag_chunks=[],
            market_context="Nifty BULLISH",
            client=client,
        )

        assert "_cache_read_tokens" in result
        assert "_cache_write_tokens" in result
        assert result["_cache_read_tokens"] == 400
        assert result["_cache_write_tokens"] == 50

    def test_parallel_scan(self):
        """scan_all processes multiple stocks in parallel."""
        from scanner.haiku_scanner import scan_all

        client = _mock_client()
        retriever = _mock_rag_retriever()

        stock_data_map = {
            "RELIANCE": {"close": 2847.5, "rsi": 62},
            "INFY": {"close": 1500.0, "rsi": 55},
            "TCS": {"close": 3400.0, "rsi": 48},
        }

        results, total_cost = scan_all(
            stock_data_map=stock_data_map,
            rag_retriever=retriever,
            client=client,
            market_context="Nifty BULLISH",
        )

        assert len(results) == 3
        assert "RELIANCE" in results
        assert "INFY" in results
        assert "TCS" in results
        assert total_cost > 0


# ---------------------------------------------------------------------------
# Sonnet Scanner tests
# ---------------------------------------------------------------------------


class TestSonnetScanner:
    def test_deep_dive_returns_full_analysis(self):
        """deep_dive returns a result dict with entry/SL/targets."""
        from scanner.sonnet_scanner import deep_dive

        sonnet_response = json.dumps({
            "symbol": "RELIANCE",
            "cmp": 2847.5,
            "score": 8.0,
            "verdict": "TAKE TRADE",
            "bias": "BULLISH",
            "pattern": "Ascending Triangle",
            "timeframe": "1-2 weeks",
            "summary": "Strong breakout setup with volume.",
            "entry": 2860.0,
            "sl": 2780.0,
            "t1": 3050.0,
            "t2": 3200.0,
            "rr_ratio": "1:3.5",
            "position_size": "Standard 7%",
            "key_strength": "Volume breakout",
            "key_risk": "Resistance at 2900",
            "volume_analysis": "2.3x average",
            "false_breakout_risk": "LOW",
            "risk_profile": "Low",
        })

        client = _mock_client(sonnet_response)

        result, cost = deep_dive(
            symbol="RELIANCE",
            stock_data={"close": 2847.5, "rsi": 62},
            haiku_result={"score": 7.5, "pattern": "Ascending Triangle",
                          "key_strength": "Volume", "key_risk": "Resistance"},
            rag_chunks=["chunk1"],
            client=client,
            market_context="Nifty BULLISH",
        )

        assert result["entry"] == 2860.0
        assert result["sl"] == 2780.0
        assert result["t1"] == 3050.0
        assert cost > 0

    def test_only_processes_take_trade_and_wait(self):
        """deep_dive_all only processes TAKE TRADE and WAIT stocks."""
        from scanner.sonnet_scanner import deep_dive_all

        client = _mock_client()
        retriever = _mock_rag_retriever()

        stock_data_map = {
            "RELIANCE": {"close": 2847.5},
            "INFY": {"close": 1500.0},
            "TCS": {"close": 3400.0},
        }

        haiku_results = {
            "RELIANCE": {"score": 8, "verdict": "TAKE TRADE", "pattern": "X",
                         "key_strength": "Y", "key_risk": "Z"},
            "INFY": {"score": 6, "verdict": "WAIT", "pattern": "X",
                     "key_strength": "Y", "key_risk": "Z"},
            "TCS": {"score": 3, "verdict": "SKIP", "pattern": "X",
                    "key_strength": "Y", "key_risk": "Z"},
        }

        results, cost = deep_dive_all(
            take_trade_stocks=["RELIANCE"],
            wait_stocks=["INFY"],
            stock_data_map=stock_data_map,
            haiku_results=haiku_results,
            rag_retriever=retriever,
            client=client,
            market_context="Nifty BULLISH",
        )

        # Only RELIANCE and INFY processed — TCS (SKIP) excluded
        assert "RELIANCE" in results
        assert "INFY" in results
        assert "TCS" not in results


# ---------------------------------------------------------------------------
# Prompt builder tests
# ---------------------------------------------------------------------------


class TestPromptBuilder:
    @pytest.fixture(autouse=True)
    def _disable_groq(self, monkeypatch):
        monkeypatch.setattr("scanner.haiku_scanner._is_groq_available", lambda: False)

    def test_caching_applied_to_system_block(self):
        """System block 1 must have cache_control: ephemeral."""
        from scanner.prompt_builder import build_haiku_prompt

        messages = build_haiku_prompt(
            symbol="RELIANCE",
            stock_data={"close": 2847.5},
            rag_chunks=["chunk1"],
            market_context="Nifty BULLISH",
        )

        system_blocks = messages[0]["content"]
        assert system_blocks[0]["cache_control"] == {"type": "ephemeral"}
        # Second block should NOT have cache_control
        assert "cache_control" not in system_blocks[1]

    def test_temperature_zero_in_api_call(self):
        """Verify temperature=0 is passed to the API."""
        from scanner.haiku_scanner import scan_single

        client = _mock_client()
        scan_single(
            symbol="RELIANCE",
            stock_data={"close": 2847.5},
            rag_chunks=[],
            market_context="Nifty BULLISH",
            client=client,
        )

        call_kwargs = client.messages.create.call_args.kwargs
        assert call_kwargs["temperature"] == 0


# ---------------------------------------------------------------------------
# Cost estimation tests
# ---------------------------------------------------------------------------


class TestCostEstimation:
    def test_cost_includes_cache_tokens(self):
        """Cost estimate must account for cache read and write tokens."""
        from scanner.haiku_scanner import estimate_cost

        # 500 input + 100 output + 400 cache_read + 50 cache_write
        cost = estimate_cost(
            input_tokens=500,
            output_tokens=100,
            model="claude-haiku-4-5-20251001",
            cache_read_tokens=400,
            cache_write_tokens=50,
        )

        # Manual calculation:
        # input: 500/1000 * 0.00025 = 0.000125
        # output: 100/1000 * 0.00125 = 0.000125
        # cache_write: 50/1000 * 0.0003 = 0.000015
        # cache_read: 400/1000 * 0.000025 = 0.00001
        # total = 0.000275
        assert cost == pytest.approx(0.000275, rel=1e-4)

    def test_sonnet_cost_higher_than_haiku(self):
        """Sonnet should cost more than Haiku for same token counts."""
        from scanner.haiku_scanner import estimate_cost

        haiku_cost = estimate_cost(1000, 500, "haiku")
        sonnet_cost = estimate_cost(1000, 500, "sonnet")

        assert sonnet_cost > haiku_cost
