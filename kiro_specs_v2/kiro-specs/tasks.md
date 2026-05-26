# Tasks — Trading Analysis App v4 (trading-app-kite)

Build order: bottom-up. Each task must pass its tests before the next task begins.
Nothing goes near real capital until all 10 tasks are complete and paper trading passes.

---

## Task 1 — Data Layer

**Module:** `data/`
**Depends on:** Nothing — this is the foundation

### Subtasks
- [x] 1.1 Create `data/errors.py` — KiteAuthError, KiteDataError, KiteRateLimitError
- [x] 1.2 Create `data/base.py` — abstract interface: fetch_ohlcv(), fetch_quote(), is_authenticated()
- [x] 1.3 Create `data/kite_handler.py` — implement KiteConnect class
  - login_flow(): generate URL, open browser, accept request_token, exchange for access_token, save to .env
  - get_historical(symbol, from_date, to_date, interval): return pandas DataFrame with OHLCV
  - get_quote(symbol): return dict with LTP, volume, open, high, low, close
  - is_authenticated(): check token expiry, raise KiteAuthError if expired
- [x] 1.4 Create `config.py` — KITE_API_KEY, KITE_API_SECRET loaded from .env; PARALLEL_WORKERS=3
- [x] 1.5 Create `tests/test_data_layer.py`
- [x] 1.6 Create `get_ohlcv_with_today(symbol, months=6)` — append today's candle from live quote when missing

### Test criteria (must pass before Task 2)
- Token refresh works end to end
- get_historical returns 6 months OHLCV for RELIANCE — shape (120+, 6)
- get_quote returns non-zero LTP for RELIANCE
- 10 stocks fetched in parallel in under 15 seconds
- KiteAuthError raised when token is missing or expired

---

## Task 2 — Filter Engine

**Module:** `filters/`
**Depends on:** Task 1 (data layer)
**Status:** Complete — unit tests (41) and integration tests passing

### Core subtasks (complete)
- [x] 2.1 Create `filters/base_filter.py`
- [x] 2.2 Create `filters/ema_filter.py`
- [x] 2.3 Create `filters/rsi_filter.py`
- [x] 2.4 Create `filters/volume_filter.py`
- [x] 2.5 Create `filters/macd_filter.py`
- [x] 2.6 Create `filters/filter_engine.py`
- [x] 2.7 Add active_filters to config.py
- [x] 2.8 _CLASS_MAP updated with acronym naming convention
- [x] 2.9 filter-naming-convention.md steering file created

### New — Filter Preset Management
- [ ] 2.A Create `config/filter_presets.json` — stores all named presets
- [ ] 2.B Update `filters/filter_engine.py` — read from filter_presets.json instead of config.py
- [ ] 2.C Create 3 default presets: Breakout, Momentum, Consolidation

### New — Additional filters (extensible — build as needed)
- [ ] 2.D `filters/week52_filter.py` — within N% of 52-week high
- [ ] 2.E `filters/bb_squeeze_filter.py` — Bollinger Band squeeze detection
- [ ] 2.F `filters/obv_filter.py` — OBV trending up over N days
- [ ] 2.G `filters/crossover_filter.py` — EMA crossover events
- [ ] 2.H `filters/adx_filter.py` — ADX > 25 strong trend
- [ ] 2.I `filters/pattern_filter.py` — candle patterns (inside bar, hammer, engulfing)
- [ ] 2.J `filters/multi_timeframe_filter.py` — weekly + daily condition confluence

### Test criteria (all passing)
- Nifty 500 filtered to 50-100 stocks on a typical trading day
- Disabling a filter removes it without code changes
- Adding a new filter file includes it automatically
- Filter engine completes in under 60 seconds for 500 stocks

---

## Task 3 — Indicators

**Module:** `indicators/`
**Depends on:** Task 1 (data layer)

### Subtasks
- [x] 3.1 Create `indicators/ema.py` — EMA 9, 20, 50, 200 using ewm(span=N, adjust=False).mean()
- [x] 3.2 Create `indicators/rsi.py` — Wilder smoothing using ewm(alpha=1/14, min_periods=14, adjust=False)
- [x] 3.3 Create `indicators/macd.py` — MACD line, signal line, histogram
- [x] 3.4 Create `indicators/bollinger.py` — upper, mid, lower using SMA20 +/- 2*std(ddof=1)
- [x] 3.5 Create `indicators/obv.py` — numpy vectorised: np.cumsum(np.sign(np.diff(close)) * volume)
- [x] 3.6 Create `indicators/vma.py` — volume.rolling(20).mean()
- [x] 3.7 Create `tests/test_indicators.py`

### Test criteria (must pass before Task 4)
- RSI for RELIANCE matches TradingView within 0.5%
- EMA 20, 50, 200 for RELIANCE match TradingView within 0.5%
- Bollinger Bands match TradingView within 0.5%
- OBV trend direction matches TradingView
- No NaN or inf values in output for any indicator

---

## Task 4 — RAG Store

**Module:** `scanner/rag_retriever.py`
**Depends on:** Tasks 1-3

### Subtasks
- [ ] 4.1 Split knowledge.md into topic chunks — one file per pattern, per indicator rule, per setup
  - knowledge/patterns/ascending_triangle.md
  - knowledge/patterns/head_and_shoulders.md
  - knowledge/patterns/double_top_bottom.md
  - knowledge/patterns/flags_pennants.md
  - knowledge/patterns/wedges.md
  - knowledge/indicators/volume_rules.md
  - knowledge/indicators/rsi_rules.md
  - knowledge/indicators/macd_rules.md
  - knowledge/indicators/obv_rules.md
- [ ] 4.2 Create `scanner/rag_retriever.py`
  - build_index(): embed all chunks, store in ChromaDB
  - retrieve(stock_data, top_k=3): return relevant chunks for this stock
- [ ] 4.3 Install chromadb and sentence-transformers

### Test criteria (must pass before Task 5)
- Ascending triangle stock → retrieves ascending triangle chunk
- H&S stock → retrieves H&S chunk
- Volume breakout stock → retrieves volume rules chunk
- Each retrieval returns 300-500 tokens maximum

---

## Task 5 — AI Scanner

**Module:** `scanner/`
**Depends on:** Tasks 1-4

### Subtasks
- [ ] 5.1 Create `scanner/prompt_builder.py`
  - build_haiku_prompt(stock_data, rag_chunks, market_context): return messages list
  - build_sonnet_prompt(stock_data, haiku_result, rag_chunks, market_context): return messages list
  - Both prompts use cache_control: ephemeral on static system block
  - Dynamic market context in separate uncached block
- [ ] 5.2 Create `scanner/haiku_scanner.py`
  - scan_single(symbol, data, system_prompt, client): return result dict + cost
  - scan_all(stock_data_map, client, market_context): parallel scan, PARALLEL_WORKERS=3
  - Verdict normalisation map: BUY/SELL/buy/sell → TAKE TRADE/SKIP
  - temperature=0 always
- [ ] 5.3 Create `scanner/sonnet_scanner.py`
  - deep_dive(stock_data, haiku_result, client, market_context): return full analysis + cost
  - Only called for TAKE TRADE and WAIT verdicts from Haiku
  - max_tokens=2000, temperature=0
  - JSON fence stripping (handle ```json, ```, no-fence)
- [ ] 5.4 Create `tests/test_scanner.py`
- [ ] 5.5 Create `tests/test_pipeline.py` — end-to-end with 2 stocks (~Rs. 0.05)

### Test criteria (must pass before Task 6)
- cache_read_input_tokens > 0 in Anthropic console after first run (caching working)
- Full run of 50 stocks costs under $0.20
- Verdict normalisation catches BUY, buy, STRONG BUY → all become TAKE TRADE
- JSON parse succeeds for all Haiku and Sonnet responses
- Same stock + same data = same verdict on 3 consecutive runs (temperature=0 working)

---

## Task 6 — News Integration

**Module:** `news/`
**Depends on:** Tasks 1-5

### Subtasks
- [ ] 6.1 Create `news/finnhub_client.py`
  - get_stock_news(symbol, limit=3): return list of headline dicts
  - Rate limit: 60 calls/min — add sleep if needed
- [ ] 6.2 Create `news/nse_announcements.py`
  - get_announcements(symbol): return official NSE filings for this stock
- [ ] 6.3 Create `news/macro_news.py`
  - get_macro_headlines(limit=5): fetch Google News RSS + ET RSS, return top headlines
- [ ] 6.4 Update `scanner/prompt_builder.py` — include news headlines in prompt

### Test criteria (must pass before Task 7)
- Finnhub returns news for RELIANCE, INFY, TCS
- NSE returns announcements for a stock with recent filings
- Macro news returns at least 3 headlines
- Adding news increases per-stock token count by no more than 250 tokens

---

## Task 7 — Journal + Self Learning

**Module:** `journal/`
**Depends on:** Tasks 1-6

### Subtasks
- [ ] 7.1 Create SQLite schema in `journal/journal_db.py`
  - trades table: id, symbol, entry_date, entry_price, sl, t1, t2, quantity, pattern, status, outcome
  - log_trade(trade_dict): insert new trade
  - update_outcome(trade_id, outcome): mark SL/T1/T2/open
  - get_open_trades(): return all open positions
  - get_closed_trades(): return all closed positions
- [ ] 7.2 Create `journal/journal_intelligence.py`
  - analyse_position(trade, live_data, news): call Claude Sonnet, return Hold/Add/Exit + reason
  - run_all(client): loop open trades, call analyse_position, return list of recommendations
- [ ] 7.3 Create `journal/self_learning.py`
  - compute_win_rates(): calculate win rate by pattern, sector, market condition
  - update_knowledge_md(): write performance rules to personal_edge.md
  - get_live_context(): return compact win rate summary for Claude prompt (skip if < 20 trades)

### Test criteria (must pass before Task 8)
- Trade logged, retrieved, and closed correctly in SQLite
- Journal intelligence returns Hold/Add/Exit verdict for a test open position
- Self learning skips gracefully when fewer than 20 closed trades exist
- personal_edge.md updated correctly when 20+ trades exist

---

## Task 8 — Telegram Alerts

**Module:** `alerts/`
**Depends on:** Tasks 1-7

### Subtasks
- [ ] 8.1 Create `alerts/telegram_bot.py`
  - send_message(text): send message via Telegram Bot API
  - TELEGRAM_BOT_TOKEN loaded from .env
  - Fail gracefully if token missing — log error, do not crash
- [ ] 8.2 Create `alerts/event_alerts.py`
  - check_sl_hit(position, live_price): return True if CMP below SL
  - check_target_hit(position, live_price): return True if CMP above T1 or T2
  - format_event_alert(event_type, symbol, cmp, level): return formatted message string
- [x] 8.3 Create `alerts/event_alerts.py` — entry zone alerts with direction/volume (FR-14)
  - check_entry_alert(symbol, cmp, entry, tick_buffer, avg_volume): return EntryAlert or None
  - EntryAlert dataclass: symbol, cmp, entry, direction, price_change_pct, volume_ratio, volume_trend, signal, timestamp
  - Signal classification: Strong / Caution / Warning / Neutral
  - 30-minute cooldown per symbol
  - SL and target alerts fire once only (no repeat)
  - format_entry_alert(alert): return formatted Telegram message
- [ ] 8.4 Create `alerts/scheduled_alerts.py`
  - morning_brief(journal_intelligence_results): format and send 9AM brief
  - evening_summary(scan_results, portfolio_pnl): format and send 5:30PM summary

### Alert message formats:
```
Event (instant):
🔴 SL HIT — JSW ENERGY
CMP ₹295 crossed below SL ₹298
Action required now

Morning brief (9AM):
📊 BHARATFORG — morning brief
Thesis: Ascending triangle breakout
Status: Still valid
News: No negative triggers
Recommendation: Hold | SL ₹1,920 | T1 ₹2,100

Evening summary (5:30PM):
📋 EOD summary — 23 May 2026
Scan: 107 stocks | Take Trade: 5 | Wait: 3
Portfolio P&L: +₹34,200 (+2.28%)
Top pick: RELIANCE — breakout + earnings beat
```

### Test criteria (must pass before Task 9)
- Test message received on Telegram within 5 seconds
- Event alert fires correctly on simulated SL hit
- Morning brief formatted correctly with Hold/Add/Exit per position
- Evening summary formatted correctly with scan counts and P&L
- Missing TELEGRAM_BOT_TOKEN logs error but does not crash app

---

## Task 9 — UI

**Module:** `ui/`
**Depends on:** Tasks 1-8

### Subtasks
- [ ] 9.1 Create `ui/app.py` — main entry point, tab structure, session state, sidebar
- [ ] 9.2 Create `ui/watchlist_tab.py` — live prices, sparklines, volume bars, verdict pills
- [ ] 9.3 Create `ui/scanner_tab.py` — full filter management UI
  - Active filters toggle (enable/disable each filter with checkbox)
  - Filter parameter controls (RSI min/max sliders, volume multiplier input)
  - Preset dropdown (Breakout / Momentum / Consolidation + custom)
  - Save current config as named preset
  - Create new preset from scratch
  - Available filters panel — add new filters to active set
  - Run Analysis button with test mode checkbox
  - Cost estimate before running
  - Sonnet cards for results
- [ ] 9.4 Create `ui/journal_tab.py` — trade table, win rate chart, journal intelligence output
- [ ] 9.5 Create `ui/position_sizing_tab.py` — entry/SL/target inputs, auto-calculate, scenario simulator
- [ ] 9.6 Create `ui/reports_tab.py` — PDF and CSV download buttons

### UI specifications (see design.md for full layout):
- Dark terminal theme — #0e1117 background, #22c55e positive, #ef4444 negative
- Top bar: Kite status dot, Nifty/BankNifty context chips, VIX, FII/DII, refresh button
- Market context banner: BULLISH/BEARISH/FLAT with Nifty level
- Sidebar: open positions with P&L progress bar + live news feed with stock/macro tags
- Watchlist rows: symbol, sector, sparkline (7 bars), volume bar, LTP, % change, RSI, verdict pill
- Sonnet cards: summary banner first, then 3-column detail layout
- One-click journal populate from Sonnet card

### Test criteria (must pass before Task 10)
- All 7 tabs load without error
- Dark theme renders correctly — no white backgrounds
- Watchlist shows live prices from Kite
- Sonnet card summary appears before raw indicators
- One-click journal populate works end to end

---

## Task 10 — Reports

**Module:** `reports/`
**Depends on:** Tasks 1-9

### Subtasks
- [ ] 10.1 Create `reports/pdf_report.py`
  - generate(haiku_results, sonnet_results, cost, date): return PDF bytes
  - Include only Take Trade and Wait stocks
  - Sonnet summary first on each card
  - Footer: date, cost, disclaimer
- [ ] 10.2 Create `reports/csv_export.py`
  - export(haiku_results, sonnet_results): return CSV string
  - All stocks — Sonnet values where available, Haiku estimates otherwise
  - Columns include Risk Profile: Low / Medium / High / Avoid

### Test criteria (must pass before paper trading)
- PDF generates without error for sample data
- PDF contains only Take Trade and Wait stocks
- CSV contains all scanned stocks with correct column headers
- Risk Profile column populated for all rows

---

## Paper Trading Phase (2 weeks — before real capital)

After all 10 tasks pass:

- [ ] Run full analysis every trading day for 2 weeks
- [ ] Record every TAKE TRADE and WAIT verdict
- [ ] Track: entry price, SL, T1, T2, actual outcome after 5 days
- [ ] Target: win rate above 50% before using real capital
- [ ] Verify: daily cost stays below Rs. 50
- [ ] Verify: data matches TradingView on 5 known stocks per day
