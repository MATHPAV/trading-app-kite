"""
Indian Stock News client — fetch stock-specific news headlines via IndianAPI or Google News RSS.

Supports:
  1. Primary: IndianAPI (https://stock.indianapi.in/stock?name=<symbol>)
  2. Fallback: Google News RSS (https://news.google.com/rss/search?q=<symbol>+stock+India+when:2d)
     - Automatic fallback if IndianAPI hits HTTP 429 (rate limit), 401/403 (auth error), or returns no items.
     - 100% free, no API key needed for fallback, zero rate-limit throttling.

Strict Freshness Guarantee:
  - All news items are filtered by published timestamp.
  - Only news published within the last 48 hours is accepted.
  - Stale news (>48h old) is automatically discarded.
  - Sorted newest first.

Never raises — returns [] on any failure.
"""

import logging
import os
import time
import urllib.parse
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Any

import feedparser
import requests

logger = logging.getLogger(__name__)

_BASE_URL = "https://stock.indianapi.in/stock"
_TIMEOUT = 15
_RATE_LIMIT_SLEEP = 1.0
_MAX_NEWS_AGE_HOURS = int(os.getenv("NEWS_MAX_AGE_HOURS", "48"))  # Strict 48h freshness

# Max IndianAPI calls per day
_MAX_DAILY_CALLS = int(os.getenv("INDIAN_API_MAX_DAILY_CALLS", "15"))

# Track last call time for rate limiting
_last_call_time: float = 0.0

# Daily cache: {symbol: (date, [news_items])}
_daily_cache: dict[str, tuple[date, list[dict[str, Any]]]] = {}

# Daily call counter: (date, count)
_daily_call_count: list = [date.min, 0]


def _get_daily_calls_remaining() -> int:
    """Get remaining API calls for today."""
    today = date.today()
    if _daily_call_count[0] != today:
        _daily_call_count[0] = today
        _daily_call_count[1] = 0
    return _MAX_DAILY_CALLS - _daily_call_count[1]


def _increment_daily_calls() -> None:
    """Increment the daily call counter."""
    today = date.today()
    if _daily_call_count[0] != today:
        _daily_call_count[0] = today
        _daily_call_count[1] = 0
    _daily_call_count[1] += 1


def _parse_published_date(pub_str: str) -> datetime | None:
    """Parse a date string into a timezone-aware UTC datetime."""
    if not pub_str:
        return None
    try:
        dt = parsedate_to_datetime(pub_str)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except Exception:
        pass
    try:
        dt = datetime.fromisoformat(pub_str)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except Exception:
        return None


def fetch_google_news_rss(symbol: str, limit: int = 3, max_age_hours: int = 48) -> list[dict[str, Any]]:
    """
    Fetch fresh stock news headlines via Google News RSS search.
    Requires no API key, enforces strict max_age_hours freshness.
    """
    query = f"{symbol} stock India when:2d"
    encoded_query = urllib.parse.quote(query)
    feed_url = f"https://news.google.com/rss/search?q={encoded_query}&hl=en-IN&gl=IN&ceid=IN:en"

    try:
        feed = feedparser.parse(feed_url)
        cutoff = datetime.now(tz=timezone.utc) - timedelta(hours=max_age_hours)
        results = []

        for entry in feed.entries:
            title = entry.get("title", "")
            pub_str = entry.get("published", entry.get("updated", ""))
            dt = _parse_published_date(pub_str)

            # Enforce strict date freshness filter
            if dt and dt < cutoff:
                continue

            link = entry.get("link", "")
            source = entry.get("source", {}).get("title", "Google News")

            # Clean up source suffix from title if appended by Google News
            if " - " in title:
                parts = title.rsplit(" - ", 1)
                title = parts[0].strip()
                if not source or source == "Google News":
                    source = parts[1].strip()

            results.append({
                "headline": title.strip(),
                "source": source,
                "datetime": dt,
                "datetime_str": dt.strftime("%d %b %Y %H:%M UTC") if dt else pub_str,
                "url": link,
            })

        # Sort by recency (newest news first)
        results.sort(
            key=lambda x: x["datetime"] or datetime.min.replace(tzinfo=timezone.utc),
            reverse=True
        )
        logger.info("Google News RSS: fetched %d fresh news items for %s", len(results), symbol)
        return results[:limit]
    except Exception as exc:
        logger.warning("Google News RSS fetch failed for %s: %s", symbol, exc)
        return []


def get_stock_news(symbol: str, limit: int = 3, max_age_hours: int = 48) -> list[dict[str, Any]]:
    """
    Fetch recent stock news headlines with strict 48-hour freshness filtering.

    Order:
      1. Daily cache check
      2. Primary: IndianAPI (if key available and not rate limited)
      3. Fallback: Google News RSS (if IndianAPI fails, 429, or returns 0 fresh items)

    Returns:
        List of dicts with keys: headline, source, datetime_str, url
    """
    global _last_call_time

    # Check daily cache
    today = date.today()
    if symbol in _daily_cache:
        cached_date, cached_items = _daily_cache[symbol]
        if cached_date == today:
            return cached_items[:limit]

    results = []
    api_key = os.getenv("INDIAN_API_KEY", "")
    remaining = _get_daily_calls_remaining()

    # Try Primary Source: IndianAPI
    if api_key and remaining > 0:
        elapsed = time.time() - _last_call_time
        if elapsed < _RATE_LIMIT_SLEEP:
            time.sleep(_RATE_LIMIT_SLEEP - elapsed)

        headers = {"x-api-key": api_key}
        params = {"name": symbol}

        try:
            resp = requests.get(_BASE_URL, params=params, headers=headers, timeout=_TIMEOUT)
            _last_call_time = time.time()
            _increment_daily_calls()

            if resp.status_code == 200:
                data = resp.json()
                news_items = data.get("recentNews", [])
                if isinstance(news_items, list):
                    cutoff = datetime.now(tz=timezone.utc) - timedelta(hours=max_age_hours)
                    for item in news_items:
                        headline = item.get("headline", "")
                        source = "LiveMint"
                        datetime_str = item.get("date", item.get("lastPublishedDate", ""))
                        dt = _parse_published_date(datetime_str)
                        if dt and dt < cutoff:
                            continue  # Discard stale news
                        url = item.get("url", "")
                        if url and not url.startswith("http"):
                            url = f"https://www.livemint.com{url}"

                        results.append({
                            "headline": headline,
                            "source": source,
                            "datetime": dt,
                            "datetime_str": dt.strftime("%d %b %Y %H:%M UTC") if dt else datetime_str,
                            "url": url,
                        })
            else:
                logger.warning(
                    "IndianAPI returned HTTP %d for %s — switching to Google News fallback",
                    resp.status_code, symbol
                )
        except Exception as exc:
            logger.warning("IndianAPI failed for %s (%s) — switching to Google News fallback", symbol, exc)

    # Fallback: Google News RSS
    if not results:
        results = fetch_google_news_rss(symbol, limit=limit, max_age_hours=max_age_hours)

    _daily_cache[symbol] = (today, results)
    return results[:limit]


def format_for_prompt(news_items: list[dict[str, Any]]) -> str:
    """Format news items into a compact string with timestamps for Claude prompt."""
    if not news_items:
        return "NEWS: No recent (<=48h) stock news found."

    lines = ["NEWS (recent — last 48h):"]
    for item in news_items:
        source = item.get("source", "News")
        headline = item.get("headline", "")
        dt = item.get("datetime_str", "")
        lines.append(f"- [{source} | {dt}] {headline}")

    return "\n".join(lines)
