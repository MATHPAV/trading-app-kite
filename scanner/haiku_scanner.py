"""
Haiku Scanner — Phase 1 stock screening.

Scans all filtered stocks using Claude Haiku with:
  - Prompt caching (cache_control: ephemeral)
  - Sequential execution with rate-limit delay
  - Verdict normalisation
  - Cost tracking
"""

import json
import logging
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

import config
from scanner.prompt_builder import build_haiku_prompt
from news.finnhub_client import get_stock_news, format_for_prompt

logger = logging.getLogger(__name__)

# Phase 1 model: Groq (free/cheap) replaces Anthropic Haiku
# Falls back to Anthropic Haiku if GROQ_API_KEY not set
GROQ_MODEL: str = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
HAIKU_MODEL: str = config.HAIKU_MODEL  # Fallback
PARALLEL_WORKERS: int = config.PARALLEL_WORKERS

# Delay between API calls to avoid 429 rate limits (seconds)
_HAIKU_CALL_DELAY: float = float(os.getenv("HAIKU_CALL_DELAY", "3"))

# Use Groq for Phase 1? Check at runtime (not import time) because dotenv may load after import
def _is_groq_available() -> bool:
    return bool(os.getenv("GROQ_API_KEY", ""))

# ---------------------------------------------------------------------------
# Verdict normalisation
# ---------------------------------------------------------------------------

_VERDICT_MAP: dict[str, str] = {
    "SONNET_REVIEW": "SONNET_REVIEW",
    "SONNET REVIEW": "SONNET_REVIEW",
    "REVIEW": "SONNET_REVIEW",
    "TAKE TRADE": "SONNET_REVIEW",
    "BUY": "SONNET_REVIEW",
    "STRONG BUY": "SONNET_REVIEW",
    "TAKE": "SONNET_REVIEW",
    "YES": "SONNET_REVIEW",
    "ENTRY": "SONNET_REVIEW",
    "WATCH": "WATCH",
    "WAIT": "WATCH",
    "HOLD": "WATCH",
    "MONITOR": "WATCH",
    "WATCHLIST": "WATCH",
    "CONDITIONAL": "WATCH",
    "SKIP": "SKIP",
    "SELL": "SKIP",
    "NO": "SKIP",
    "AVOID": "SKIP",
    "PASS": "SKIP",
    "REJECT": "SKIP",
}


def normalise_verdict(raw_verdict: str) -> str:
    """Normalise a raw verdict string to SONNET_REVIEW / WATCH / SKIP."""
    cleaned = raw_verdict.strip().upper()

    # Exact match first
    if cleaned in _VERDICT_MAP:
        return _VERDICT_MAP[cleaned]

    # Prefix match
    if cleaned.startswith("SONNET") or cleaned.startswith("TAKE TRADE") or cleaned.startswith("BUY") or cleaned.startswith("STRONG BUY"):
        return "SONNET_REVIEW"
    if cleaned.startswith("WAIT") or cleaned.startswith("WATCH") or cleaned.startswith("HOLD"):
        return "WATCH"
    if cleaned.startswith("SKIP") or cleaned.startswith("AVOID") or cleaned.startswith("SELL"):
        return "SKIP"

    return "SKIP"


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
    Scan a single stock with Groq (primary) or Haiku (fallback).

    Args:
        symbol:         Trading symbol
        stock_data:     Indicator data dict for this stock
        rag_chunks:     Relevant knowledge chunks from RAG
        market_context: Current market context string
        client:         Anthropic client (fallback) or ignored if Groq is used
        personal_edge:  Personal edge context (optional)

    Returns:
        Tuple of (result_dict, cost_usd)
    """
    news_context = stock_data.get("_news_context", "")
    if not news_context:
        try:
            news_items = get_stock_news(symbol, limit=3)
            news_context = format_for_prompt(news_items)
        except Exception as exc:
            logger.warning("%s: Haiku news auto-fetch failed — %s", symbol, exc)
            news_context = "NEWS: No recent (<=48h) stock news found."

    messages = build_haiku_prompt(
        symbol=symbol,
        stock_data=stock_data,
        rag_chunks=rag_chunks,
        market_context=market_context,
        personal_edge=personal_edge,
        news_context=news_context,
        code_score=stock_data.get("_code_score"),
    )

    # Extract system and user for API call
    system_content = messages[0]["content"]
    user_content = messages[1]["content"]

    # Build system text (flatten from list of blocks if needed)
    if isinstance(system_content, list):
        system_text = "\n\n".join(block.get("text", "") for block in system_content if isinstance(block, dict))
    else:
        system_text = str(system_content)

    input_tokens = 0
    output_tokens = 0
    cache_read = 0
    cache_write = 0
    model_used = ""
    raw_text = None

    if client is not None:
        try:
            response = client.messages.create(
                model=HAIKU_MODEL,
                temperature=0,
                max_tokens=2000,
                system=system_text,
                messages=[{"role": "user", "content": user_content}],
            )

            raw_text = response.content[0].text if hasattr(response, "content") and response.content else ""
            model_used = HAIKU_MODEL

            usage = getattr(response, "usage", None)
            if usage:
                input_tokens = getattr(usage, "input_tokens", 0)
                output_tokens = getattr(usage, "output_tokens", 0)
                cache_read = getattr(usage, "cache_read_input_tokens", 0)
                cache_write = getattr(usage, "cache_creation_input_tokens", 0)
        except Exception as client_exc:
            logger.warning("%s: Passed client failed (%s) — checking fallbacks", symbol, client_exc)
            raw_text = None

    if raw_text is None and _is_groq_available():
        # ─── GROQ PATH (primary — free/cheap) ───
        try:
            from groq import Groq

            groq_client = Groq(api_key=os.getenv("GROQ_API_KEY"))
            response = groq_client.chat.completions.create(
                model=GROQ_MODEL,
                messages=[
                    {"role": "system", "content": system_text},
                    {"role": "user", "content": user_content},
                ],
                temperature=0,
                max_tokens=2000,
            )

            raw_text = response.choices[0].message.content
            model_used = GROQ_MODEL

            # Token usage
            if response.usage:
                input_tokens = response.usage.prompt_tokens or 0
                output_tokens = response.usage.completion_tokens or 0

        except Exception as groq_exc:
            logger.warning("%s: Groq failed (%s), falling back to Anthropic Haiku", symbol, groq_exc)
            # Fall through to Anthropic path below
            raw_text = None

    # ─── ANTHROPIC PATH (fallback or when provider=anthropic) ───
    if raw_text is None:
        try:
            from anthropic import Anthropic
            anthropic_client = Anthropic()

            response = anthropic_client.messages.create(
                model=HAIKU_MODEL,
                max_tokens=2000,
                system=system_text,
                messages=[{"role": "user", "content": user_content}],
            )

            raw_text = response.content[0].text
            model_used = HAIKU_MODEL

            # Token usage
            usage = getattr(response, "usage", None)
            if usage:
                input_tokens = getattr(usage, "input_tokens", 0)
                output_tokens = getattr(usage, "output_tokens", 0)
                cache_read = getattr(usage, "cache_read_input_tokens", 0)
                cache_write = getattr(usage, "cache_creation_input_tokens", 0)

        except Exception as anthropic_exc:
            logger.warning("%s: All LLM providers failed (%s)", symbol, anthropic_exc)
            cs = stock_data.get("_code_score", {})
            cs_score = cs.get("total_score", 0)
            cs_verdict = cs.get("verdict", "SONNET_REVIEW" if cs_score >= 5 else "SKIP")
            return {
                "symbol": symbol,
                "score": cs_score,
                "final_score": cs_score,
                "verdict": cs_verdict,
                "error": f"LLM calls failed: {anthropic_exc}",
            }, 0.0

    # Parse response
    cleaned = _strip_json_fences(raw_text)

    try:
        result = json.loads(cleaned, strict=False)
    except json.JSONDecodeError as exc:
        # Retry: extract JSON more aggressively
        retry_success = False
        first_brace = raw_text.find("{")
        last_brace = raw_text.rfind("}")
        if first_brace != -1 and last_brace > first_brace:
            try:
                result = json.loads(raw_text[first_brace:last_brace + 1], strict=False)
                retry_success = True
                logger.info("%s: JSON retry succeeded", symbol)
            except json.JSONDecodeError:
                pass

        if not retry_success:
            cs = stock_data.get("_code_score", {})
            cs_score = cs.get("total_score", 0)
            cs_verdict = "SKIP"
            logger.warning("%s: JSON parse failed: %s | Quarantined to SKIP", symbol, exc)
            result = {
                "symbol": symbol,
                "score": cs_score,
                "final_score": cs_score,
                "verdict": cs_verdict,
                "error": f"JSON parse failed: {exc}",
                "raw_response": raw_text[:300] if raw_text else "",
            }

    # Normalise verdict and score
    raw_verdict = result.get("verdict", "SKIP")
    result["verdict"] = normalise_verdict(str(raw_verdict))
    result["score"] = float(result.get("score", result.get("final_score", 0)))
    result["symbol"] = symbol

    # ─── AMENDMENT 1: Enforce reason_category + reject invalid adjustments ───
    _VALID_REASON_CATEGORIES = {"NEWS", "VOLUME_CHARACTER", "SECTOR", "MTF", "OTHER"}
    _INDICATOR_VOCABULARY = re.compile(
        r"\b(RSI|EMA|MACD|crossover|oversold|overbought|moving average|bollinger|volume ratio)\b",
        re.IGNORECASE,
    )
    # Promotable categories (allowed to push score across boundary upward)
    _PROMOTABLE_CATEGORIES = {"NEWS", "SECTOR"}

    adjustment = result.get("adjustment", 0)
    reason_category = result.get("reason_category", "").upper()
    adjustment_reason = result.get("adjustment_reason", "")

    # Validate: reject adjustment if category missing/invalid or reason uses indicator vocab
    adjustment_rejected = False
    reject_reason = ""

    if adjustment != 0:
        if reason_category not in _VALID_REASON_CATEGORIES:
            adjustment_rejected = True
            reject_reason = f"Invalid reason_category: '{reason_category}'"
        elif _INDICATOR_VOCABULARY.search(adjustment_reason):
            adjustment_rejected = True
            reject_reason = f"Reason uses indicator vocabulary (code already scored this)"

    if adjustment_rejected:
        logger.info("%s: Haiku adjustment REJECTED (%s) — zeroing adjustment", symbol, reject_reason)
        result["adjustment"] = 0
        result["adjustment_rejected"] = True
        result["adjustment_reject_reason"] = reject_reason
        # Recalculate final score from code score
        code_score_val = result.get("code_score", stock_data.get("_code_score", {}).get("total_score", 0))
        result["final_score"] = code_score_val
        result["score"] = float(code_score_val)
    else:
        result["adjustment_rejected"] = False

    # ─── AMENDMENT 3: Boundary-cross flagging ───
    code_score_obj = stock_data.get("_code_score", {})
    code_verdict = code_score_obj.get("verdict", "SKIP")
    final_verdict = result.get("verdict", "SKIP")
    code_total = code_score_obj.get("total_score", 0)
    final_score_val = result.get("final_score", result.get("score", 0))

    # Detect boundary cross
    boundary_cross = False
    if code_verdict != final_verdict and adjustment != 0:
        boundary_cross = True
        # Restrict: positive promotion across boundary only allowed for NEWS/SECTOR
        if adjustment > 0 and reason_category not in _PROMOTABLE_CATEGORIES:
            # Revert the promotion — can't upgrade to SONNET_REVIEW on non-verifiable reason
            result["verdict"] = code_verdict
            result["boundary_promotion_blocked"] = True
            logger.info(
                "%s: Boundary promotion BLOCKED (category=%s, not in NEWS/SECTOR)",
                symbol, reason_category,
            )
        else:
            result["boundary_cross"] = True  # Flag for weekly review

    result["boundary_cross"] = boundary_cross

    # Token tracking (already captured above in Groq/Anthropic paths)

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

    with ThreadPoolExecutor(max_workers=1) as executor:
        futures = {}
        for sym in stock_data_map:
            futures[executor.submit(_scan_one, sym)] = sym
            time.sleep(_HAIKU_CALL_DELAY)  # Rate limit: avoid 429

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
