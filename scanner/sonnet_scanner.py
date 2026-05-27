"""
Sonnet Scanner — Phase 2 deep-dive analysis.

Only processes stocks with TAKE TRADE or WAIT verdicts from Haiku.
Sequential execution (not parallel) to manage costs.
"""

import json
import logging
from typing import Any

import config
from scanner.prompt_builder import build_sonnet_prompt
from scanner.haiku_scanner import _strip_json_fences, estimate_cost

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
    messages = build_sonnet_prompt(
        symbol=symbol,
        stock_data=stock_data,
        haiku_result=haiku_result,
        rag_chunks=rag_chunks,
        market_context=market_context,
        personal_edge=personal_edge,
        today_is_partial=today_is_partial,
    )

    system_content = messages[0]["content"]
    user_content = messages[1]["content"]

    response = client.messages.create(
        model=SONNET_MODEL,
        max_tokens=SONNET_MAX_TOKENS,
        temperature=0,
        system=system_content,
        messages=[{"role": "user", "content": user_content}],
    )

    raw_text = response.content[0].text
    cleaned = _strip_json_fences(raw_text)

    try:
        result = json.loads(cleaned)
    except json.JSONDecodeError:
        logger.warning("%s: failed to parse Sonnet JSON response", symbol)
        result = {
            "symbol": symbol,
            "score": 0,
            "verdict": "SKIP",
            "error": "JSON parse failed",
            "raw_response": raw_text[:500],
        }

    result["symbol"] = symbol

    # Validate required fields — fill missing with None to prevent downstream crashes
    _REQUIRED_SONNET_FIELDS = ["entry", "sl", "t1", "t2", "rr_ratio", "summary"]
    for field in _REQUIRED_SONNET_FIELDS:
        if field not in result:
            result[field] = None
            logger.warning("%s: Sonnet missing field '%s'", symbol, field)

    # Track tokens
    usage = response.usage
    input_tokens = getattr(usage, "input_tokens", 0)
    output_tokens = getattr(usage, "output_tokens", 0)
    cache_read = getattr(usage, "cache_read_input_tokens", 0)
    cache_write = getattr(usage, "cache_creation_input_tokens", 0)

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
