"""
Finnhub news client — fetch stock-specific news headlines.

Rate limit: 60 calls/min (1 second sleep between calls).
Never raises — returns [] on any failure.
"""

import logging
import os
import time
from datetime import date, timedelta
from typing import Any

import requests

logger = logging.getLogger(__name__)

FINNHUB_API_KEY: str = os.getenv("FINNHUB_API_KEY", "")
_BASE_URL = "https://finnhub.io/api/v1/company-news"
_TIMEOUT = 5
_RATE_LIMIT_SLEEP = 1.0

# Track last call time for rate limiting
_last_call_time: float = 0.0


def _to_finnhub_symbol(nse_symbol: str) -> str:
    """Convert NSE symbol to Finnhub format: RELIANCE → RELIANCE.NS"""
    return f"{nse_symbol}.NS"


def get_stock_news(symbol: str, limit: int = 3) -> list[dict[str, Any]]:
    """
    Fetch recent news for an NSE stock from Finnhub.

    Args:
        symbol: NSE trading symbol, e.g. "RELIANCE"
        limit:  Max headlines to return (default 3)

    Returns:
        List of dicts with keys: headline, source, datetime_str, url
        Returns [] if API key missing, request fails, or no news found.
    """
    global _last_call_time

    api_key = FINNHUB_API_KEY or os.getenv("FINNHUB_API_KEY", "")
    if not api_key:
        logger.warning("FINNHUB_API_KEY not set — skipping news for %s", symbol)
        return []

    # Rate limiting
    elapsed = time.time() - _last_call_time
    if elapsed < _RATE_LIMIT_SLEEP:
        time.sleep(_RATE_LIMIT_SLEEP - elapsed)

    finnhub_symbol = _to_finnhub_symbol(symbol)
    today = date.today()
    from_date = today - timedelta(days=7)

    params = {
        "symbol": finnhub_symbol,
        "from": from_date.isoformat(),
        "to": today.isoformat(),
        "token": api_key,
    }

    try:
        resp = requests.get(_BASE_URL, params=params, timeout=_TIMEOUT)
        _last_call_time = time.time()

        if resp.status_code != 200:
            logger.warning(
                "Finnhub returned %d for %s", resp.status_code, symbol
            )
            return []

        data = resp.json()
    except Exception as exc:
        logger.warning("Finnhub request failed for %s: %s", symbol, exc)
        return []

    if not isinstance(data, list):
        return []

    results = []
    for item in data[:limit]:
        results.append({
            "headline": item.get("headline", ""),
            "source": item.get("source", ""),
            "datetime_str": item.get("datetime", ""),
            "url": item.get("url", ""),
        })

    return results


def format_for_prompt(news_items: list[dict[str, Any]]) -> str:
    """Format news items into a compact string for Claude prompt."""
    if not news_items:
        return "NEWS: No recent news found."

    lines = ["NEWS (last 7 days):"]
    for item in news_items:
        source = item.get("source", "Unknown")
        headline = item.get("headline", "")
        dt = item.get("datetime_str", "")
        lines.append(f"- [{source}] {headline} ({dt})")

    return "\n".join(lines)
