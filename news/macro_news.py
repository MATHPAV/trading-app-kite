"""
Macro News — fetch market-wide headlines from RSS feeds.

Sources:
  - Economic Times Markets RSS
  - Google News India Business RSS

Never raises — returns [] on any failure.
"""

import logging
from typing import Any

import feedparser

logger = logging.getLogger(__name__)

_ET_FEED = "https://economictimes.indiatimes.com/markets/rss.cms"
_GOOGLE_FEED = (
    "https://news.google.com/rss/search?"
    "q=india+stock+market+nifty+RBI+budget&hl=en-IN&gl=IN&ceid=IN:en"
)
_TIMEOUT = 10


def _fetch_feed(url: str) -> list[dict[str, Any]]:
    """Fetch and parse a single RSS feed. Returns [] on failure."""
    try:
        feed = feedparser.parse(url)
        if feed.bozo and not feed.entries:
            logger.warning("RSS feed parse error for %s", url)
            return []

        results = []
        for entry in feed.entries:
            published = entry.get("published", entry.get("updated", ""))
            results.append({
                "title": entry.get("title", ""),
                "source": feed.feed.get("title", url),
                "published": published,
                "url": entry.get("link", ""),
            })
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
        google_items = _fetch_feed(_GOOGLE_FEED)

        # Merge and deduplicate by title
        seen_titles: set[str] = set()
        merged = []
        for item in et_items + google_items:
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
