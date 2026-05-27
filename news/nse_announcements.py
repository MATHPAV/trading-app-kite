"""
NSE Announcements — fetch official corporate filings from NSE India.

Never raises — returns [] on any failure.

KNOWN RISK — NSE API reliability:
  NSE may block requests (anti-scraping). This is handled gracefully —
  Finnhub covers critical news. If NSE announcements stop working:
    Option A: Switch to nsepython library
    Option B: Parse NSE XML corporate feed directly
    Option C: Accept Finnhub-only news (already working)
  Priority: Low — only address if Finnhub is also missing key news.
"""

import logging
from typing import Any

import requests

logger = logging.getLogger(__name__)

_BASE_URL = "https://www.nseindia.com/api/corp-info"
_TIMEOUT = 5
_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Accept": "application/json",
    "Referer": "https://www.nseindia.com",
}


def get_announcements(symbol: str, limit: int = 3) -> list[dict[str, Any]]:
    """
    Fetch corporate announcements for an NSE stock.

    Args:
        symbol: NSE trading symbol, e.g. "RELIANCE"
        limit:  Max announcements to return (default 3)

    Returns:
        List of dicts with keys: subject, body, date
        Returns [] on any failure.
    """
    params = {
        "symbol": symbol,
        "corpType": "announcement",
    }

    try:
        resp = requests.get(
            _BASE_URL, params=params, headers=_HEADERS, timeout=_TIMEOUT
        )

        if resp.status_code != 200:
            logger.warning(
                "NSE returned %d for %s announcements", resp.status_code, symbol
            )
            return []

        data = resp.json()
    except Exception as exc:
        logger.warning("NSE announcements request failed for %s: %s", symbol, exc)
        return []

    # NSE returns various formats — handle both list and dict with "data" key
    items = []
    if isinstance(data, list):
        items = data
    elif isinstance(data, dict):
        items = data.get("data", data.get("announcements", []))

    results = []
    for item in items[:limit]:
        results.append({
            "subject": item.get("subject", item.get("desc", "")),
            "body": item.get("body", item.get("attchmntText", "")),
            "date": item.get("date", item.get("an_dt", "")),
        })

    return results


def format_for_prompt(announcements: list[dict[str, Any]]) -> str:
    """Format announcements into a compact string for Claude prompt."""
    if not announcements:
        return "NSE ANNOUNCEMENTS: None."

    lines = ["NSE ANNOUNCEMENTS:"]
    for item in announcements:
        subject = item.get("subject", "")
        dt = item.get("date", "")
        lines.append(f"- {subject} ({dt})")

    return "\n".join(lines)
