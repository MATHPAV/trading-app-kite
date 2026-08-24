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
SCANNER_THRESHOLD: int = int(os.getenv("SCANNER_THRESHOLD", "5"))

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
GROQ_MODEL: str = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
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
# Position sizing & Risk Budget (SL_ENTRY_FRAMEWORK v2.4 Rule 5)
# ------------------------------------------------------------------
CAPITAL: float = float(os.getenv("CAPITAL", "1500000"))          # Rs. 15,00,000
TOTAL_CAPITAL_INR: float = CAPITAL
RISK_BUDGET_INR: float = float(os.getenv("RISK_BUDGET_INR", "6000.0"))        # Stage 1: Rs. 6,000 risk
MAX_RISK_PER_TRADE: float = RISK_BUDGET_INR
MAX_POSITION_VALUE_INR: float = float(os.getenv("MAX_POSITION_VALUE_INR", "225000.0")) # Rs. 2,25,000
MAX_POSITION_VALUE: float = MAX_POSITION_VALUE_INR
MAX_ROUNDING_DEVIATION_PCT: float = float(os.getenv("MAX_ROUNDING_DEVIATION_PCT", "15.0")) # Max 15% risk drag on floor()

# ------------------------------------------------------------------
# Stop Depth Bands (SL_ENTRY_FRAMEWORK v2.4 Rule 2)
# ------------------------------------------------------------------
SL_DEPTH_HARD_MIN_PCT: float = float(os.getenv("SL_DEPTH_HARD_MIN_PCT", "3.0"))       # Below 3%: REJECT (whipsaw zone)
SL_DEPTH_PREFERRED_MIN_PCT: float = float(os.getenv("SL_DEPTH_PREFERRED_MIN_PCT", "6.0")) # 6-10%: Preferred band
SL_DEPTH_PREFERRED_MAX_PCT: float = float(os.getenv("SL_DEPTH_PREFERRED_MAX_PCT", "10.0")) # 10%: Max structural depth
SL_DEPTH_HARD_MAX_PCT: float = float(os.getenv("SL_DEPTH_HARD_MAX_PCT", "10.0"))       # Above 10%: REJECT

# ------------------------------------------------------------------
# Expectancy & Target Gates (Rule 4 — Replaces R:R >= 2.0)
# ------------------------------------------------------------------
EXPECTANCY_MIN_PCT: float = float(os.getenv("EXPECTANCY_MIN_PCT", "2.0"))             # Standard bar (Structural target >=5%)
EXPECTANCY_MIN_PCT_RAISED: float = float(os.getenv("EXPECTANCY_MIN_PCT_RAISED", "3.0")) # Raised bar (3-6% depth / Projected)
TARGET_ZONE_MIN_PCT: float = float(os.getenv("TARGET_ZONE_MIN_PCT", "5.0"))           # Target floor: >= 5.0% from entry
REGULATORY_COST_PCT: float = float(os.getenv("REGULATORY_COST_PCT", "0.24"))           # 0.24% round-trip statutory costs
SLIPPAGE_PCT_LIQUID: float = float(os.getenv("SLIPPAGE_PCT_LIQUID", "0.05"))           # Largecap / Nifty 50
SLIPPAGE_PCT_MID: float = float(os.getenv("SLIPPAGE_PCT_MID", "0.20"))                 # Midcap 150
SLIPPAGE_PCT_SMALL: float = float(os.getenv("SLIPPAGE_PCT_SMALL", "0.40"))             # Smallcap 250

# ------------------------------------------------------------------
# Empirical Win Rate & Expectancy Calibration (n=37 Decisive Trades)
# ------------------------------------------------------------------
BASELINE_WIN_RATE: float = float(os.getenv("BASELINE_WIN_RATE", "0.676"))              # 25 Wins / 37 Decisive Trades
WIN_RATE_FALLBACK: float = float(os.getenv("WIN_RATE_FALLBACK", "0.599"))              # Lower confidence bound (67.6% - 1 SE)
WIN_RATE_BEARISH_PENALTY: float = float(os.getenv("WIN_RATE_BEARISH_PENALTY", "0.050")) # -5 pts in Bearish regime (0.549)
WIN_RATE_LOOKBACK_TRADES: int = int(os.getenv("WIN_RATE_LOOKBACK_TRADES", "25"))

# ------------------------------------------------------------------
# Events & Macro Gates (Rules 8, 9, 10)
# ------------------------------------------------------------------
EARNINGS_BLACKOUT_SESSIONS: int = int(os.getenv("EARNINGS_BLACKOUT_SESSIONS", "15"))   # 15 sessions pre/post blackout
MAX_CONCURRENT_POSITIONS: int = int(os.getenv("MAX_CONCURRENT_POSITIONS", "5"))         # Portfolio concurrency cap
DRAWDOWN_WARN_PCT: float = float(os.getenv("DRAWDOWN_WARN_PCT", "-2.0"))
DRAWDOWN_HALT_PCT: float = float(os.getenv("DRAWDOWN_HALT_PCT", "-3.0"))               # Halt new entries at -3% drawdown

# ------------------------------------------------------------------
# Live Intraday Alerts & Cooldowns (Task 5)
# ------------------------------------------------------------------
ALERT_LOSS_PCT: float = float(os.getenv("ALERT_LOSS_PCT", "-5.0"))                     # -5.0% loss threshold
ALERT_LOSS_R: float = float(os.getenv("ALERT_LOSS_R", "-0.70"))                         # -0.70R loss threshold
ALERT_COOLDOWN_HOURS: int = int(os.getenv("ALERT_COOLDOWN_HOURS", "24"))

# ------------------------------------------------------------------
# Batch 3 SL Anchor & ATR Calibration (Rule 1 Revision)
# ------------------------------------------------------------------
ATR_MIN_WARMUP_BARS: int = int(os.getenv("ATR_MIN_WARMUP_BARS", "100"))      # Wilder stability minimum
LARGE_BAR_ATR_MULT: float = float(os.getenv("LARGE_BAR_ATR_MULT", "2.0"))   # Large bar expansion threshold
BASE_LOOKBACK_BARS: int = int(os.getenv("BASE_LOOKBACK_BARS", "20"))         # 20-bar prior base lookback
OL_OH_TOLERANCE_PCT: float = float(os.getenv("OL_OH_TOLERANCE_PCT", "0.001")) # 0.1% tolerance for OL/OH
INSTITUTIONAL_BODY_MIN_PCT: float = float(os.getenv("INSTITUTIONAL_BODY_MIN_PCT", "0.70")) # 70% min body
ANCHOR_ATR_BUFFER: float = float(os.getenv("ANCHOR_ATR_BUFFER", "0.5"))     # 0.5x ATR buffer

# ------------------------------------------------------------------
# Self-learning
# ------------------------------------------------------------------
# Minimum closed trades before self-learning runs
SELF_LEARNING_MIN_TRADES: int = int(os.getenv("SELF_LEARNING_MIN_TRADES", "20"))
