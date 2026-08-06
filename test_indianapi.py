"""Quick test of IndianAPI stock news via the rewritten client."""
import os
os.environ["INDIAN_API_KEY"] = "sk-live-kFCjfcrdWB7VKkyH7wQLiDbMG1hOIszrvQuIPQp0"

from news.finnhub_client import get_stock_news, format_for_prompt

symbols = ["RELIANCE", "MOTHERSON", "HIRECT", "IFCI"]
for sym in symbols:
    news = get_stock_news(sym, limit=2)
    print(f"{sym}: {len(news)} items")
    for item in news:
        print(f"  - {item['headline'][:60]}")
    print()

# Test format_for_prompt
news = get_stock_news("RELIANCE", limit=3)
print(format_for_prompt(news))
