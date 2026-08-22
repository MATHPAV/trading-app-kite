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

GROQ_MODEL: str = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
_CALL_DELAY: float = float(os.getenv("GROQ_CALL_DELAY", "0"))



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
        groq_client = Groq(api_key=os.getenv("GROQ_API_KEY"), timeout=15.0)
        candidate_models = [GROQ_MODEL, "openai/gpt-oss-120b", "gpt-oss-120b"]
        response = None
        for m in candidate_models:
            try:
                response = groq_client.chat.completions.create(
                    model=m,
                    messages=[
                        {"role": "system", "content": system_text},
                        {"role": "user", "content": user_content},
                    ],
                    temperature=0,
                    max_tokens=2000,
                )
                if response:
                    break
            except Exception:
                continue

        if not response:
            raise ValueError(f"No response from Groq models: {candidate_models}")

        raw_text = response.choices[0].message.content


    except Exception as exc:
        logger.warning("%s: Groq API call failed (%s) — falling back to deterministic Code Scorer", symbol, exc)
        cs = stock_data.get("_code_score", {})
        cs_score = cs.get("total_score", 0)
        cs_verdict = cs.get("verdict", "SONNET_REVIEW" if cs_score >= 5 else "SKIP")
        return {
            "symbol": symbol,
            "score": cs_score,
            "verdict": cs_verdict,
            "error": str(exc),
        }, 0.0


    # Parse JSON
    cleaned = _strip_json(raw_text)
    result = None
    try:
        result = json.loads(cleaned, strict=False)
    except Exception:
        try:
            result = json.loads(cleaned)
        except Exception:
            first = raw_text.find("{")
            last = raw_text.rfind("}")
            if first != -1 and last > first:
                try:
                    result = json.loads(raw_text[first:last + 1], strict=False)
                except Exception:
                    pass

    if not result or not isinstance(result, dict):
        cs = stock_data.get("_code_score", {})
        cs_score = cs.get("total_score", 0)
        cs_verdict = cs.get("verdict", "SONNET_REVIEW" if cs_score >= 5 else "SKIP")
        result = {
            "symbol": symbol,
            "score": cs_score,
            "final_score": cs_score,
            "verdict": cs_verdict,
            "error": "JSON parse failed — preserved Code Scorer score",
        }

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
    from concurrent.futures import ThreadPoolExecutor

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

    def _worker(sym_data):
        sym, stock_data = sym_data
        rag_chunks = rag_retriever.retrieve(stock_data, top_k=3) if rag_retriever else []
        res, _ = scan_single(sym, stock_data, rag_chunks, market_context, _pe)
        return sym, res

    with ThreadPoolExecutor(max_workers=5) as executor:
        results = dict(executor.map(_worker, stock_data_map.items()))

    logger.info("Groq scan complete: %d stocks", len(results))
    return results, 0.0

