"""
Groq Scanner — Primary Scanner using Groq API (free tier).

Replaces Haiku entirely. No Anthropic fallback.
Does qualitative ±1 adjustment on code-scored stocks.
"""

import json
import logging
import os
import re
import time
from typing import Any

from scanner.prompt_builder import build_haiku_prompt

logger = logging.getLogger(__name__)

GROQ_MODEL: str = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
_CALL_DELAY: float = float(os.getenv("GROQ_CALL_DELAY", "2"))

# Verdict normalisation for Primary Scanner output
_VERDICT_MAP = {
    "SONNET_REVIEW": "SONNET_REVIEW",
    "SONNET REVIEW": "SONNET_REVIEW",
    "REVIEW": "SONNET_REVIEW",
    "TAKE TRADE": "SONNET_REVIEW",
    "BUY": "SONNET_REVIEW",
    "WATCH": "WATCH",
    "WAIT": "WATCH",
    "HOLD": "WATCH",
    "SKIP": "SKIP",
    "AVOID": "SKIP",
    "NO": "SKIP",
}


def _normalise_verdict(raw: str) -> str:
    cleaned = raw.strip().upper()
    if cleaned in _VERDICT_MAP:
        return _VERDICT_MAP[cleaned]
    if cleaned.startswith("SONNET") or cleaned.startswith("TAKE") or cleaned.startswith("BUY"):
        return "SONNET_REVIEW"
    if cleaned.startswith("WAIT") or cleaned.startswith("WATCH") or cleaned.startswith("HOLD"):
        return "WATCH"
    return "SKIP"


def _strip_json(text: str) -> str:
    """Extract JSON from response text."""
    text = text.strip()
    if "```json" in text:
        start = text.index("```json") + 7
        end = text.find("```", start)
        text = text[start:end].strip() if end != -1 else text[start:].strip()
    elif text.startswith("```"):
        text = text[3:]
        end = text.find("```")
        text = text[:end].strip() if end != -1 else text.strip()
    first = text.find("{")
    last = text.rfind("}")
    if first != -1 and last > first:
        text = text[first:last + 1]
    return text


def scan_single(
    symbol: str,
    stock_data: dict[str, Any],
    rag_chunks: list[str],
    market_context: str,
    personal_edge: str = "",
) -> tuple[dict[str, Any], float]:
    """
    Scan a single stock with Groq.

    Returns:
        Tuple of (result_dict, cost_usd)  — cost is always 0 on free tier.
    """
    from groq import Groq

    messages = build_haiku_prompt(
        symbol=symbol,
        stock_data=stock_data,
        rag_chunks=rag_chunks,
        market_context=market_context,
        personal_edge=personal_edge,
        news_context=stock_data.get("_news_context", ""),
        code_score=stock_data.get("_code_score"),
    )

    # Build system text
    system_content = messages[0]["content"]
    if isinstance(system_content, list):
        system_text = "\n\n".join(block.get("text", "") for block in system_content if isinstance(block, dict))
    else:
        system_text = str(system_content)

    user_content = messages[1]["content"]

    try:
        groq_client = Groq(api_key=os.getenv("GROQ_API_KEY"))
        response = groq_client.chat.completions.create(
            model=GROQ_MODEL,
            messages=[
                {"role": "system", "content": system_text},
                {"role": "user", "content": user_content},
            ],
            temperature=0,
            max_tokens=500,
        )

        raw_text = response.choices[0].message.content
    except Exception as exc:
        logger.error("%s: Groq call failed: %s", symbol, exc)
        return {
            "symbol": symbol,
            "score": 0,
            "verdict": "SKIP",
            "error": str(exc),
        }, 0.0

    # Parse JSON
    cleaned = _strip_json(raw_text)
    try:
        result = json.loads(cleaned)
    except json.JSONDecodeError:
        first = raw_text.find("{")
        last = raw_text.rfind("}")
        if first != -1 and last > first:
            try:
                result = json.loads(raw_text[first:last + 1])
            except json.JSONDecodeError:
                result = {"symbol": symbol, "score": 0, "verdict": "SKIP", "error": "JSON parse failed"}
        else:
            result = {"symbol": symbol, "score": 0, "verdict": "SKIP", "error": "JSON parse failed"}

    # Normalise
    result["verdict"] = _normalise_verdict(str(result.get("verdict", "SKIP")))
    result["score"] = float(result.get("score", result.get("final_score", 0)))
    result["symbol"] = symbol

    # Enforcement (same logic as before — reject invalid adjustments)
    _VALID_CATEGORIES = {"NEWS", "VOLUME_CHARACTER", "SECTOR", "MTF", "OTHER"}
    _INDICATOR_VOCAB = re.compile(
        r"\b(RSI|EMA|MACD|crossover|oversold|overbought|moving average|bollinger|volume ratio)\b",
        re.IGNORECASE,
    )

    adjustment = result.get("adjustment", 0)
    reason_category = result.get("reason_category", "").upper()
    adjustment_reason = result.get("adjustment_reason", "")

    if adjustment != 0:
        if reason_category not in _VALID_CATEGORIES or _INDICATOR_VOCAB.search(adjustment_reason):
            result["adjustment"] = 0
            result["adjustment_rejected"] = True
        else:
            result["adjustment_rejected"] = False
    else:
        result["adjustment_rejected"] = False

    logger.info("%s: score=%.1f verdict=%s (Groq)", symbol, result["score"], result["verdict"])
    return result, 0.0  # Free tier = $0


def scan_all(
    stock_data_map: dict[str, dict[str, Any]],
    rag_retriever: Any,
    market_context: str,
    personal_edge: str = "",
) -> tuple[dict[str, dict[str, Any]], float]:
    """
    Scan all stocks with Groq (sequential, rate-limited).

    Returns:
        Tuple of (results_dict, total_cost_usd)
    """
    results = {}

    for sym, stock_data in stock_data_map.items():
        rag_chunks = rag_retriever.retrieve(stock_data, top_k=3)

        # Load personal edge
        _pe = personal_edge
        if not _pe:
            try:
                from pathlib import Path
                edge_file = Path(__file__).parent.parent / "knowledge" / "personal" / "personal_edge.md"
                if edge_file.exists():
                    content = edge_file.read_text(encoding="utf-8")
                    if len(content) > 50:
                        _pe = content
            except Exception:
                pass

        result, cost = scan_single(sym, stock_data, rag_chunks, market_context, _pe)
        results[sym] = result
        time.sleep(_CALL_DELAY)

    logger.info("Groq scan complete: %d stocks", len(results))
    return results, 0.0
