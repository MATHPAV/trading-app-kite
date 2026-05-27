"""
Haiku Scanner — Phase 1 parallel stock screening.

Scans all filtered stocks using Claude Haiku with:
  - Prompt caching (cache_control: ephemeral)
  - Parallel execution (PARALLEL_WORKERS threads)
  - Verdict normalisation
  - Cost tracking
"""

import json
import logging
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

import config
from scanner.prompt_builder import build_haiku_prompt

logger = logging.getLogger(__name__)

HAIKU_MODEL: str = config.HAIKU_MODEL
PARALLEL_WORKERS: int = config.PARALLEL_WORKERS

# ---------------------------------------------------------------------------
# Verdict normalisation
# ---------------------------------------------------------------------------

_VERDICT_MAP: dict[str, str] = {
    "TAKE TRADE": "TAKE TRADE",
    "BUY": "TAKE TRADE",
    "STRONG BUY": "TAKE TRADE",
    "TAKE": "TAKE TRADE",
    "YES": "TAKE TRADE",
    "ENTRY": "TAKE TRADE",
    "WAIT": "WAIT",
    "WATCH": "WAIT",
    "HOLD": "WAIT",
    "MONITOR": "WAIT",
    "WATCHLIST": "WAIT",
    "CONDITIONAL": "WAIT",
    "SKIP": "SKIP",
    "SELL": "SKIP",
    "NO": "SKIP",
    "AVOID": "SKIP",
    "PASS": "SKIP",
    "REJECT": "SKIP",
}


def normalise_verdict(raw_verdict: str) -> str:
    """Normalise a raw verdict string to TAKE TRADE / WAIT / SKIP."""
    cleaned = raw_verdict.strip().upper()
    return _VERDICT_MAP.get(cleaned, "SKIP")


def _strip_json_fences(text: str) -> str:
    """Remove ```json ... ``` fences and extract only the JSON object."""
    text = text.strip()

    # Handle ```json ... ``` or ``` ... ```
    if "```json" in text:
        # Extract content between ```json and ```
        start = text.index("```json") + 7
        end = text.find("```", start)
        if end != -1:
            text = text[start:end].strip()
        else:
            text = text[start:].strip()
    elif text.startswith("```"):
        text = text[3:]
        end = text.find("```")
        if end != -1:
            text = text[:end].strip()
        else:
            text = text.strip()

    # If there's still a ``` at the end, remove it
    if text.endswith("```"):
        text = text[:-3].strip()

    # Extract just the JSON object — find first { and last }
    first_brace = text.find("{")
    last_brace = text.rfind("}")
    if first_brace != -1 and last_brace != -1 and last_brace > first_brace:
        text = text[first_brace:last_brace + 1]

    return text.strip()


# ---------------------------------------------------------------------------
# Cost estimation
# ---------------------------------------------------------------------------

# Haiku pricing per 1K tokens
_HAIKU_INPUT_COST = 0.00025
_HAIKU_OUTPUT_COST = 0.00125
_HAIKU_CACHE_WRITE_COST = 0.0003
_HAIKU_CACHE_READ_COST = 0.000025

# Sonnet pricing per 1K tokens
_SONNET_INPUT_COST = 0.003
_SONNET_OUTPUT_COST = 0.015
_SONNET_CACHE_WRITE_COST = 0.0038
_SONNET_CACHE_READ_COST = 0.0003


def estimate_cost(
    input_tokens: int,
    output_tokens: int,
    model: str,
    cache_read_tokens: int = 0,
    cache_write_tokens: int = 0,
) -> float:
    """
    Estimate API cost in USD.

    Args:
        input_tokens:      Non-cached input tokens
        output_tokens:     Output tokens
        model:             Model name (haiku or sonnet)
        cache_read_tokens: Tokens read from cache
        cache_write_tokens: Tokens written to cache
    """
    if "haiku" in model.lower():
        cost = (
            (input_tokens / 1000) * _HAIKU_INPUT_COST
            + (output_tokens / 1000) * _HAIKU_OUTPUT_COST
            + (cache_write_tokens / 1000) * _HAIKU_CACHE_WRITE_COST
            + (cache_read_tokens / 1000) * _HAIKU_CACHE_READ_COST
        )
    else:
        cost = (
            (input_tokens / 1000) * _SONNET_INPUT_COST
            + (output_tokens / 1000) * _SONNET_OUTPUT_COST
            + (cache_write_tokens / 1000) * _SONNET_CACHE_WRITE_COST
            + (cache_read_tokens / 1000) * _SONNET_CACHE_READ_COST
        )
    return round(cost, 6)


# ---------------------------------------------------------------------------
# Single stock scan
# ---------------------------------------------------------------------------


def scan_single(
    symbol: str,
    stock_data: dict[str, Any],
    rag_chunks: list[str],
    market_context: str,
    client: Any,
    personal_edge: str = "",
) -> tuple[dict[str, Any], float]:
    """
    Scan a single stock with Haiku.

    Args:
        symbol:         Trading symbol
        stock_data:     Indicator data dict for this stock
        rag_chunks:     Relevant knowledge chunks from RAG
        market_context: Current market context string
        client:         Anthropic client instance
        personal_edge:  Personal edge context (optional)

    Returns:
        Tuple of (result_dict, cost_usd)
    """
    messages = build_haiku_prompt(
        symbol=symbol,
        stock_data=stock_data,
        rag_chunks=rag_chunks,
        market_context=market_context,
        personal_edge=personal_edge,
    )

    # Extract system and user for Anthropic API format
    system_content = messages[0]["content"]
    user_content = messages[1]["content"]

    response = client.messages.create(
        model=HAIKU_MODEL,
        max_tokens=500,
        temperature=0,
        system=system_content,
        messages=[{"role": "user", "content": user_content}],
    )

    # Extract response text
    raw_text = response.content[0].text
    cleaned = _strip_json_fences(raw_text)

    # Parse JSON
    try:
        result = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        logger.warning("%s: failed to parse Haiku JSON: %s | Response: %s", symbol, exc, cleaned[:200])
        result = {
            "symbol": symbol,
            "score": 0,
            "verdict": "SKIP",
            "error": f"JSON parse failed: {exc}",
            "raw_response": raw_text[:300],
        }

    # Normalise verdict and score
    raw_verdict = result.get("verdict", "SKIP")
    result["verdict"] = normalise_verdict(str(raw_verdict))
    result["score"] = float(result.get("score", 0))
    result["symbol"] = symbol

    # Track cache tokens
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
        model=HAIKU_MODEL,
        cache_read_tokens=cache_read,
        cache_write_tokens=cache_write,
    )

    logger.info(
        "%s: score=%.1f verdict=%s cost=$%.5f (cache_read=%d)",
        symbol,
        result["score"],
        result["verdict"],
        cost,
        cache_read,
    )

    return result, cost


# ---------------------------------------------------------------------------
# Parallel scan
# ---------------------------------------------------------------------------


def scan_all(
    stock_data_map: dict[str, dict[str, Any]],
    rag_retriever: Any,
    client: Any,
    market_context: str,
    personal_edge: str = "",
) -> tuple[dict[str, dict[str, Any]], float]:
    """
    Scan all stocks in parallel using Haiku.

    Args:
        stock_data_map:  symbol → indicator data dict
        rag_retriever:   RAGRetriever instance (has .retrieve() method)
        client:          Anthropic client instance
        market_context:  Current market context string
        personal_edge:   Personal edge context (optional)

    Returns:
        Tuple of (results_dict, total_cost_usd)
        results_dict: symbol → result dict
    """
    results: dict[str, dict[str, Any]] = {}
    total_cost = 0.0

    def _scan_one(symbol: str) -> tuple[str, dict[str, Any], float]:
        stock_data = stock_data_map[symbol]
        rag_chunks = rag_retriever.retrieve(stock_data, top_k=3)

        # Load personal edge from knowledge.md (self-learning output)
        _personal_edge = personal_edge
        if not _personal_edge:
            try:
                from pathlib import Path
                edge_file = Path(__file__).parent.parent / "knowledge" / "personal" / "personal_edge.md"
                if edge_file.exists():
                    content = edge_file.read_text(encoding="utf-8")
                    if len(content) > 50:  # Only use if it has real content
                        _personal_edge = content
            except Exception:
                pass

        result, cost = scan_single(
            symbol=symbol,
            stock_data=stock_data,
            rag_chunks=rag_chunks,
            market_context=market_context,
            client=client,
            personal_edge=_personal_edge,
        )
        return symbol, result, cost

    with ThreadPoolExecutor(max_workers=PARALLEL_WORKERS) as executor:
        futures = {
            executor.submit(_scan_one, sym): sym
            for sym in stock_data_map
        }

        for future in as_completed(futures):
            symbol = futures[future]
            try:
                sym, result, cost = future.result()
                results[sym] = result
                total_cost += cost
            except Exception as exc:
                logger.error("%s: Haiku scan failed — %s", symbol, exc)
                results[symbol] = {
                    "symbol": symbol,
                    "score": 0,
                    "verdict": "SKIP",
                    "error": str(exc),
                }

    logger.info(
        "Haiku scan complete: %d stocks, total cost $%.4f",
        len(results),
        total_cost,
    )

    return results, total_cost
