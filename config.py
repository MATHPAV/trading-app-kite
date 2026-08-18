"""
App-wide configuration for trading-app-kite.

All settings are loaded from environment variables (via .env).
Never hardcode credentials or thresholds here — use .env for secrets
and this file for non-secret defaults.
"""

import os

from dotenv import load_dotenv

# Load .env from the workspace root
_ENV_PATH = os.path.join(os.path.dirname(__file__), ".env")
load_dotenv(_ENV_PATH, override=True)

# ------------------------------------------------------------------
# Kite Connect credentials (loaded from .env — never commit these)
# ------------------------------------------------------------------
KITE_API_KEY: str = os.getenv("KITE_API_KEY", "")
KITE_API_SECRET: str = os.getenv("KITE_API_SECRET", "")
KITE_ACCESS_TOKEN: str = os.getenv("KITE_ACCESS_TOKEN", "")

# ------------------------------------------------------------------
# Parallelism
# ------------------------------------------------------------------
# Number of worker threads for parallel stock scanning (FR-03)
PARALLEL_WORKERS: int = int(os.getenv("PARALLEL_WORKERS", "3"))

# ------------------------------------------------------------------
# Scanner thresholds
# ------------------------------------------------------------------
# Default confidence threshold for Sonnet verdicts (1-10 scale)
SCANNER_THRESHOLD: int = int(os.getenv("SCANNER_THRESHOLD", "7"))

# Number of stocks to process in test mode
TEST_MODE_STOCK_COUNT: int = int(os.getenv("TEST_MODE_STOCK_COUNT", "5"))

# ------------------------------------------------------------------
# Filter engine
# ------------------------------------------------------------------
# List of active filter module names (without .py extension).
# To disable a filter, remove its name from this list.
# To add a new filter, create filters/<name>.py and add the name here.
ACTIVE_FILTERS: list[str] = [
    "ema_filter",
    "rsi_filter",
    "volume_filter",
    "macd_filter",
]

# RSI filter bounds
RSI_MIN: float = float(os.getenv("RSI_MIN", "45"))
RSI_MAX: float = float(os.getenv("RSI_MAX", "70"))

# Volume filter multiplier (today volume must exceed N × 20-day average)
VOLUME_MULTIPLIER: float = float(os.getenv("VOLUME_MULTIPLIER", "1.5"))

# ------------------------------------------------------------------
# AI models
# ------------------------------------------------------------------
HAIKU_MODEL: str = os.getenv("HAIKU_MODEL", "claude-haiku-4-5-20251001")
SONNET_MODEL: str = os.getenv("SONNET_MODEL", "claude-sonnet-5")
GROQ_MODEL: str = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
LLM_PROVIDER: str = os.getenv("LLM_PROVIDER", "anthropic")

# temperature=0 always — same stock + same data = same verdict
AI_TEMPERATURE: float = 0.0

# Max tokens for Sonnet deep-dive responses
SONNET_MAX_TOKENS: int = int(os.getenv("SONNET_MAX_TOKENS", "3000"))

# ------------------------------------------------------------------
# News
# ------------------------------------------------------------------
FINNHUB_API_KEY: str = os.getenv("FINNHUB_API_KEY", "")  # Legacy — no longer used
INDIAN_API_KEY: str = os.getenv("INDIAN_API_KEY", "")    # IndianAPI for stock news
NEWS_HEADLINES_PER_STOCK: int = int(os.getenv("NEWS_HEADLINES_PER_STOCK", "3"))
MACRO_HEADLINES_COUNT: int = int(os.getenv("MACRO_HEADLINES_COUNT", "5"))

# ------------------------------------------------------------------
# Telegram
# ------------------------------------------------------------------
TELEGRAM_BOT_TOKEN: str = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID: str = os.getenv("TELEGRAM_CHAT_ID", "")

# ------------------------------------------------------------------
# Position sizing (FR-08)
# ------------------------------------------------------------------
CAPITAL: float = float(os.getenv("CAPITAL", "1500000"))          # Rs. 15,00,000
MAX_RISK_PER_TRADE: float = float(os.getenv("MAX_RISK_PER_TRADE", "15000"))   # Rs. 15,000
MAX_POSITION_VALUE: float = float(os.getenv("MAX_POSITION_VALUE", "225000"))  # Rs. 2,25,000

# ------------------------------------------------------------------
# Self-learning
# ------------------------------------------------------------------
# Minimum closed trades before self-learning runs
SELF_LEARNING_MIN_TRADES: int = int(os.getenv("SELF_LEARNING_MIN_TRADES", "20"))
