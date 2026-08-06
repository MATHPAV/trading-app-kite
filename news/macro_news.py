"""
Macro News — fetch market-wide headlines from RSS feeds.

Sources:
  - Economic Times Markets RSS
  - Google News India Business RSS

Never raises — returns [] on any failure.
"""

import logging
import os
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Any

import feedparser

logger = logging.getLogger(__name__)

_ET_FEED = "https://economictimes.indiatimes.com/markets/stocks/rssfeeds/2146842.cms"
_MC_FEED = "https://www.moneycontrol.com/rss/marketreports.xml"
_GOOGLE_FEED = (
    "https://news.google.com/rss/search?"
    "q=NSE+OR+BSE+OR+Nifty+OR+Sensex+when:1d&hl=en-IN&gl=IN&ceid=IN:en"
)
_TIMEOUT = 10

_STALENESS_THRESHOLD_SECONDS = int(os.getenv("NEWS_STALENESS_THRESHOLD", "86400"))  # 24 hours


def _parse_published_date(published_str: str) -> datetime | None:
    """Try to parse a published date string into a timezone-aware datetime."""
    if not published_str:
        return None
    try:
        return parsedate_to_datetime(published_str)
    except Exception:
        pass
    # Fallback: try ISO format parsing
    try:
        dt = datetime.fromisoformat(published_str)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except Exception:
        return None


def _fetch_feed(url: str) -> list[dict[str, Any]]:
    """Fetch and parse a single RSS feed. Returns [] on failure."""
    try:
        feed = feedparser.parse(url)
        if feed.bozo and not feed.entries:
            logger.warning("RSS feed parse error for %s", url)
            return []

        cutoff = datetime.now(tz=timezone.utc) - timedelta(seconds=_STALENESS_THRESHOLD_SECONDS)

        results = []
        all_stale = True
        oldest_date_str = None

        for entry in feed.entries:
            published = entry.get("published", entry.get("updated", ""))
            parsed_date = _parse_published_date(published)

            # If we can't parse the date, keep the entry (graceful handling)
            if parsed_date is not None:
                if parsed_date < cutoff:
                    # Track oldest for logging
                    if oldest_date_str is None or published < oldest_date_str:
                        oldest_date_str = published
                    continue  # Skip stale entry
                else:
                    all_stale = False
            else:
                # Can't parse date — keep entry, don't count as stale
                all_stale = False

            results.append({
                "title": entry.get("title", ""),
                "source": feed.feed.get("title", url),
                "published": published,
                "url": entry.get("link", ""),
            })

        # Log warning if all entries were stale (and there were entries)
        if feed.entries and not results and all_stale:
            logger.warning(
                "RSS feed %s returned only stale entries (oldest: %s)",
                url, oldest_date_str
            )

        return results
    except Exception as exc:
        logger.warning("RSS fetch failed for %s: %s", url, exc)
        return []


def get_macro_headlines(limit: int = 5) -> list[dict[str, Any]]:
    """
    Fetch macro market headlines from ET and Google News RSS.

    Args:
        limit: Max headlines to return (default 5)

    Returns:
        List of dicts with keys: title, source, published, url
        Deduplicated by title, sorted by published date descending.
        Returns [] on any failure.
    """
    try:
        et_items = _fetch_feed(_ET_FEED)
        mc_items = _fetch_feed(_MC_FEED)
        google_items = _fetch_feed(_GOOGLE_FEED)

        # Merge and deduplicate by title
        seen_titles: set[str] = set()
        merged = []
        for item in et_items + mc_items + google_items:
            title = item.get("title", "").strip().lower()
            if title and title not in seen_titles:
                seen_titles.add(title)
                merged.append(item)

        # Sort by published (string sort — good enough for RSS dates)
        merged.sort(key=lambda x: x.get("published", ""), reverse=True)

        return merged[:limit]
    except Exception as exc:
        logger.warning("Macro news fetch failed: %s", exc)
        return []


def format_for_prompt(headlines: list[dict[str, Any]]) -> str:
    """Format macro headlines into a compact string for Claude prompt."""
    if not headlines:
        return "MACRO NEWS: No macro headlines."

    lines = ["MACRO NEWS:"]
    for item in headlines:
        title = item.get("title", "")
        source = item.get("source", "")
        published = item.get("published", "")
        lines.append(f"- {title} ({source}, {published})")

    return "\n".join(lines)
