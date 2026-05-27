"""
Journal Intelligence — Claude-powered analysis of open positions.

Analyses each open trade against live data and news to recommend
Hold / Add / Exit.
"""

import json
import logging
from typing import Any, Callable, Optional

import config
from scanner.haiku_scanner import _strip_json_fences

logger = logging.getLogger(__name__)

SONNET_MODEL: str = config.SONNET_MODEL


def analyse_position(
    trade: dict[str, Any],
    live_data: dict[str, Any],
    news_context: str,
    client: Any,
) -> dict[str, Any]:
    """
    Analyse a single open position using Claude Sonnet.

    Args:
        trade:        Trade dict from journal_db
        live_data:    Live quote dict from kite_handler.get_quote()
        news_context: News string from news.get_all_news()
        client:       Anthropic client instance

    Returns:
        Analysis dict with recommendation (Hold/Add/Exit).
        On failure, returns a safe default (Hold).
    """
    symbol = trade.get("symbol", "UNKNOWN")

    system_prompt = (
        "You are reviewing an open swing trade position.\n\n"
        f"TRADE DETAILS:\n"
        f"Symbol: {symbol}\n"
        f"Entry: Rs.{trade.get('entry_price', 0)} on {trade.get('entry_date', '?')}\n"
        f"Stop Loss: Rs.{trade.get('sl', 0)}\n"
        f"Target 1: Rs.{trade.get('t1', 0)}\n"
        f"Target 2: Rs.{trade.get('t2', 'N/A')}\n"
        f"Pattern: {trade.get('pattern', 'Unknown')}\n"
        f"Quantity: {trade.get('quantity', 0)}\n\n"
        f"CURRENT DATA:\n"
        f"CMP: Rs.{live_data.get('ltp', 0)}\n"
        f"Today Volume: {live_data.get('volume', 0)}\n\n"
        f"{news_context}\n\n"
        "Analyse this position and return ONLY JSON:\n"
        "{\n"
        '  "symbol": str,\n'
        '  "cmp": float,\n'
        '  "sl_distance_pct": float,\n'
        '  "t1_distance_pct": float,\n'
        '  "sl_approaching": bool,\n'
        '  "target_approaching": bool,\n'
        '  "thesis_valid": bool,\n'
        '  "recommendation": "Hold" or "Add" or "Exit",\n'
        '  "reason": str,\n'
        '  "updated_sl": float,\n'
        '  "updated_t1": float,\n'
        '  "risk_level": "Low" or "Medium" or "High"\n'
        "}"
    )

    try:
        response = client.messages.create(
            model=SONNET_MODEL,
            max_tokens=500,
            temperature=0,
            system=system_prompt,
            messages=[{"role": "user", "content": "Analyse this position now."}],
        )

        raw_text = response.content[0].text
        cleaned = _strip_json_fences(raw_text)
        result = json.loads(cleaned)
        result["symbol"] = symbol
        return result

    except Exception as exc:
        logger.warning("%s: journal intelligence failed — %s", symbol, exc)
        return {
            "symbol": symbol,
            "recommendation": "Hold",
            "reason": "Analysis failed — hold current position",
            "error": str(exc),
        }


def run_all(
    client: Any,
    kite_handler: Any,
    news_fn: Optional[Callable[[str], str]] = None,
) -> list[dict[str, Any]]:
    """
    Analyse all open positions.

    Args:
        client:       Anthropic client instance
        kite_handler: KiteHandler instance (has .get_quote())
        news_fn:      Optional function(symbol) → news string

    Returns:
        List of analysis result dicts.
    """
    from journal.journal_db import get_open_trades

    open_trades = get_open_trades()

    if not open_trades:
        logger.info("No open trades to analyse.")
        return []

    results = []
    for trade in open_trades:
        symbol = trade.get("symbol", "UNKNOWN")

        try:
            live_data = kite_handler.get_quote(symbol)
        except Exception as exc:
            logger.warning("%s: failed to fetch live quote — %s", symbol, exc)
            live_data = {"ltp": 0, "volume": 0, "open": 0, "high": 0, "low": 0, "close": 0}

        news_context = ""
        if news_fn:
            try:
                news_context = news_fn(symbol)
            except Exception as exc:
                logger.warning("%s: failed to fetch news — %s", symbol, exc)

        result = analyse_position(trade, live_data, news_context, client)
        results.append(result)
        logger.info(
            "%s: recommendation=%s reason=%s",
            symbol,
            result.get("recommendation", "?"),
            result.get("reason", "?"),
        )

    return results
