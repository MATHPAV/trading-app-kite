# Trading App Kite v4

AI-powered swing trading scanner for Indian stocks (NSE) using Claude AI + Zerodha Kite.

## Quick Start

```bash
# Install dependencies
pip install -r requirements.txt

# Set up .env with Kite credentials, Anthropic API key, etc.
# Run the app
streamlit run ui/app.py
```

## Architecture

7 Tabs: **Watchlist** | **Scanner** | **Take Trade** | **Wait** | **Journal** | **Dashboard** | **Reports**

---

## Scanning Pipeline Flow

```
┌──────────────┐
│  CSV Upload  │  (List of stock symbols, e.g. 136 stocks)
└──────┬───────┘
       │
       ▼
┌──────────────────────────────────────────────────────────────────┐
│  STEP 1: DATA FETCH (Kite API)                                    │
│                                                                    │
│  For each symbol:                                                  │
│    • Fetch 6-month OHLCV candles from Zerodha Kite                │
│    • Calculate indicators: EMA (20/50/200), RSI, MACD, Volume     │
│    • Get live quote (CMP, volume)                                  │
│                                                                    │
│  Output: stock_data_map = {symbol → indicator data}               │
└──────┬───────────────────────────────────────────────────────────────┘
       │
       ▼
┌──────────────────────────────────────────────────────────────────┐
│  STEP 2: RAG RETRIEVAL (Knowledge Base)                           │
│                                                                    │
│  How it works:                                                     │
│  1. On first run, indexes all .md files in knowledge/converted/   │
│     → Chunks each file into ~500-token segments                   │
│     → Converts chunks to embeddings (all-MiniLM-L6-v2)           │
│     → Stores in ChromaDB vector store                             │
│                                                                    │
│  2. For each stock, builds a query from its indicators:           │
│     "EMA stack bullish, RSI 62, MACD positive, 2.5x volume"      │
│                                                                    │
│  3. Finds top-3 most relevant knowledge chunks via similarity     │
│     search (e.g., VSA accumulation patterns, Wyckoff phases,      │
│     spread vs price movement quadrants)                            │
│                                                                    │
│  Knowledge files indexed:                                          │
│    • VSA_WYCKOFF_COMPLETE_KNOWLEDGE_BASE.md                       │
│    • SPREAD_vs_PRICE_MOVEMENT_QUADRANTS.md                        │
│    • personal_edge.md (your trading rules)                         │
│                                                                    │
│  Output: rag_chunks = ["relevant chunk 1", "chunk 2", "chunk 3"]  │
└──────┬───────────────────────────────────────────────────────────────┘
       │
       ▼
┌──────────────────────────────────────────────────────────────────┐
│  STEP 3: HAIKU SCAN (Phase 1 — Fast Screening)                    │
│                                                                    │
│  For each stock (sequential, 3-sec delay):                         │
│                                                                    │
│  Prompt to Claude Haiku:                                           │
│  ┌────────────────────────────────────────────────────────┐       │
│  │ SYSTEM: Trading rules, scoring criteria, personal edge  │       │
│  │         + RAG chunks (VSA/Wyckoff knowledge)           │       │
│  │                                                         │       │
│  │ USER: Here's VISHNU data:                               │       │
│  │   Close: 615, EMA20: 598, EMA50: 572, EMA200: 510     │       │
│  │   RSI: 62, MACD: +3.2, Volume: 9x average             │       │
│  │   Market context: Nifty bearish, VIX 14.5              │       │
│  │                                                         │       │
│  │   Score 1-10 and give verdict: TAKE TRADE/WAIT/SKIP    │       │
│  └────────────────────────────────────────────────────────┘       │
│                                                                    │
│  Haiku returns JSON: {score: 8.5, verdict: "TAKE TRADE",          │
│                        entry: 620, t1: 665, pattern: "..."}       │
│                                                                    │
│  FILTERS APPLIED:                                                  │
│    • Score >= 7 threshold? → Pass to Sonnet                       │
│    • Entry→T1 >= 2% upside? → Pass to Sonnet                     │
│    • Otherwise → SKIP                                              │
│                                                                    │
│  Output: 136 stocks → ~25 pass threshold                          │
└──────┬───────────────────────────────────────────────────────────────┘
       │
       │  Only stocks scoring >= 7 AND >= 2% upside
       ▼
┌──────────────────────────────────────────────────────────────────┐
│  STEP 4: SONNET DEEP DIVE (Phase 2 — Full Analysis)               │
│                                                                    │
│  For each passed stock (sequential, 3-sec delay):                  │
│                                                                    │
│  Prompt to Claude Sonnet:                                          │
│  ┌────────────────────────────────────────────────────────┐       │
│  │ SYSTEM: Detailed analysis framework + RAG chunks        │       │
│  │         + personal edge + news context                  │       │
│  │                                                         │       │
│  │ USER: Deep dive on VISHNU:                              │       │
│  │   [Full indicator data + Haiku's preliminary score]     │       │
│  │   Give: entry, SL, T1, T2, R:R, pattern, thesis,      │       │
│  │         risk assessment, indicators summary             │       │
│  └────────────────────────────────────────────────────────┘       │
│                                                                    │
│  Sonnet returns detailed JSON:                                     │
│  {                                                                 │
│    verdict: "TAKE TRADE",                                          │
│    entry: 620, sl: 575, t1: 665, t2: 720,                        │
│    rr_ratio: "1:2.1", risk: "Medium-High",                        │
│    pattern: "Ascending Triangle",                                  │
│    thesis: "VISHNU broke out on 9x volume...",                    │
│    indicators: {ema: "bullish stack", rsi: 62, ...}               │
│  }                                                                 │
│                                                                    │
│  Output: ~25 stocks with full analysis                             │
└──────┬───────────────────────────────────────────────────────────────┘
       │
       ▼
┌──────────────────────────────────────────────────────────────────┐
│  STEP 5: SAVE & DISPLAY                                           │
│                                                                    │
│  • Save to SQLite (scan_history table) — persists across restarts │
│  • Display in UI tabs:                                             │
│      Take Trade tab → TAKE TRADE verdicts (full Sonnet cards)     │
│      Wait tab → WAIT verdicts                                      │
│      Watchlist Pool → All TAKE TRADE + WAIT (sidebar, top 25)     │
│  • Generate PDF report                                             │
│  • Fire Telegram alerts for entry zones, SL hits, T1 hits         │
└──────────────────────────────────────────────────────────────────────┘
```

---

## RAG Knowledge Flow (Detail)

```
  knowledge/converted/swing/patterns/
  ├── VSA_WYCKOFF_COMPLETE_KNOWLEDGE_BASE.md
  └── SPREAD_vs_PRICE_MOVEMENT_QUADRANTS.md
           │
           │  On first scan (or when files change):
           ▼
  ┌─────────────────────┐
  │  Chunk into ~500    │
  │  token segments     │
  │  (by ## headers)    │
  └─────────┬───────────┘
            │
            ▼
  ┌─────────────────────┐
  │  Embed each chunk   │
  │  (MiniLM-L6-v2)    │
  │  → 384-dim vectors  │
  └─────────┬───────────┘
            │
            ▼
  ┌─────────────────────┐
  │  Store in ChromaDB  │
  │  (local vector DB)  │
  └─────────┬───────────┘
            │
            │  At scan time, for each stock:
            ▼
  ┌─────────────────────────────────────────┐
  │  Query: "bullish EMA stack, high volume, │
  │          RSI 62, breakout pattern"       │
  │                                          │
  │  ChromaDB returns top-3 similar chunks: │
  │  1. "VSA: High volume + wide spread     │
  │      up bar = strength signal..."        │
  │  2. "Wyckoff Phase D: breakout from     │
  │      accumulation range..."              │
  │  3. "Quadrant 1: Wide spread + high     │
  │      volume = institutional buying..."   │
  └─────────────────────────────────────────┘
            │
            │  These chunks go into the AI prompt
            ▼
  ┌─────────────────────────────────────────┐
  │  Haiku/Sonnet uses this knowledge to:   │
  │  • Identify VSA patterns in the data    │
  │  • Apply Wyckoff phase analysis         │
  │  • Judge spread/volume relationships    │
  │  • Make more informed verdict           │
  └─────────────────────────────────────────┘
```

---

## Adding New Knowledge

To add new trading knowledge for the AI to use:

1. Create a `.md` file with your content (patterns, strategies, rules)
2. Place it in `knowledge/converted/swing/patterns/` (or any subfolder under `knowledge/converted/`)
3. Run a scan — the RAG indexer auto-detects new files and indexes them

---

## Key Configuration (.env)

| Variable | Purpose | Default |
|----------|---------|---------|
| KITE_API_KEY | Zerodha API key | — |
| KITE_ACCESS_TOKEN | Daily Kite token | — |
| ANTHROPIC_API_KEY | Claude AI key | — |
| INDIAN_API_KEY | IndianAPI stock news | — |
| SCANNER_THRESHOLD | Min Haiku score for Sonnet | 7 |
| SONNET_MAX_TOKENS | Max Sonnet response length | 2000 |
| HAIKU_CALL_DELAY | Seconds between Haiku calls | 3 |
| TELEGRAM_BOT_TOKEN | Telegram alerts | — |
| TELEGRAM_CHAT_ID | Your Telegram chat | — |

---

## Alerts (Telegram)

Fires automatically every 30 seconds during market hours:
- **Entry Zone** — CMP within 0.5% of Sonnet's entry price (includes % upside to T1)
- **SL Hit** — CMP drops below stop loss
- **T1/T2 Hit** — CMP crosses target (includes % gain from entry)
- **Watchlist SL** — Thesis invalidated for un-entered stocks

---

## Cost Optimization

- Prompt caching enabled (90% discount on repeated input tokens)
- 3-second delay between API calls (avoids 429 rate limits)
- Threshold 7 reduces Sonnet calls by ~30-40%
- Max tokens 2000 caps Sonnet output cost
- Daily news cache (15 IndianAPI calls/day max)
