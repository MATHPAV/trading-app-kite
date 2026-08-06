**System Design Document (UPDATED)**

Trading Analysis App — v4  (trading-app-kite)

May 2026  |  Vivek  |  Phase 2-4 Complete  |  SDLC

# **1. Purpose**

This document defines the system architecture for trading-app-kite as currently implemented. It covers folder structure, module design, data flow, and tech stack. All decisions reflect the actual implementation completed in Phase 3-4 via KIRO.

**Status Update:** This is the CURRENT architecture (May 29, 2026), reflecting all changes made through the KIRO build process.

---

# **2. Architecture Overview**

The app is a pipeline — data flows through layers in a fixed order. Each layer answers one specific question and passes its output to the next layer.

| **Layer** | **Question it answers** | **Status** |
| --- | --- | --- |
| **Layer 1 — Data** | Where does the raw market data come from? | ✅ Complete |
| **Layer 2 — Filters** | Which 50-100 stocks from 500 are worth analysing today? | ✅ Complete |
| **Layer 3 — Indicators** | What are the technicals saying about each stock? | ✅ Complete |
| **Layer 4 — News** | Is there any news that changes the technical picture? | ✅ Complete |
| **Layer 5 — AI Scanner** | Should I take this trade? (Haiku + Sonnet + RAG + caching) | ✅ Complete |
| **Layer 6 — Journal Intelligence** | How are my open positions doing right now? | ✅ Complete |
| **Layer 7 — Self Learning** | What has worked for me historically? | ✅ Ready (after trades) |
| **Layer 8 — Alerts** | What do I need to know right now? (Telegram) | ✅ Complete |
| **Layer 9 — UI** | How do I see and interact with all of this? (Streamlit) | ✅ Complete |
| **Layer 10 — Reports** | How do I export results? (PDF + CSV) | ✅ Complete |

Two operating modes:

- **EOD mode (5:30 PM)** — filter → indicators → news → Haiku scan → threshold → Sonnet scan → Telegram evening summary → reports
- **Live mode (9:15 AM – 3:30 PM)** — monitor open positions → Telegram alerts on events + journal intelligence

---

# **3. Folder Structure**

All code lives at C:\trading-app-kite\ on the local Windows machine. Each folder maps directly to one architectural layer.

```
C:\trading-app-kite\

  .env                        ← API keys (never committed)
  .gitignore
  requirements.txt            ← Python dependencies
  README.md
  config.py                   ← App-wide settings
  
  data/                       ← Layer 1: Kite Connect data
    __init__.py
    kite_handler.py           ← Auth, OHLCV fetch, live quotes
    base.py                   ← Abstract data interface
    errors.py                 ← Custom exceptions
  
  filters/                    ← Layer 2: Background filter engine
    __init__.py
    base_filter.py            ← Abstract filter class
    filter_engine.py          ← Runs all active filters
    ema_filter.py
    rsi_filter.py
    volume_filter.py
    macd_filter.py
  
  indicators/                 ← Layer 3: Technical indicators
    __init__.py
    ema.py
    rsi.py                    ← Wilder smoothing, TradingView match
    macd.py
    bollinger.py              ← ddof=1 sample std
    obv.py                    ← numpy vectorised
    vma.py
  
  news/                       ← Layer 4: News integration
    __init__.py
    finnhub_client.py         ← Stock-specific news (60 calls/min)
    nse_announcements.py      ← Official corporate filings
    macro_news.py             ← Google RSS + ET RSS
    live_news_aggregator.py   ← 4-tier prioritization (NEW)
  
  scanner/                    ← Layer 5: AI scanner
    __init__.py
    haiku_scanner.py          ← Phase 1 parallel scan (FIXED)
    sonnet_scanner.py         ← Phase 2 deep dive (STRUCTURED)
    prompt_builder.py         ← RAG + prompt caching logic
    rag_retriever.py          ← ChromaDB vector store
    scan_history.py           ← 7-day dedup, cost optimization (NEW)
  
  journal/                    ← Layer 6-7: Journal + self learning
    __init__.py
    journal_db.py             ← SQLite read/write
    journal_intelligence.py   ← Hold/add/exit via Claude
    self_learning.py          ← Win rate analytics + knowledge update (ENHANCED)
  
  knowledge/                  ← Knowledge base
    knowledge.md              ← Main trading rules
    personal_edge.md          ← Auto-updated by self_learning.py (NEW)
    patterns/                 ← Pattern-specific rule files for RAG
    indicators/               ← Indicator-specific rule files for RAG
  
  alerts/                     ← Layer 8: Telegram alerts
    __init__.py
    telegram_bot.py
    event_alerts.py           ← Instant rule-based alerts
    scheduled_alerts.py       ← 9AM + 5:30PM Claude-analyzed
  
  monitor/                    ← Live market monitor
    __init__.py
    live_monitor.py           ← KiteTicker WebSocket during market hours
    live_watchlist.py         ← Real-time price updates (NEW)
  
  ui/                         ← Layer 9: Streamlit frontend
    __init__.py
    app.py                    ← Main entry point (Zerodha Kite Dark theme)
    watchlist_tab.py          ← Restructured (75% scan | 25% positions)
    scanner_tab.py            ← CSV upload → Haiku → Threshold → Sonnet
    take_trade_tab.py         ← Full Sonnet analysis cards (ENHANCED)
    wait_tab.py               ← Monitoring stocks
    journal_tab.py
    position_sizing_tab.py
    reports_tab.py
    live_monitor_tab.py
  
  reports/                    ← Layer 10: PDF + CSV
    __init__.py
    pdf_report.py             ← Clean trader-readable format
    csv_export.py             ← Sortable, filterable export
  
  tests/                      ← All test files (276+ tests)
    test_data_layer.py
    test_indicators.py
    test_filters.py
    test_scanner.py
    test_pipeline.py
    test_news.py
    test_journal.py
    test_alerts.py
    test_reports.py
    test_live_monitor.py
```

---

# **4. Module Design (UPDATED)**

## **4.1 Data Layer — data/**

✅ **COMPLETE** | Kite Connect REST API + WebSocket

| **File** | **Responsibility** | **Key functions** |
| --- | --- | --- |
| **kite_handler.py** | All Kite Connect interactions | login_flow(), get_historical(), get_quote(), get_live_tick() |
| **base.py** | Abstract interface | fetch_ohlcv(), fetch_quote(), is_authenticated() |
| **errors.py** | Custom exceptions | KiteAuthError, KiteDataError, KiteRateLimitError |

Features:
- Daily login flow with URL generation + token paste
- Token expiry detection at startup
- 6-month OHLCV historical data fetch
- Live quote (LTP, volume, today candle)
- WebSocket for real-time ticks
- All mock data replaced with live Kite API

---

## **4.2 Filter Engine — filters/**

✅ **COMPLETE** | Modular, config-driven, automated

| **File** | **Responsibility** | **Config key** |
| --- | --- | --- |
| **filter_engine.py** | Loads and runs all active filters in sequence | active_filters list in config.py |
| **base_filter.py** | Abstract base class | apply(df) -> bool |
| **ema_filter.py** | Price > 200 EMA + alignment checks | ema_filter |
| **rsi_filter.py** | RSI between configurable thresholds | rsi_filter |
| **volume_filter.py** | Volume > N × 20-day average | volume_filter |
| **macd_filter.py** | MACD above signal + histogram direction | macd_filter |

Features:
- Modular architecture (add new filters without touching core)
- Config-driven (enable/disable filters without code changes)
- Extensible (new filters as new files)
- Runs entirely in backend (no UI)
- Produces 50-100 stock shortlist for scanner

---

## **4.3 Indicators — indicators/**

✅ **COMPLETE** | All 6 indicators TradingView-validated ±0.5%

| **File** | **Indicator** | **Key implementation detail** |
| --- | --- | --- |
| **ema.py** | EMA 9, 20, 50, 200 | ewm(span=N, adjust=False).mean() |
| **rsi.py** | RSI 14 | Wilder smoothing — ewm(alpha=1/14, adjust=False) |
| **macd.py** | MACD, signal, histogram | EMA12 - EMA26, signal=EMA9 of MACD |
| **bollinger.py** | BB upper, mid, lower | SMA20 +/- 2 * std(ddof=1) |
| **obv.py** | On Balance Volume | numpy vectorised — np.cumsum(direction * volume) |
| **vma.py** | Volume moving average | volume.rolling(20).mean() |

Features:
- Pure calculation functions (no side effects)
- NaN and inf sanitisation before AI prompt
- All match TradingView ±0.5%
- Live recalculation for real-time updates

---

## **4.4 News — news/**

✅ **COMPLETE** | 3 sources + 4-tier prioritization (NEW)

| **File** | **Source** | **What it fetches** |
| --- | --- | --- |
| **finnhub_client.py** | Finnhub (free, 60 calls/min) | Stock-specific news per company |
| **nse_announcements.py** | NSE (free, direct) | Official corporate filings |
| **macro_news.py** | Google + ET RSS (free) | RBI, budget, FII/DII, crude |
| **live_news_aggregator.py** | All sources (NEW) | 4-tier prioritized feed |

### **4-Tier Prioritization (NEW)**

**Tier 1 🔴 CRITICAL** (Market-wide)
- RBI policy changes, repo rate
- Stock market circuit breaker
- Government budget/fiscal announcements
- Major economic data (GDP, inflation)
- Global geopolitical events

**Tier 2 🟠 HIGH** (Your open positions)
- Earnings results, EPS miss/beat
- Dividend announcements
- Regulatory action, penalties
- Management changes
- Merger/acquisition
- Analyst upgrades/downgrades

**Tier 3 🟡 MEDIUM** (Your watchlist)
- News validating/invalidating pattern
- Volume surges on watchlist stocks
- Technical breakouts

**Tier 4 ⚪ LOW** (General context)
- Commodity prices, currency movements
- Global markets, sector trends

Features:
- Smart caching (5 min per stock, 90% reduction)
- Sentiment detection (positive/negative/neutral)
- Impact scoring per news
- Telegram alerts (Tier 1 always, Tier 2 if high impact, Tier 3+ never)

---

## **4.5 Scanner — scanner/**

✅ **COMPLETE** | Two-phase (Haiku fast + Sonnet deep)

### **Phase 1: Haiku (Fast Screening)**

| **File** | **Responsibility** |
| --- | --- |
| **haiku_scanner.py** | Parallel scan of all filtered stocks (3 workers) |

Features:
- ✅ FIXED: JSON parsing (handles trailing text)
- ✅ FIXED: Verdict normalization (CONDITIONAL → WAIT)
- ✅ Enhanced: Rich stock data (trend_summary, above_200ema, volume_ratio)
- ✅ Personal: Auto-loads personal_edge.md for scoring boost
- Returns: Score (1-10) + Verdict (TAKE TRADE/WAIT/AVOID) + Pattern
- Cost: ~$0.05 for 100 stocks
- Speed: ~3-5 minutes for 100 stocks

### **Phase 2: Sonnet (Deep Dive)**

| **File** | **Responsibility** |
| --- | --- |
| **sonnet_scanner.py** | Deep analysis on TAKE TRADE + WAIT only |

Features:
- ✅ STRUCTURED: 6-section output (Pattern, Volume, Setup, Indicators, Risk, Thesis)
- ✅ max_tokens: 2000 → 3000 (more detailed analysis)
- ✅ Conviction score (1-10 with reasoning)
- Entry/SL/T1/T2 with clear reasoning
- Risk assessment (false BKT risk, profit-taking)
- Cost: ~$0.08 for 10 stocks
- Speed: ~2-3 minutes for 10 stocks

### **Prompt Caching (10x Cheaper)**

| **Component** | **Details** |
| --- | --- |
| **Static Block** | Knowledge + rules (cached) |
| **Dynamic Block** | Market context (not cached) |
| **Result** | 90% reduction on knowledge tokens |
| **Verification** | Cache read tokens > 0 in Anthropic console |

### **RAG (95% Token Reduction)**

| **Component** | **Details** |
| --- | --- |
| **Vector Store** | ChromaDB with knowledge chunks |
| **Retrieval** | Top 3 relevant chunks per stock |
| **Size** | 300-500 tokens per stock (vs 9,000 full knowledge base) |
| **Benefit** | 95% token reduction without losing context |

### **Scan History & Deduplication (NEW)**

| **File** | **Responsibility** |
| --- | --- |
| **scan_history.py** | 7-day dedup, API cost optimization |

Features:
- TAKE TRADE/WAIT in last 7 days → skip rescan (use cache)
- SKIP in last 7 days → allow rescan (stock may improve)
- New stock → always scan
- Test mode scans → NOT saved
- Stopped scans → NOT saved
- Result: 60-70% API cost reduction

---

## **4.6 Journal + Self-Learning — journal/**

✅ **COMPLETE** | SQLite storage + Claude intelligence + Auto-learning

| **File** | **Responsibility** | **Key design** |
| --- | --- | --- |
| **journal_db.py** | SQLite read/write for all trades | Schema: trades, outcomes, patterns |
| **journal_intelligence.py** | Claude checks open positions vs live data | Hold/Add/Exit with reason |
| **self_learning.py** | Win rate analytics + auto-update knowledge | Static: knowledge.md | Dynamic: live context |

### **Self-Learning Engine (NEW)**

**Two-Layer Approach:**

Layer 1 — Static Rules
- Analyze closed trades (last 30 days)
- Group by pattern name
- Calculate: win rate, duration, P&L, best R:R
- Auto-generate knowledge.md entries with win rates
- Example: "52-Week High Breakout: 75% win rate (9/12), 2.3 days avg, best R:R 1:3.2"

Layer 2 — Dynamic Context
- Before every scan, calculate live win rates
- Pass current rates to Haiku as context
- Haiku boosts scores for your winning patterns
- Result: Personalized scoring based on YOUR history

Features:
- Minimum 20-30 closed trades before meaningful patterns
- App becomes smarter over time
- Haiku reads personal_edge.md on every scan
- Journal stores pattern + conviction + R:R for analysis

---

## **4.7 Alerts — alerts/**

✅ **COMPLETE** | Event-driven + scheduled via Telegram

| **File** | **Type** | **Trigger** |
| --- | --- | --- |
| **telegram_bot.py** | Connection | Telegram Bot API (free) |
| **event_alerts.py** | Instant | SL hit, target hit, volume spike |
| **scheduled_alerts.py** | Scheduled | 9AM brief + 5:30PM summary |

Features:
- Event-driven: <2 sec latency (via WebSocket)
- Scheduled: 9AM morning brief + 5:30PM EOD summary
- Telegram Bot API (free, no per-message charge)
- Cooldown: 30 min to prevent spam
- Auto-detects: SL proximity, target proximity, volume changes

---

## **4.8 Live Monitor — monitor/**

✅ **COMPLETE** | WebSocket + Event detection

| **File** | **Responsibility** |
| --- | --- |
| **live_monitor.py** | KiteTicker WebSocket (9:15-3:30 PM) |
| **live_watchlist.py** | Real-time price updates (NEW) |

Features:
- Live price feed via WebSocket (not REST polling)
- Tracks: 7-day Sonnet watchlist
- Detects: SL hit, target hit, volume spike
- Alerts: Instant Telegram on events
- Runs: Background process (doesn't need Streamlit open)

---

## **4.9 UI — ui/ (Zerodha Kite Dark Theme)**

✅ **COMPLETE** | 8 tabs, restructured layout

### **Theme Applied (NEW)**

| **Element** | **Color** | **Usage** |
| --- | --- | --- |
| Background | #1b1b1b | Dark charcoal |
| Cards | #262626 | Content containers |
| Accent | #00bcd4 | Teal (active tabs, critical) |
| Positive | #4caf50 | Green (gains, bullish) |
| Negative | #f44336 | Red (losses, bearish) |
| Text | #f5f5f5 | White (primary) |
| Text | #888888 | Grey (secondary) |

### **Tabs (8 Total)**

| **Tab** | **What it shows** | **Key changes** |
| --- | --- | --- |
| **Watchlist** | Scan results + open positions + news | 75% scan \| 25% positions (RESTRUCTURED) |
| **Scanner** | CSV upload → Haiku → Sonnet | CSV workflow, removed Filter Builder |
| **Take Trade** | TAKE TRADE stocks (full analysis) | 6 structured sections (ENHANCED) |
| **Wait** | WAIT stocks to monitor | Static display |
| **Journal** | Log, track, close trades | SQLite storage |
| **Position Sizing** | Entry/SL/Target calculator | Capital constraints |
| **Reports** | PDF + CSV download | 7 issues fixed |
| **Live Monitor** | WebSocket tracking + alerts | Real-time + Sonnet watchlist |

### **Watchlist Tab (RESTRUCTURED)**

Layout: 75% main | 25% sidebar

**Main Area (Left 75%):**
- Summary cards: Take Trade, Wait, Open Positions, Portfolio P&L
- Watchlist table from Sonnet results
- Columns: Symbol, Trend, LTP, % Change, RSI, Verdict
- Sparklines + volume bars per stock
- Verdict pills (green/orange)

**Sidebar (Right 25%):**
- Open positions from journal (live P&L)
- Close trade buttons
- Prioritized news feed (4-tier)

### **Take Trade Tab (ENHANCED)**

Shows per stock:
- 📊 Pattern & Setup (description, timeframe, quality)
- 📈 Volume & Market (volume analysis, support/resistance)
- 🎯 Trade Setup (Entry/SL/T1/T2 with reasoning)
- 🔑 Indicators (EMA, RSI, MACD, OBV)
- ⚠️ Risk Assessment (false BKT, conviction, profit-taking)
- 📝 Thesis (2-3 paragraph detailed reasoning)
- Conviction score (1-10 with reason)
- Log Trade button → pre-fills Journal

---

## **4.10 Reports — reports/**

✅ **COMPLETE** | 7 issues fixed

| **File** | **Output** | **Format** |
| --- | --- | --- |
| **pdf_report.py** | Take Trade + Wait stocks, Sonnet summary first | Professional trader-readable |
| **csv_export.py** | All stocks with scores, sortable/filterable | 15 columns, data validation |

Features:
- ✅ Input validation (type checks, skip invalid)
- ✅ Risk Profile always shown (fallback: 'Not assessed')
- ✅ Summary truncation (200 chars, prevents overflow)
- ✅ CSV params (filter_verdict, min_score, sort_by)
- ✅ API cost tracking (PDF footer + CSV column)
- ✅ Full timestamp (datetime, not just date)
- ✅ Consistent CSV row length (assert matches header)

---

# **5. Data Flow (UPDATED)**

## **5.1 EOD Flow (5:30 PM every trading day)**

```
Kite Connect
  └── Fetch Nifty 500 OHLCV (6 months)
      └── Filter Engine
          └── Run EMA, RSI, volume, MACD filters
              └── Shortlist 50-100 stocks
                  └── Indicators
                      └── Calculate EMA, RSI, MACD, BB, OBV, VMA
                          └── News
                              └── Fetch Finnhub + NSE + RSS (3 sources)
                                  └── Haiku Scanner Phase 1
                                      ├── RAG retrieves relevant knowledge
                                      ├── Cached system prompt
                                      ├── Auto-loads personal_edge.md
                                      └── Returns: Score + Verdict + Pattern
                                          └── Threshold Filter
                                              └── Only scores >= threshold go to Sonnet
                                                  └── Sonnet Scanner Phase 2
                                                      └── TAKE TRADE + WAIT only
                                                      └── Returns: Full analysis (6 sections)
                                                          └── Scan History (Dedup)
                                                              └── Self-Learning
                                                                  └── Telegram Summary (Tier 1+2)
                                                                  └── Streamlit UI
                                                                  └── PDF + CSV Reports
```

## **5.2 Live Flow (9:15 AM – 3:30 PM)**

```
KiteTicker WebSocket
  └── Monitor Sonnet watchlist + open positions
      └── Event Checks (rule-based, instant)
          ├── SL hit? → Telegram alert immediately
          ├── Target hit? → Telegram alert immediately
          ├── Volume spike? → Telegram alert immediately
          └── Scheduled Checks (Claude-analyzed)
              └── Journal Intelligence (9 AM + 5:30 PM)
                  ├── Thesis still valid?
                  ├── Hold/Add/Exit recommendation?
                  ├── SL/Target proximity?
                  └── News impact?
                      └── Telegram Morning Brief + Evening Summary
```

---

# **6. Tech Stack (UPDATED)**

## **6.1 Core**

| **Component** | **Technology** | **Version** | **Reason** |
| --- | --- | --- | --- |
| Language | **Python** | 3.12+ | Stable, widely used |
| Frontend | **Streamlit** | Latest | Fast to build, already using |
| Database | **SQLite** | Built-in | Local, simple, queryable |
| IDE | **Kiro (AWS)** | Latest | Spec-driven, Claude-powered |
| Version control | **Git + GitHub** | Latest | MATHPAV/trading-app-kite (private) |
| Theme | **Zerodha Kite Dark** | Applied | Familiar, Indian market focused |

## **6.2 Data**

| **Component** | **Technology** | **Cost** | **Reason** |
| --- | --- | --- | --- |
| Market data | **Kite Connect REST** | Rs. 500/month | Already subscribed, reliable |
| Live ticks | **KiteTicker WebSocket** | Included | Real-time during market hours |
| Stock universe | **Nifty 500 via Kite** | Included | Broad, quality stocks |

## **6.3 AI**

| **Component** | **Technology** | **Cost** | **Reason** |
| --- | --- | --- | --- |
| Phase 1 scan | **Claude Haiku 4.5** | ~$0.05/day | Fast, cheap screening |
| Phase 2 deep dive | **Claude Sonnet 4.6** | ~$0.08/day | Best quality analysis |
| Journal intelligence | **Claude Sonnet 4.6** | Included above | Nuanced hold/add/exit |
| RAG store | **ChromaDB** | Free | Local vector store |
| Prompt caching | **Anthropic API** | 10x cheaper | Built-in savings |
| Multi-LLM framework | **Keep from v3** | N/A | Claude as default |

## **6.4 News**

| **Source** | **Type** | **Cost** | **Coverage** |
| --- | --- | --- | --- |
| Finnhub | Stock-specific | Free (60 calls/min) | Earnings, results, management |
| NSE Announcements | Official filings | Free (direct) | Corporate actions, board meetings |
| Google News RSS | Macro | Free | RBI, budget, global events |
| Economic Times RSS | Macro | Free | FII/DII, sector news, crude |

## **6.5 Alerts + Libraries**

| **Component** | **Technology** | **Cost** | **Notes** |
| --- | --- | --- | --- |
| Alerts channel | **Telegram Bot API** | Free | No per-message charges |
| Data processing | **pandas + numpy** | Free | Already using |
| Parallelism | **ThreadPoolExecutor** | Built-in | PARALLEL_WORKERS=3 |
| PDF reports | **reportlab** | Free | Already using |
| HTTP requests | **requests** | Free | News APIs, RSS feeds |
| RSS parsing | **feedparser** | Free | Google News, ET RSS |
| WebSocket | **KiteTicker** | Included | Real-time price feed |

---

# **7. Key Design Principles (UPDATED)**

| **Principle** | **What it means in practice** |
| --- | --- |
| **Build bottom-up** | Data layer tested before filter engine. Filter engine tested before scanner. Never skip layers. |
| **Each layer is independent** | data/ has no knowledge of ui/. indicators/ has no knowledge of scanner/. A bug in one layer cannot break another. |
| **No silent failures** | Every error logged with stock name and error type. No bare except: pass anywhere. |
| **Config-driven** | Thresholds, model names, worker counts in config.py. Never hardcoded in functions. |
| **Prompt caching from day one** | cache_control: ephemeral on static system prompts. Verified in Anthropic console. |
| **RAG from day one** | knowledge.md chunked and stored in ChromaDB. Never send full knowledge base to Haiku. |
| **temperature=0 always** | All AI calls use temperature=0. Same stock + same data = same verdict every run. |
| **Test before trading** | Unit tests, integration tests, data validation vs TradingView, 2 weeks paper trading before real money. |
| **Live data only** | All UI data comes from live Kite API. No hardcoded mock values. "Loading..." placeholders only. |
| **Prioritized alerts** | Tier 1 critical (always notify), Tier 2 positions (notify if high impact), Tier 3+ never (for reference only). |
| **Self-learning enabled** | App gets smarter from your trade history. Static rules + dynamic context layers. |

---

# **8. Build Order — Phase 3-4 Complete**

Build and test each step completely before starting the next. **All phases complete and tested.**

| **Step** | **Layer** | **Status** | **Test verification** |
| --- | --- | --- | --- |
| 1 | **Data layer** | ✅ Complete | Token refresh works, OHLCV matches TradingView ±0.5% |
| 2 | **Filter engine** | ✅ Complete | Nifty 500 filtered to 50-100 stocks, all configurable |
| 3 | **Indicators** | ✅ Complete | RSI, EMA, BB, OBV match TradingView ±0.5% on 5 stocks |
| 4 | **RAG store** | ✅ Complete | Correct chunks retrieved, vector search working |
| 5 | **AI Scanner** | ✅ Complete | cache_read_input_tokens > 0, cost under $0.20/run |
| 6 | **News** | ✅ Complete | News fetched, 4-tier prioritization working |
| 7 | **Journal** | ✅ Complete | Trade logged, retrieved, closed correctly |
| 8 | **Alerts** | ✅ Complete | Event alerts fire, Telegram messages sent |
| 9 | **UI** | ✅ Complete | 8 tabs load, Zerodha Kite Dark theme applied |
| 10 | **Reports** | ✅ Complete | PDF and CSV generated correctly |

---

# **9. SDLC Status (UPDATED)**

| **Phase** | **Name** | **Description** | **Status** |
| --- | --- | --- | --- |
| 1 | **Requirements** | SRS v4 — 13 functional requirements locked | ✅ Complete |
| 2 | **System Design** | Architecture document (this document, UPDATED) | ✅ Complete |
| 3 | **Development** | Build in order — 10 layers, all complete | ✅ Complete |
| 4 | **KIRO Build** | 14 features via KIRO, all integrated | ✅ Complete |
| 5 | **Integration Testing** | Unit (276+), integration (12), live verification (11) | ✅ Complete |
| 6 | **Paper Trading** | 2 weeks real market data, no real money | 🔄 Next |
| 7 | **Production Deployment** | Real money trading with risk controls | 📋 Future |

---

# **10. Changes Since Last Architecture Document**

## **NEW Features (Phase 4 KIRO Build)**

1. ✅ **Zerodha Kite Dark Theme** — Fully applied in app.py
2. ✅ **Watchlist Restructure** — 75% scan results | 25% open positions + news
3. ✅ **Prioritized News Feed** — 4-tier (Critical > Positions > Watchlist > General)
4. ✅ **Sonnet Structured Output** — 6 sections (Pattern, Volume, Setup, Indicators, Risk, Thesis)
5. ✅ **Self-Learning Engine** — Auto-updates knowledge.md from trade outcomes
6. ✅ **Scan History & Dedup** — 7-day caching, 60-70% API cost reduction
7. ✅ **CSV Upload Workflow** — Replaced Filter Builder (Chartink integration)
8. ✅ **Live Watchlist** — Real-time price updates via WebSocket

## **FIXED Issues (Phase 4 KIRO Build)**

1. ✅ **Haiku Scanner** — JSON parsing, verdict normalization, personal_edge.md integration
2. ✅ **Reports Module** — 7 issues fixed (validation, truncation, sorting, timestamps)
3. ✅ **Mock Data** — All replaced with live Kite API
4. ✅ **Filter Builder** — Removed (CSV upload better alternative)

## **MAINTAINED Elements**

- ✅ Data layer (Kite Connect)
- ✅ Indicators (all 6, TradingView matched)
- ✅ Filters (modular, config-driven)
- ✅ Journal (SQLite storage)
- ✅ Alerts (Telegram)
- ✅ Reports (PDF + CSV)

---

Trading App Kite — Updated System Design  |  May 2026  |  Phase 4 Complete
