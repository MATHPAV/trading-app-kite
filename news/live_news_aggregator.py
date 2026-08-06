"""
Live News Aggregator — prioritized news feed by impact and relevance.

Tier 1: 🔴 CRITICAL — Market-wide (RBI, circuit breakers, GDP)
Tier 2: 🟠 HIGH — Your open positions (earnings, regulatory)
Tier 3: 🟡 MEDIUM — Your watchlist (breakouts, volume)
Tier 4: ⚪ LOW — General market (commodities, global)
"""

import logging
import time
from datetime import datetime
from typing import Any

from news import finnhub_client, nse_announcements, macro_news

logger = logging.getLogger(__name__)

# Critical market keywords
_CRITICAL_KEYWORDS = [
    "rbi", "repo rate", "interest rate", "mpc decision",
    "budget", "fiscal", "government announcement",
    "gdp", "inflation", "unemployment", "cpi",
    "nifty", "sensex", "circuit breaker", "limit up", "limit down",
    "market crash", "stock market", "equity market",
    "recession", "trade war", "geopolitical", "sanctions",
    "global recession", "war", "terrorism",
]

# High impact keywords for position news
_HIGH_IMPACT_KEYWORDS = {
    "earnings": 5, "result": 5, "profit": 4,
    "dividend": 4, "acquisition": 5, "merger": 5,
    "regulatory": 4, "penalty": 4, "sebi": 4,
    "management": 3, "resignation": 3,
    "breakout": 2, "volume surge": 3,
    "upgrade": 3, "downgrade": 4,
}


class LiveNewsAggregator:
    """Fetches and prioritizes news by trading impact."""

    def __init__(self):
        self._cache: dict[str, Any] = {}
        self._cache_time: dict[str, float] = {}

    def get_prioritized_news(
        self,
        open_positions: list[dict],
        watchlist: dict[str, Any],
        limit_total: int = 16,
    ) -> dict[str, list[dict]]:
        """
        Get all news and prioritize by impact.

        Args:
            open_positions: List of open trade dicts from journal
            watchlist:      Dict of scan results (symbol → result)
            limit_total:    Max total news items

        Returns:
            Dict with keys: tier1_critical, tier2_positions,
                           tier3_watchlist, tier4_general, status
        """
        all_news = []
        source_status: dict[str, str] = {
            "finnhub": "healthy",
            "macro_rss": "healthy",
        }

        # 1. Macro news (market-wide)
        macro_items = []
        try:
            macro_items = macro_news.get_macro_headlines(limit=10)
            for item in macro_items:
                all_news.append(self._normalize_news(item, source_type="macro"))
        except Exception as exc:
            logger.warning("Macro news fetch failed: %s", exc)
            macro_items = []

        # Determine macro_rss health
        if not macro_items:
            # No items returned — could be all stale or fetch failure
            source_status["macro_rss"] = "failed"
        else:
            source_status["macro_rss"] = "healthy"

        # 2. News for open positions
        open_symbols = [pos.get("symbol", "") for pos in (open_positions or [])]
        finnhub_success_count = 0
        finnhub_total_count = 0

        for symbol in open_symbols[:5]:
            finnhub_total_count += 1
            try:
                items = finnhub_client.get_stock_news(symbol, limit=3)
                if items:
                    finnhub_success_count += 1
                for item in items:
                    normalized = self._normalize_news(item, source_type="stock")
                    normalized["related_symbol"] = symbol
                    all_news.append(normalized)
            except Exception:
                pass

        # 3. News for watchlist stocks
        watchlist_symbols = list((watchlist or {}).keys())[:5]
        for symbol in watchlist_symbols:
            finnhub_total_count += 1
            try:
                items = finnhub_client.get_stock_news(symbol, limit=2)
                if items:
                    finnhub_success_count += 1
                for item in items:
                    normalized = self._normalize_news(item, source_type="stock")
                    normalized["related_symbol"] = symbol
                    all_news.append(normalized)
            except Exception:
                pass

        # Determine finnhub health
        if finnhub_total_count == 0:
            # No Finnhub calls made — mark as healthy (nothing to fail)
            source_status["finnhub"] = "healthy"
        elif finnhub_success_count == 0:
            source_status["finnhub"] = "failed"
        elif finnhub_success_count < finnhub_total_count:
            source_status["finnhub"] = "degraded"
        else:
            source_status["finnhub"] = "healthy"

        # Determine overall status
        statuses = list(source_status.values())
        if all(s == "failed" for s in statuses):
            overall = "failed"
        elif all(s == "healthy" for s in statuses):
            overall = "healthy"
        else:
            overall = "degraded"

        # Prioritize
        result = self._prioritize(all_news, open_symbols, watchlist_symbols)

        # Add status to response
        result["status"] = {
            "finnhub": source_status["finnhub"],
            "macro_rss": source_status["macro_rss"],
            "overall": overall,
        }

        return result

    def _normalize_news(self, item: dict, source_type: str) -> dict:
        """Normalize news item to standard format."""
        if source_type == "macro":
            return {
                "title": item.get("title", ""),
                "source": item.get("source", "RSS"),
                "published": item.get("published", ""),
                "url": item.get("url", ""),
                "timestamp": int(time.time()),
                "sentiment": self._detect_sentiment(item.get("title", "")),
                "related_symbol": "",
            }
        else:
            return {
                "title": item.get("headline", ""),
                "source": item.get("source", "Finnhub"),
                "published": item.get("datetime_str", ""),
                "url": item.get("url", ""),
                "timestamp": int(time.time()),
                "sentiment": self._detect_sentiment(item.get("headline", "")),
                "related_symbol": "",
            }

    def _prioritize(
        self,
        all_news: list[dict],
        open_symbols: list[str],
        watchlist_symbols: list[str],
    ) -> dict[str, list[dict]]:
        """Categorize news into tiers."""
        tiers = {
            "tier1_critical": [],
            "tier2_positions": [],
            "tier3_watchlist": [],
            "tier4_general": [],
        }

        seen_titles: set[str] = set()

        for news in all_news:
            title = news.get("title", "").strip()
            if not title or title.lower() in seen_titles:
                continue
            seen_titles.add(title.lower())

            title_lower = title.lower()
            related = news.get("related_symbol", "")

            # Tier 1: Critical market news
            if self._is_critical(news):
                tiers["tier1_critical"].append(news)

            # Tier 2: Open position news
            elif related in open_symbols or any(
                sym.lower() in title_lower for sym in open_symbols if sym
            ):
                news["impact_score"] = self._get_impact_score(news)
                tiers["tier2_positions"].append(news)

            # Tier 3: Watchlist news
            elif related in watchlist_symbols or any(
                sym.lower() in title_lower for sym in watchlist_symbols if sym
            ):
                tiers["tier3_watchlist"].append(news)

            # Tier 4: General
            else:
                tiers["tier4_general"].append(news)

        # Sort and limit
        tiers["tier1_critical"] = tiers["tier1_critical"][:3]
        tiers["tier2_positions"] = sorted(
            tiers["tier2_positions"],
            key=lambda x: x.get("impact_score", 0),
            reverse=True,
        )[:5]
        tiers["tier3_watchlist"] = tiers["tier3_watchlist"][:5]
        tiers["tier4_general"] = tiers["tier4_general"][:3]

        return tiers

    def _is_critical(self, news: dict) -> bool:
        """Check if news is critical market-wide."""
        title_lower = news.get("title", "").lower()
        has_keyword = any(kw in title_lower for kw in _CRITICAL_KEYWORDS)
        sentiment = news.get("sentiment", "neutral")
        return has_keyword and sentiment in ("positive", "negative")

    def _get_impact_score(self, news: dict) -> int:
        """Score news impact (higher = more urgent)."""
        score = 0
        title_lower = news.get("title", "").lower()

        # Sentiment
        if news.get("sentiment") == "negative":
            score += 3
        elif news.get("sentiment") == "positive":
            score += 2

        # Keywords
        for keyword, impact in _HIGH_IMPACT_KEYWORDS.items():
            if keyword in title_lower:
                score += impact
                break

        return score

    @staticmethod
    def _detect_sentiment(title: str) -> str:
        """Simple keyword-based sentiment detection."""
        title_lower = title.lower()

        negative = ["crash", "fall", "drop", "miss", "loss", "penalty",
                    "downgrade", "sell", "decline", "weak", "cut", "warning"]
        positive = ["beat", "surge", "rise", "gain", "profit", "upgrade",
                    "buy", "strong", "record", "high", "growth", "boost"]

        neg_count = sum(1 for w in negative if w in title_lower)
        pos_count = sum(1 for w in positive if w in title_lower)

        if neg_count > pos_count:
            return "negative"
        elif pos_count > neg_count:
            return "positive"
        return "neutral"
