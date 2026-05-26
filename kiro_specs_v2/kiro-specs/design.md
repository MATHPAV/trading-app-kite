# Design — Trading Analysis App v4 (trading-app-kite)

## Architecture Overview

The app is a pipeline. Data flows through 10 layers in a fixed order. Each layer answers one question and passes output to the next.

```
Kite Connect (data)
    ↓
Filter Engine (which stocks?)
    ↓
Indicators (what do technicals say?)
    ↓
News (what is market saying?)
    ↓
AI Scanner — Haiku + Sonnet + RAG + caching (should I trade?)
    ↓
Journal Intelligence (how are open trades?)
    ↓
Self Learning (what has worked historically?)
    ↓
Alerts — Telegram (what do I need to know now?)
    ↓
UI — Streamlit (how do I see and interact?)
    ↓
Reports — PDF + CSV (how do I export?)
```

Two operating modes:
- **EOD mode (5:30 PM):** filter → indicators → news → AI scan → reports → Telegram evening summary
- **Live mode (9:15 AM – 3:30 PM):** monitor open positions → Telegram alerts on events

---

## Folder Structure

```
C:\trading-app-kite\
  .env                        # API keys — never committed to git
  .gitignore
  requirements.txt
  README.md
  config.py                   # App-wide settings and constants

  data/
    __init__.py
    kite_handler.py            # Auth, OHLCV fetch, live quotes
    base.py                    # Abstract data interface
    errors.py                  # Custom exceptions: KiteAuthError, KiteDataError

  filters/
    __init__.py
    base_filter.py             # Abstract filter class — apply(df) -> bool
    filter_engine.py           # Loads and runs all active filters
    ema_filter.py
    rsi_filter.py
    volume_filter.py
    macd_filter.py

  indicators/
    __init__.py
    ema.py                     # ewm(span=N, adjust=False).mean()
    rsi.py                     # Wilder smoothing ewm(alpha=1/14, adjust=False)
    macd.py                    # EMA12-EMA26, signal=EMA9 of MACD
    bollinger.py               # SMA20 +/- 2*std(ddof=1)
    obv.py                     # numpy vectorised np.cumsum(direction * volume)
    vma.py                     # volume.rolling(20).mean()

  news/
    __init__.py
    finnhub_client.py          # Stock-specific news, 60 calls/min free
    nse_announcements.py       # Official corporate filings
    macro_news.py              # Google News RSS + ET RSS

  scanner/
    __init__.py
    haiku_scanner.py           # Phase 1 parallel scan, PARALLEL_WORKERS=3
    sonnet_scanner.py          # Phase 2 deep dive, sequential, max_tokens=2000
    prompt_builder.py          # RAG + prompt caching logic
    rag_retriever.py           # ChromaDB vector store

  journal/
    __init__.py
    journal_db.py              # SQLite read/write
    journal_intelligence.py    # Hold/Add/Exit via Claude
    self_learning.py           # Win rate analytics + knowledge update

  knowledge/
    knowledge.md               # Main trading rules
    personal_edge.md           # Auto-updated by self_learning.py
    patterns/                  # Pattern rule files for RAG
    indicators/                # Indicator rule files for RAG

  alerts/
    __init__.py
    telegram_bot.py
    event_alerts.py            # Instant rule-based alerts
    scheduled_alerts.py        # 9AM + 5:30PM Claude-analyzed

  monitor/
    __init__.py
    live_monitor.py            # KiteTicker WebSocket during market hours

  ui/
    __init__.py
    app.py                     # Main entry point: streamlit run ui/app.py
    watchlist_tab.py
    scanner_tab.py
    journal_tab.py
    position_sizing_tab.py
    reports_tab.py

  reports/
    __init__.py
    pdf_report.py
    csv_export.py

  tests/
    test_data_layer.py
    test_indicators.py
    test_filters.py
    test_scanner.py
    test_pipeline.py
```

---

## Module Design

### config/filter_presets.json

Stores all named filter presets. Read by filter_engine.py at runtime. 
Updated by the UI — no code changes needed to add, edit, or delete presets.

```json
{
  "presets": {
    "Breakout": {
      "filters": ["ema_filter", "rsi_filter", "volume_filter", "macd_filter"],
      "params": { "rsi_min": 45, "rsi_max": 70, "volume_multiplier": 1.5 }
    },
    "Momentum": {
      "filters": ["ema_filter", "rsi_filter", "volume_filter", "week52_filter"],
      "params": { "rsi_min": 50, "rsi_max": 75, "volume_multiplier": 2.0 }
    },
    "Consolidation": {
      "filters": ["ema_filter", "bb_squeeze_filter", "obv_filter"],
      "params": { "rsi_min": 40, "rsi_max": 65, "volume_multiplier": 0.8 }
    }
  },
  "active_preset": "Breakout"
}
```

UI writes to this file when presets are saved. filter_engine.py reads from it at runtime.
config.py becomes defaults only — filter_presets.json overrides everything.

---

### data/kite_handler.py

Key functions:
- `login_flow()` — generate login URL, open browser, accept pasted request_token, exchange for access_token, save to .env
- `get_historical(symbol, from_date, to_date, interval)` — fetch OHLCV candles via Kite REST API
- `get_quote(symbol)` — fetch live LTP, volume, today OHLC
- `get_live_tick(symbols)` — subscribe to KiteTicker WebSocket for real-time ticks
- `is_authenticated()` — check token expiry at startup before any operation

### filters/filter_engine.py

- Reads `active_filters` list from config.py
- Instantiates each filter module dynamically
- Runs each filter against Nifty 500 OHLCV DataFrame
- Returns shortlist of stocks passing all active filters
- Adding new filter = create new file in filters/, add name to config.py

### scanner/prompt_builder.py — RAG + Caching

**RAG design:**
- knowledge.md split into topic chunks (one chunk per pattern, per indicator rule)
- Chunks embedded and stored in ChromaDB vector store
- Per stock — retrieve top 3 relevant chunks based on stock indicators
- Send 300-500 tokens per stock instead of 9,000 full knowledge base
- 95% reduction in knowledge base tokens

**Prompt caching design:**
```python
system=[
    {
        "type": "text",
        "text": static_system,           # knowledge + rules
        "cache_control": {"type": "ephemeral"}   # cached across all calls
    },
    {
        "type": "text",
        "text": dynamic_system           # market context — not cached
    }
]
```

**Expected daily cost after RAG + caching:**
- Haiku Phase 1 (100 stocks): ~$0.05
- Sonnet Phase 2 (10 stocks): ~$0.08
- News tokens: ~$0.02
- Total: ~$0.15/day (~Rs. 12/day)

### journal/self_learning.py — Option C

Two layers running together:
1. **Static layer** — analyses closed trades, writes rules to personal_edge.md automatically
   - Example: "Ascending triangle in bullish market — 78% win rate (9/12 trades)"
2. **Dynamic layer** — passes live win rates to Claude as context before every scan
   - Minimum 20-30 closed trades before meaningful patterns emerge

---

## Data Flow

### EOD Flow (5:30 PM)

```
Kite REST API
  → fetch Nifty 500 OHLCV
  → Filter Engine (EMA, RSI, volume, MACD filters)
  → shortlist 50-100 stocks
  → calculate indicators (EMA, RSI, MACD, BB, OBV, VMA)
  → fetch news (Finnhub + NSE + RSS)
  → Haiku Scanner Phase 1 (parallel, RAG + cached prompt)
  → Sonnet Scanner Phase 2 (sequential, TAKE TRADE + WAIT only)
  → Self Learning (update knowledge.md + prepare live context)
  → Streamlit UI (display results)
  → Telegram evening summary
  → PDF + CSV reports
```

### Live Flow (9:15 AM – 3:30 PM)

```
KiteTicker WebSocket
  → monitor previous evening shortlist
  → event checks (rule-based, instant)
      → SL hit → Telegram alert
      → target hit → Telegram alert
      → volume spike → Telegram alert
  → 9AM scheduled alert
      → Journal Intelligence (check open positions)
      → Claude: thesis valid? hold/add/exit?
      → Telegram morning brief per position
```

---

## Tech Stack

| Component | Technology | Notes |
|---|---|---|
| Language | Python 3.12+ | |
| Frontend | Streamlit | localhost:8501 |
| Database | SQLite | Journal storage |
| IDE | Kiro (AWS) | Spec-driven development |
| Version control | Git + GitHub | MATHPAV/trading-app-kite |
| Market data | Kite Connect REST | Rs. 500/month |
| Live ticks | KiteTicker WebSocket | Included in Kite |
| AI Phase 1 | Claude Haiku 4.5 | claude-haiku-4-5-20251001 |
| AI Phase 2 | Claude Sonnet 4.6 | claude-sonnet-4-6 |
| RAG store | ChromaDB | Local vector store |
| Stock news | Finnhub API | Free, 60 calls/min |
| Official filings | NSE Announcements | Free, direct |
| Macro news | Google News RSS + ET RSS | Free |
| Alerts | Telegram Bot API | Free |
| Data processing | pandas + numpy | |
| PDF reports | reportlab | |
| Parallelism | ThreadPoolExecutor | PARALLEL_WORKERS=3 |

---

## UI Design

### Theme
- Dark trading terminal
- Background: #0e1117 (near black)
- Surface: #161b27 (dark grey)
- Positive numbers: #22c55e (green)
- Negative numbers: #ef4444 (red)
- Accent: #3b82f6 (blue)
- Font: monospace for prices and indicators

### Layout

```
┌─────────────────────────────────────────────────────────┐
│ TOP BAR: TradeAI v4 | Nifty BULLISH | BankNifty | VIX  │
│          Kite status | FII/DII flows | Refresh | Alerts  │
├─────────────────────────────────────────────────────────┤
│ TABS: Watchlist | Scanner | Take Trade | Wait |          │
│       Journal | Position Sizing | Reports                │
├───────────────────────────────────────┬─────────────────┤
│ MAIN CONTENT AREA                     │ SIDEBAR         │
│                                       │                 │
│ Market context banner                 │ Open positions  │
│ BULLISH/BEARISH/FLAT + Nifty level   │ with P&L bar    │
│                                       │                 │
│ Summary strip:                        │ Live news feed  │
│ Take Trade: 5 | Wait: 3 |            │ Stock tags      │
│ Open: 5 | Portfolio P&L              │ Macro tags      │
│                                       │                 │
│ Watchlist rows:                       │                 │
│ SYMBOL | Sparkline+Vol | LTP | Chg%  │                 │
│        | RSI | Verdict pill          │                 │
└───────────────────────────────────────┴─────────────────┘
```

### Tab Specifications

**Watchlist tab (default):**
- Each row: symbol, sector, sparkline, volume vs avg bar, LTP, % change, RSI, verdict pill
- Verdict pills: green (TAKE TRADE), amber (WAIT), grey (SKIP)
- Click row → opens per-stock detail

**Scanner tab:**
- Run Analysis button
- Test mode checkbox (5 stocks, ~Rs. 0.05)
- Threshold slider (default 6)
- Apply Threshold button (re-runs Sonnet without re-fetching data)
- Cost estimate shown before running

**Take Trade / Wait tabs:**
- Sonnet card per stock
- Card structure: summary banner first, then 3 columns (pattern/indicators, levels, trade setup)
- One-click: log to journal, populate position sizing

**Journal tab:**
- Table of all trades with entry, SL, T1, T2, status, outcome
- Win rate by pattern chart
- Journal intelligence recommendations per open position

**Position Sizing tab:**
- Entry, SL, Target inputs
- Auto-calculate: max shares, trade value, R:R ratio
- Scenario simulator

**Reports tab:**
- Download PDF button
- Download CSV button

### Sonnet Card Layout

```
┌──────────────────────────────────────────────────────┐
│ #1  RELIANCE  ₹2,847  📈 BULLISH  ⭐8/10  ✅ TAKE  │
│ Haiku: 7/10 → Sonnet: 8/10  |  Swing 1-2 weeks      │
├──────────────────────────────────────────────────────┤
│ 💡 Summary: [2-3 sentence analysis — shown first]    │
├────────────────┬────────────────┬────────────────────┤
│ Pattern/Setup  │ Volume/Market  │ Trade Setup        │
│ Pattern: ...   │ Volume: 2.3x   │ Entry: ₹2,860      │
│ Timeframe: ... │ 52W: ...       │ SL: ₹2,780         │
│ EMA: ...       │ Support: ...   │ T1: ₹3,050         │
│ RSI: ...       │ Resistance:... │ T2: ₹3,200         │
│ MACD: ...      │ False BKT: LOW │ R:R: 1:3.5         │
│ BB: ...        │                │ Size: Standard 7%  │
└────────────────┴────────────────┴────────────────────┘
```

---


---

## Complex Filter Design Approach

### How to Build Any Chartink Filter in Python

Every Chartink condition — simple or complex — follows the same 5-step pattern:

**Step 1 — Identify the condition**
```
Chartink: "Latest close crossed above Latest EMA(20)"
```

**Step 2 — Map to indicators already built**
```
Needs: ema.calculate(close, 20) — already in indicators/ema.py
Logic: close[-1] > ema[-1] AND close[-2] <= ema[-2]  (crossover = price was below, now above)
```

**Step 3 — Create filter file**
```python
# filters/crossover_filter.py
from filters.base_filter import BaseFilter
from indicators import ema

class CrossoverFilter(BaseFilter):
    def apply(self, df) -> bool:
        try:
            close = df["close"]
            ema20 = ema.calculate(close, 20)
            # Crossover: yesterday below, today above
            return close.iloc[-2] <= ema20.iloc[-2] and close.iloc[-1] > ema20.iloc[-1]
        except Exception:
            return False
```

**Step 4 — Add to _CLASS_MAP**
```python
_CLASS_MAP = {
    ...
    "crossover_filter": "CrossoverFilter",
}
```

**Step 5 — Write unit test, add to preset**

---

### Complex Filter Catalogue

| Chartink Condition | Filter File | Complexity | Indicators Needed |
|---|---|---|---|
| Close > 52W High * 0.9 | week52_filter.py | Low | rolling max |
| BB Bandwidth < threshold (squeeze) | bb_squeeze_filter.py | Low | bollinger.py |
| OBV trending up N days | obv_filter.py | Low | obv.py |
| Close crossed above EMA(20) | crossover_filter.py | Low | ema.py |
| ADX > 25 (strong trend) | adx_filter.py | Medium | new adx.py indicator |
| Inside bar pattern | pattern_filter.py | Medium | OHLC comparison |
| Hammer candle | pattern_filter.py | Medium | OHLC ratios |
| Weekly RSI > 50 AND daily RSI > 50 | multi_timeframe_filter.py | High | weekly + daily OHLCV |
| Price consolidating (low ATR) | consolidation_filter.py | Medium | new atr.py indicator |
| Delivery volume > 50% | delivery_filter.py | High | NSE delivery data |

### Multi-Timeframe Filter — Special Case

The most complex filter. Needs two OHLCV fetches per stock:

```python
class MultiTimeframeFilter(BaseFilter):
    def apply(self, df_daily, df_weekly=None) -> bool:
        # df_daily  — daily OHLCV (already fetched)
        # df_weekly — weekly OHLCV (fetch separately at startup)
        weekly_rsi = rsi.calculate(df_weekly["close"]).iloc[-1]
        daily_rsi  = rsi.calculate(df_daily["close"]).iloc[-1]
        return weekly_rsi > 50 and daily_rsi > 50
```

Weekly data fetched once at EOD startup for all stocks — not per filter call.
filter_engine.py passes both daily and weekly DataFrames to multi-timeframe filters.

### New Indicator Needed for Some Filters

| New Indicator | Needed by | Build in |
|---|---|---|
| ADX | adx_filter.py | indicators/adx.py |
| ATR | consolidation_filter.py | indicators/atr.py |

Both follow the same pattern as existing indicators. Add to Task 3 when needed.

---

## Key Design Principles

1. **Build bottom-up** — data layer tested before filter engine; filter engine tested before scanner
2. **Each layer is independent** — data/ has no knowledge of ui/; a bug in one layer cannot break another
3. **No silent failures** — every error logged with stock name and error type; no bare `except: pass`
4. **Config-driven** — thresholds, model names, worker counts in config.py; never hardcoded
5. **Prompt caching from day one** — cache_control: ephemeral on static prompts; verify in Anthropic console
6. **RAG from day one** — knowledge.md chunked in ChromaDB; never send full 9,000 token base to Haiku
7. **temperature=0 always** — same stock + same data = same verdict every run
8. **Test before trading** — unit tests, integration, TradingView validation, 2 weeks paper trading
