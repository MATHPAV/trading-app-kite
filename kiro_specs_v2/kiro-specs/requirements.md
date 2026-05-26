# Requirements — Trading Analysis App v4 (trading-app-kite)

## Project Overview

An AI-powered technical analysis tool for NSE swing trading. Single user (Vivek).
Not advisory, not algo trading — users make all decisions.
Framed as a software tool. No SEBI RA licence required.

- Capital: Rs. 15,00,000
- Max risk per trade: Rs. 15,000 (1% of capital)
- Max per position: Rs. 2,25,000 (15% of capital)
- Max simultaneous positions: 4-5
- Target monthly return: 1-3%
- Market: NSE India
- Trading style: Swing + positional

---

## FR-01 — Data Layer (Kite Connect)

As a trader, I want the app to connect to Kite Connect so that I have reliable market data.

**Acceptance criteria:**
- GIVEN the app starts, WHEN the Kite token has expired, THEN prompt the user to re-login before any data fetch
- GIVEN a valid token, WHEN the app fetches historical data, THEN return 6 months OHLCV candles for any NSE stock
- GIVEN a valid token, WHEN the app fetches a live quote, THEN return LTP, volume, and today's OHLC
- GIVEN jugaad-data or NSELive is imported, THEN fail — Kite Connect must replace them completely
- GIVEN get_ohlcv_with_today() is called at any time, WHEN today's candle is missing from historical data AND market is open (volume > 0), THEN append today's partial candle built from live quote

---

## FR-02 — Built-in Filter Engine (replaces Chartink)

As a trader, I want the app to automatically filter Nifty 500 stocks so that I do not need to upload Chartink CSVs manually.

**Acceptance criteria:**
- GIVEN EOD run starts, WHEN filter engine runs, THEN fetch Nifty 500 OHLCV from Kite automatically
- GIVEN filter engine runs, WHEN a stock fails any active filter, THEN exclude it from the scanner input
- GIVEN config.py has a filter disabled, WHEN filter engine runs, THEN skip that filter without code changes
- GIVEN a new filter file is added to filters/, WHEN filter engine runs, THEN include it automatically
- GIVEN filter engine completes, THEN produce a shortlist of 50-100 stocks for the AI scanner

**Standard filters to ship:**
- EMA filter: price above 200 EMA, EMA 20 above EMA 50
- RSI filter: RSI between 45 and 70
- Volume filter: today volume above 1.5x 20-day average
- MACD filter: MACD above signal line

---

## FR-03 — Stock Scanner (AI — Two Phase)

As a trader, I want AI to scan filtered stocks so that I can identify the best setups each day.

**Acceptance criteria:**
- GIVEN filtered stock list, WHEN Phase 1 runs, THEN scan all stocks in parallel with PARALLEL_WORKERS=3
- GIVEN Phase 1 completes, WHEN a stock has verdict TAKE TRADE or WAIT, THEN send it to Phase 2
- GIVEN Phase 1 completes, WHEN a stock has verdict SKIP, THEN exclude from Phase 2
- GIVEN Phase 2 runs, WHEN analysing a stock, THEN produce entry, SL, T1, T2, R:R, position size
- GIVEN test mode is enabled, WHEN scan runs, THEN process only 5 stocks
- GIVEN any AI response, WHEN parsing verdict, THEN normalise BUY/SELL/buy/sell to TAKE TRADE/SKIP

---

## FR-04 — Indicators

As a trader, I want technical indicators that match TradingView so that my analysis is accurate.

**Acceptance criteria:**
- GIVEN OHLCV data, WHEN EMA is calculated, THEN match TradingView EMA 9/20/50/200 within 0.5%
- GIVEN OHLCV data, WHEN RSI is calculated, THEN use Wilder smoothing (ewm alpha=1/14) matching TradingView
- GIVEN OHLCV data, WHEN Bollinger Bands are calculated, THEN use sample std (ddof=1) matching TradingView
- GIVEN OHLCV data, WHEN OBV is calculated, THEN use numpy vectorised cumsum (not Python loop)
- GIVEN any indicator value, WHEN it is NaN or inf, THEN sanitise before passing to AI prompt

---

## FR-05 — News Integration

As a trader, I want live news per stock and macro news so that Claude can factor news into verdicts.

**Acceptance criteria:**
- GIVEN a stock is being analysed, WHEN news fetch runs, THEN call Finnhub API for latest 3 headlines
- GIVEN a stock is being analysed, WHEN NSE announcements are fetched, THEN return official corporate filings
- GIVEN EOD run starts, WHEN macro news is fetched, THEN return headlines from Google News RSS and ET RSS
- GIVEN news and technicals are available, WHEN Claude analyses a stock, THEN include both in a single API call
- GIVEN a news item mentions earnings beat, WHEN Claude sees it, THEN factor positively into verdict
- GIVEN a news item mentions SEBI notice or promoter selling, WHEN Claude sees it, THEN flag as risk

---

## FR-06 — Telegram Alerts

As a trader, I want Telegram alerts so that I am notified of important events without opening the app.

**Acceptance criteria:**
- GIVEN SL is hit on an open position, WHEN live monitor detects it, THEN send Telegram alert within 30 seconds
- GIVEN target is hit on an open position, WHEN live monitor detects it, THEN send Telegram alert within 30 seconds
- GIVEN time is 9:00 AM on a trading day, WHEN scheduled alert runs, THEN send morning brief for each open position
- GIVEN time is 5:30 PM on a trading day, WHEN scheduled alert runs, THEN send EOD summary with scan results
- GIVEN Telegram bot token is missing, WHEN alert fires, THEN log error and continue without crashing

---

## FR-07 — Journal Intelligence

As a trader, I want the app to review my open positions against live data so that I know whether to hold, add, or exit.

**Acceptance criteria:**
- GIVEN an open position exists in journal, WHEN journal intelligence runs, THEN fetch live Kite data for that stock
- GIVEN live data is fetched, WHEN Claude analyses the position, THEN check if original thesis is still valid
- GIVEN Claude analyses the position, WHEN SL is within 2% of CMP, THEN flag as SL approaching in output
- GIVEN Claude analyses the position, WHEN target is within 3% of CMP, THEN flag as target approaching in output
- GIVEN journal intelligence completes, THEN output Hold / Add / Exit with reason and updated SL and target
- GIVEN journal intelligence output is ready, WHEN 9AM scheduled alert runs, THEN include in Telegram morning brief

---

## FR-08 — Position Sizing Calculator

As a trader, I want a position sizing calculator so that I never risk more than Rs. 15,000 per trade.

**Acceptance criteria:**
- GIVEN entry price and SL are entered, WHEN calculator runs, THEN compute max shares = 15000 / (entry - SL)
- GIVEN max shares is computed, WHEN trade value exceeds Rs. 2,25,000, THEN reduce shares to fit 15% cap
- GIVEN a Sonnet card is shown, WHEN trader clicks populate, THEN auto-fill entry, SL, T1, T2 in calculator
- GIVEN entry, SL, T1 are entered, WHEN R:R is computed, THEN show ratio as e.g. 1:3.5

---

## FR-09 — Trade Journal

As a trader, I want to log every trade so that I can track my win rate and learn from outcomes.

**Acceptance criteria:**
- GIVEN a trade is entered, WHEN saved, THEN store entry date, price, SL, T1, T2, quantity, pattern in SQLite
- GIVEN a Sonnet card is shown, WHEN trader clicks log trade, THEN auto-populate journal entry
- GIVEN 5 trading days have passed since entry, WHEN outcome is recorded, THEN mark as SL hit / T1 / T2 / open
- GIVEN journal has 20+ closed trades, WHEN win rate is computed, THEN show win rate per pattern type

---

## FR-10 — AI Chat

As a trader, I want to ask questions about today's scan so that I can get deeper context on any stock.

**Acceptance criteria:**
- GIVEN general chat is opened, WHEN a question is asked, THEN include all Haiku and Sonnet results as context
- GIVEN per-stock chat is opened, WHEN a question is asked, THEN include raw indicators, both scan results, and news
- GIVEN threshold slider is changed, WHEN chat is used, THEN read threshold dynamically from slider state

---

## FR-11 — Reports

As a trader, I want PDF and CSV reports so that I have a record of each day's analysis.

**Acceptance criteria:**
- GIVEN scan completes, WHEN PDF is generated, THEN include only Take Trade and Wait stocks
- GIVEN PDF is generated, WHEN a stock card is shown, THEN display Sonnet summary first, raw indicators second
- GIVEN scan completes, WHEN CSV is generated, THEN include all stocks with Sonnet values or Haiku estimates
- GIVEN CSV is generated, THEN include Risk Profile column: Low / Medium / High / Avoid

---

## FR-12 — Live Market Monitor

As a trader, I want live monitoring during market hours so that I am alerted to events on my shortlisted stocks.

**Acceptance criteria:**
- GIVEN market hours are 9:15 AM to 3:30 PM, WHEN live monitor runs, THEN subscribe to previous evening shortlist via KiteTicker
- GIVEN a subscribed stock crosses below its SL, WHEN detected, THEN fire event alert immediately
- GIVEN a subscribed stock crosses above its target, WHEN detected, THEN fire event alert immediately
- GIVEN live monitor is running, WHEN Streamlit UI is closed, THEN continue running as background process

---

## FR-13 — Self-Learning from Trade History

As a trader, I want the app to learn from my trade history so that verdicts improve over time.

**Acceptance criteria:**
- GIVEN a trade is closed in journal, WHEN self_learning.py runs, THEN update win rate by pattern, sector, market condition
- GIVEN win rate data exists, WHEN knowledge.md is updated, THEN write performance rules automatically
  - Example rule: "Ascending triangle in bullish market — 78% win rate (9/12 trades)"
  - Example rule: "Rising wedge in IT sector — avoid, 33% win rate (2/6 trades)"
- GIVEN scan is about to run, WHEN live context is prepared, THEN pass current win rates to Claude as context
- GIVEN fewer than 20 closed trades exist, WHEN self learning runs, THEN skip — insufficient data

---

## FR-14 — Live Entry Alerts

As a trader, I want Telegram alerts when a stock approaches my planned entry level so that I can act in time.

**Acceptance criteria:**
- GIVEN a stock is on my entry watchlist, WHEN CMP comes within 0.5% of entry level, THEN fire a Telegram alert
- GIVEN entry alert fires, THEN include price direction (rising/falling) over last 5 minutes
- GIVEN entry alert fires, THEN include volume ratio vs 20-day average (rising/declining)
- GIVEN direction is rising AND volume > 1.2x avg, THEN classify signal as Strong
- GIVEN direction is rising AND volume < 0.8x avg, THEN classify signal as Caution
- GIVEN direction is falling AND volume > 1.2x avg, THEN classify signal as Warning
- GIVEN direction is falling AND volume < 0.8x avg, THEN classify signal as Neutral
- GIVEN an entry alert has fired for a symbol, WHEN less than 30 minutes have passed, THEN do not fire another entry alert for that symbol
- GIVEN price moves more than 1% away from entry and returns, THEN reset cooldown and allow new alert
- GIVEN SL is hit, THEN fire alert once only — no repeat
- GIVEN target is hit, THEN fire alert once only — no repeat

---

## Non-Functional Requirements

- Scan 107 stocks in under 10 minutes (PARALLEL_WORKERS=3)
- Single stock data fetch under 5 seconds
- Daily API cost under Rs. 50
- All indicators match TradingView within 0.5%
- temperature=0 on all AI calls — same stock + same data = same verdict every run
- No silent failures — every error logged with stock name and error type
- Platform: Windows local machine, Python 3.12+, Streamlit localhost:8501
- Event alerts delivered within 30 seconds of trigger

---

## Out of Scope

- US market stocks
- NewsAPI
- WhatsApp alerts
- Scheduled auto-run
- Multi-user or cloud deployment
- Order execution
- Parallel Sonnet processing
- Email daily summary
