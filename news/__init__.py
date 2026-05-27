"""
News package — aggregates stock news, NSE announcements, and macro headlines.

Public API:
    from news import get_all_news
"""

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed

from news import finnhub_client, nse_announcements, macro_news

logger = logging.getLogger(__name__)


def get_all_news(symbol: str) -> str:
    """
    Fetch all news sources in parallel and return combined formatted string.

    Sources:
      - Finnhub stock news
      - NSE corporate announcements
      - Macro market headlines (ET + Google News RSS)

    Never raises — returns partial results if one source fails.
    Total time target: under 10 seconds.
    """
    stock_news_text = ""
    announcements_text = ""
    macro_text = ""

    def _fetch_finnhub():
        items = finnhub_client.get_stock_news(symbol)
        return finnhub_client.format_for_prompt(items)

    def _fetch_nse():
        items = nse_announcements.get_announcements(symbol)
        return nse_announcements.format_for_prompt(items)

    def _fetch_macro():
        items = macro_news.get_macro_headlines()
        return macro_news.format_for_prompt(items)

    with ThreadPoolExecutor(max_workers=3) as executor:
        futures = {
            executor.submit(_fetch_finnhub): "finnhub",
            executor.submit(_fetch_nse): "nse",
            executor.submit(_fetch_macro): "macro",
        }

        for future in as_completed(futures):
            source = futures[future]
            try:
                result = future.result(timeout=10)
                if source == "finnhub":
                    stock_news_text = result
                elif source == "nse":
                    announcements_text = result
                elif source == "macro":
                    macro_text = result
            except Exception as exc:
                logger.warning("News source '%s' failed for %s: %s", source, symbol, exc)

    # Fill defaults for any that failed
    if not stock_news_text:
        stock_news_text = "NEWS: No recent news found."
    if not announcements_text:
        announcements_text = "NSE ANNOUNCEMENTS: None."
    if not macro_text:
        macro_text = "MACRO NEWS: No macro headlines."

    return f"{stock_news_text}\n\n{announcements_text}\n\n{macro_text}"
