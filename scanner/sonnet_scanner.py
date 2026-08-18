"""
Sonnet Scanner — Phase 2 deep-dive analysis.

Only processes stocks with TAKE TRADE or WAIT verdicts from Haiku.
Sequential execution (not parallel) to manage costs.
"""

import json
import logging
import os
from typing import Any

import config
from scanner.prompt_builder import build_sonnet_prompt
from scanner.haiku_scanner import _strip_json_fences, estimate_cost
from scanner.post_validator import validate_sonnet_result
from news.finnhub_client import get_stock_news, format_for_prompt

logger = logging.getLogger(__name__)

SONNET_MODEL: str = config.SONNET_MODEL
SONNET_MAX_TOKENS: int = config.SONNET_MAX_TOKENS


# ---------------------------------------------------------------------------
# Single deep dive
# ---------------------------------------------------------------------------


def deep_dive(
    symbol: str,
    stock_data: dict[str, Any],
    haiku_result: dict[str, Any],
    rag_chunks: list[str],
    client: Any,
    market_context: str,
    personal_edge: str = "",
    today_is_partial: bool = False,
) -> tuple[dict[str, Any], float]:
    """
    Perform a Sonnet deep-dive analysis on a single stock.

    Args:
        symbol:           Trading symbol
        stock_data:       Indicator data dict
        haiku_result:     Haiku Phase 1 result for this stock
        rag_chunks:       Relevant knowledge chunks from RAG
        client:           Anthropic client instance
        market_context:   Current market context string
        personal_edge:    Personal edge context (optional)
        today_is_partial: Whether today's candle is live/partial

    Returns:
        Tuple of (result_dict, cost_usd)
    """
    news_context = stock_data.get("_news_context", "")
    if not news_context:
        try:
            news_items = get_stock_news(symbol, limit=3)
            news_context = format_for_prompt(news_items)
        except Exception as exc:
            logger.warning("%s: Sonnet news auto-fetch failed — %s", symbol, exc)
            news_context = "NEWS: No recent (<=48h) stock news found."

    messages = build_sonnet_prompt(
        symbol=symbol,
        stock_data=stock_data,
        haiku_result=haiku_result,
        rag_chunks=rag_chunks,
        market_context=market_context,
        personal_edge=personal_edge,
        today_is_partial=today_is_partial,
        news_context=news_context,
    )

    system_content = messages[0]["content"]
    user_content = messages[1]["content"]

    # Executing Phase 2 Deep-Dive using Claude 3.5 Sonnet
    # -----------------------------------------------------------------------
    # Native Anthropic API EXCLUSIVELY (OpenRouter completely removed)
    # -----------------------------------------------------------------------
    anthropic_key = os.getenv("ANTHROPIC_API_KEY", "").strip()
    if not anthropic_key:
        raise ValueError("ANTHROPIC_API_KEY is missing in environment (.env). Native Anthropic API key is required for Secondary Scanner.")

    import anthropic
    client = anthropic.Anthropic(api_key=anthropic_key)

    candidate_models = [
        "claude-sonnet-5",
        config.SONNET_MODEL,
        "claude-3-7-sonnet-latest",
        "claude-3-5-sonnet-latest",
    ]

    raw_text = ""
    cost = 0.0
    last_error = None

    for sonnet_model in candidate_models:
        if not sonnet_model:
            continue
        try:
            logger.info("%s: Executing Phase 2 deep-dive via Native Anthropic API (%s)...", symbol, sonnet_model)
            response = client.messages.create(
                model=sonnet_model,
                max_tokens=SONNET_MAX_TOKENS,
                cache_control={"type": "ephemeral"},
                system=system_content,
                messages=[{"role": "user", "content": user_content}],
            )
            raw_text = "".join([b.text for b in response.content if hasattr(b, "text")])
            input_tokens = getattr(response.usage, "input_tokens", 0)
            output_tokens = getattr(response.usage, "output_tokens", 0)
            cost = (input_tokens * 3.0 + output_tokens * 15.0) / 1_000_000.0
            if raw_text:
                break
        except Exception as exc:
            last_error = exc
            logger.warning("%s: Anthropic model '%s' returned error (%s) — trying next alias...", symbol, sonnet_model, exc)

    if not raw_text:
        raise ValueError(f"Failed to generate Sonnet deep-dive analysis for {symbol} via Native Anthropic API: {last_error}")

    cleaned = _strip_json_fences(raw_text)

    try:
        result = json.loads(cleaned)
    except json.JSONDecodeError:
        # Retry: extract JSON more aggressively
        retry_success = False
        first_brace = raw_text.find("{")
        last_brace = raw_text.rfind("}")
        if first_brace != -1 and last_brace > first_brace:
            try:
                result = json.loads(raw_text[first_brace:last_brace + 1])
                retry_success = True
                logger.info("%s: Sonnet JSON retry succeeded", symbol)
            except json.JSONDecodeError:
                pass

        if not retry_success:
            logger.warning("%s: Sonnet JSON parse failed | Raw: %s", symbol, raw_text[:300])
            result = {
                "symbol": symbol,
                "score": 0,
                "verdict": "SKIP",
                "error": "JSON parse failed",
                "raw_response": raw_text[:500],
            }

    result["symbol"] = symbol

    # Normalise Sonnet verdict — it must output TAKE TRADE, WAIT, or SKIP only
    if "verdict" in result:
        raw_verdict = str(result["verdict"]).strip().upper()
        if raw_verdict in ("TAKE TRADE", "TAKE", "BUY", "STRONG BUY", "ENTRY", "YES"):
            result["verdict"] = "TAKE TRADE"
        elif raw_verdict in ("WAIT", "WATCH", "HOLD", "MONITOR"):
            result["verdict"] = "WATCH"
        elif raw_verdict in ("SKIP", "AVOID", "NO", "REJECT", "SELL"):
            result["verdict"] = "SKIP"
        elif raw_verdict in ("SONNET_REVIEW", "SONNET REVIEW", "REVIEW"):
            # Sonnet echoed the input — malformed response, treat as WATCH (not confirmed)
            result["verdict"] = "WATCH"
            result["verdict_note"] = "Sonnet echoed input verdict instead of deciding — defaulted to WATCH"
        else:
            result["verdict"] = "WATCH"
            result["verdict_note"] = f"Unknown verdict '{raw_verdict}' — defaulted to WATCH"

    # Validate required fields — fill missing with None to prevent downstream crashes
    _REQUIRED_SONNET_FIELDS = ["entry", "sl", "t1", "t2", "rr_ratio", "summary"]
    for field in _REQUIRED_SONNET_FIELDS:
        if field not in result:
            result[field] = None
            logger.warning("%s: Sonnet missing field '%s'", symbol, field)

    # Track tokens
    usage = getattr(response, "usage", None) if "response" in locals() and response else None
    input_tokens = getattr(usage, "input_tokens", 0) if usage else 0
    output_tokens = getattr(usage, "output_tokens", 0) if usage else 0
    cache_read = getattr(usage, "cache_read_input_tokens", 0) if usage else 0
    cache_write = getattr(usage, "cache_creation_input_tokens", 0) if usage else 0

    result["_cache_read_tokens"] = cache_read
    result["_cache_write_tokens"] = cache_write
    result["_input_tokens"] = input_tokens
    result["_output_tokens"] = output_tokens

    cost = estimate_cost(
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        model=SONNET_MODEL,
        cache_read_tokens=cache_read,
        cache_write_tokens=cache_write,
    )

    # Run post-validator hard gates (target gain >= 2.5%, depth <= 6%, R:R >= 2.0, direction contradiction)
    result = validate_sonnet_result(symbol, result, stock_data)

    logger.info(
        "%s: Sonnet deep dive — score=%.1f verdict=%s cost=$%.5f",
        symbol,
        result.get("score", 0),
        result.get("verdict", "?"),
        cost,
    )

    return result, cost


# ---------------------------------------------------------------------------
# Batch deep dive
# ---------------------------------------------------------------------------


def deep_dive_all(
    take_trade_stocks: list[str],
    wait_stocks: list[str],
    stock_data_map: dict[str, dict[str, Any]],
    haiku_results: dict[str, dict[str, Any]],
    rag_retriever: Any,
    client: Any,
    market_context: str,
    personal_edge: str = "",
    today_is_partial: bool = False,
) -> tuple[dict[str, dict[str, Any]], float]:
    """
    Run Sonnet deep dive on all TAKE TRADE and WAIT stocks (sequential).

    Args:
        take_trade_stocks: Symbols with TAKE TRADE verdict
        wait_stocks:       Symbols with WAIT verdict
        stock_data_map:    symbol → indicator data dict
        haiku_results:     symbol → Haiku result dict
        rag_retriever:     RAGRetriever instance
        client:            Anthropic client instance
        market_context:    Current market context string
        personal_edge:     Personal edge context (optional)
        today_is_partial:  Whether today's candle is live/partial

    Returns:
        Tuple of (results_dict, total_cost_usd)
    """
    symbols_to_process = take_trade_stocks + wait_stocks
    results: dict[str, dict[str, Any]] = {}
    total_cost = 0.0

    for symbol in symbols_to_process:
        if symbol not in stock_data_map:
            logger.warning("%s: no stock data available — skipping Sonnet", symbol)
            continue

        stock_data = stock_data_map[symbol]
        haiku_result = haiku_results.get(symbol, {})
        rag_chunks = rag_retriever.retrieve(stock_data, top_k=3)

        try:
            result, cost = deep_dive(
                symbol=symbol,
                stock_data=stock_data,
                haiku_result=haiku_result,
                rag_chunks=rag_chunks,
                client=client,
                market_context=market_context,
                personal_edge=personal_edge,
                today_is_partial=today_is_partial,
            )
            results[symbol] = result
            total_cost += cost
        except Exception as exc:
            logger.error("%s: Sonnet deep dive failed — %s", symbol, exc)
            results[symbol] = {
                "symbol": symbol,
                "score": 0,
                "verdict": "SKIP",
                "error": str(exc),
            }

    logger.info(
        "Sonnet deep dive complete: %d stocks, total cost $%.4f",
        len(results),
        total_cost,
    )

    return results, total_cost
