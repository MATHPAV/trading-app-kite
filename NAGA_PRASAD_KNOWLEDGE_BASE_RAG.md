# NAGA PRASAD METHODOLOGY — KNOWLEDGE BASE FOR AI ANALYSIS ENGINE
<!-- RAG document. Each ## section is a self-contained retrievable chunk: definition, exact rules, interpretation, integration, verification status. -->
<!-- VERIFICATION STATUS meanings:
     VERIFIED-SPEC  = encoded in a KIRO build spec with exact parameters
     SOURCE-STATED  = described in course material; parameters may be ours
     UNVERIFIED     = claim from course material with no supporting data; treat as hypothesis, never as fact
     PARKED         = documented but deliberately not in use -->

---

## CONCEPT: Open=Low (OL) and Open=High (OH) Candles

**Definition:** A daily candle where the open equals (within tolerance) the session low (OL, bullish) or the session high (OH, bearish). Color convention from source: blue = OL, golden/orange = OH.

**Exact rule (as encoded):**
- OL: `low >= open × (1 − 0.001)` AND `close > open`
- OH: `high <= open × (1 + 0.001)` AND `close < open`
- Tolerance 0.1% is our parameter (source is silent); literal tick-equality rejects economically identical candles.

**Interpretation — why it matters:** The open is where all overnight order flow collides. OL means that from the first trade, sellers never pushed price below the opening print for the entire session — one-sided buyer control from tick one. OH is the mirror for sellers. This is session-level control detection, the same underlying question as VSA effort-vs-result but read from range boundaries instead of volume/spread.

**Critical context rule — information content depends on surprise:**
- OL on a gap-up day (e.g., results announcement) is LOW information: the opening auction manufactured the condition; nobody had to buy their way to it. Mostly reflects absence of panic, not institutional intent.
- OL on a flat-open, no-news day is HIGH information: every rupee of the rise was paid for in the order book against real sellers, with no public catalyst — the classic footprint of a large player working an order.
- Therefore: always evaluate OL/OH together with gap % at open and news presence. The quiet-day signals are expected to carry most of the edge (hypothesis under backtest; see Killer Web spec gap/no-gap slice).

**Verification status:** SOURCE-STATED (concept) / VERIFIED-SPEC (encoding, Killer Web spec v1.0 §2.1).

---

## CONCEPT: Valid Bullish Patterns — the "2 of 8" Rule (Marubozu-class candles)

**Definition:** Source claims eight bullish candlestick types exist but only two are valid for entries: those where open=low AND close=high — full-control candles, buyers dominant from first tick to last. This is structurally a marubozu (a studied classical pattern, useful for external cross-validation).

**Interpretation:** Close=high adds evidence beyond OL alone because the final 30 minutes of an NSE session are reliably seller-heavy (day-trader square-off, MIS force-closures, profit-taking). Absorbing all of that without surrendering a tick is surprising, hence informative. It also implies buyers carried delivery exposure overnight with confidence — a different participant class than intraday scalpers.

**Cost:** joint condition is rare (~1–2% of candles); strict pattern needs a wide universe (Nifty 500) for statistical testing, not a 5-stock pilot.

**The six "invalid" patterns were never named in source material** (chart-heavy lecture, transcript lost the visuals). The testable reduction: full-control candles should outperform ordinary bullish candles as entry triggers. Not yet backtested.

**Verification status:** SOURCE-STATED; outperformance claim UNVERIFIED.

---

## CONCEPT: Institutional Candles (70% Body Rule + Location)

**Definition:** Candles indicating institutional participation. Shape condition: body ≥ 70% of total range. But the shape alone is NOT the signal — location is the condition that carries the evidence.

**Exact rules (as encoded, Killer Web spec v1.0 §2–3):**
- `body_ratio = |close − open| / (high − low) >= 0.70` (reject if high == low)
- Minimum size: `(high − low) >= 0.5 × ATR(14)` daily (our parameter; source says "larger in size" without a number)
- **Location gate (the decisive condition):** candle must form at/near a prior support/resistance level — formalized as: within 2% of a pivot low/high (2-bar fractal) from the last 120 trading days, using only pivots knowable at signal time (a pivot is only known 2 bars after it forms).

**Interpretation:** A 70%-body candle mid-trend with no level nearby is momentum, not evidence. The same candle AT a prior demand/supply zone is an institutional footprint — someone defended or attacked a level that matters. Every marked example in the source's visual SL document is location-anchored; unmarked big candles mid-trend are ignored by the instructor himself.

**Retest confirmation ("deletion"):** after the institutional candle forms, price often retraces INTO the candle's body, holds above its low, and reverses. The retest that holds is the confirmation of institutional activity. The candle's body defines the zone.

**Verification status:** SOURCE-STATED (concept + visual examples) / VERIFIED-SPEC (encoding) / predictive power UNVERIFIED pending backtest.

---

## CONCEPT: Luxman Ricka Zone (Trapping Zone)

**Definition:** A price zone where institutional players average their positions, creating a consolidation-then-reversal area where retail traders on the wrong side get trapped.

**Relationship to institutional candles (important — these are ONE mechanism, not two concepts):** the institutional candle CREATES the zone (its body is the zone boundary); the trapping behavior is what happens when price retests it — retail sells into the retest at what looks like breakdown, institutions absorb, price reverses, retail is trapped. A standalone retest-entry strategy can be specified after the base Killer Web strategy validates.

**Usage caution for AI reasoning:** "institutions are trapping retail" is a narrative, not a signal. It is unfalsifiable as an explanation for arbitrary price moves. Only use trapping-zone language when the concrete conditions hold (institutional candle at a level + retest holding the candle low). Never explain generic price action as manipulation.

**Verification status:** SOURCE-STATED; formalized only via the institutional-candle mechanism; standalone zone detection PARKED.

---

## CONCEPT: Cascading Multi-Timeframe Stop-Loss

**Definition:** A stop-loss TRIGGER method (not a stop level). Position is not exited on a price touch of the SL level; exit requires a confirmed sequence of closes across shrinking timeframes.

**Exact rules (long position; mirror for shorts):**
1. SL anchor = signal candle's daily low (never placed as a resting order)
2. Stage 1: a 60-minute candle CLOSES below the anchor → armed; record that hourly candle's low
3. Stage 2: a subsequent 30-minute candle CLOSES below the Stage-1 hourly low → exit at that 30-min close
4. Disarm: if a 60-minute candle closes back above the anchor before Stage 2 fires, reset to unarmed
5. NSE hourly candle boundaries: 09:15–10:15, 10:15–11:15, …, final 15:15–15:30

**Interpretation — why the mechanism is sound:** a resting stop order at an obvious level is visible liquidity that shakeouts/springs harvest cheaply (a wick can pierce and reverse in minutes). Requiring a full hourly CLOSE below the level forces sellers to hold price down for an hour; requiring a 30-minute close below the NEW low demands the breakdown keep extending. It converts the stop from a price (cheap to hunt) into a sequence of held closes (expensive to fake).

**Strategic significance for position sizing:** candle-anchored stops are typically 3–6% from entry vs 10–15% for full-structure stops. Below the 6.67% threshold (where risk cap ₹15,000 and capital cap ₹2,25,000 cross at 1% risk / 15% position on ₹15L capital), full position size is deployable. The cascade is the proposed protection that makes tight anchors survivable. Trade-off: more frequent stop-outs vs larger deployed size — net effect is the primary question of the Killer Web backtest (Arm A cascade vs Arm B hard stop on identical entries).

**Source claim "avoids ~80% of institutional stop-loss hunting":** UNVERIFIED — no sample, no methodology given. The dual-arm backtest is the verification.

**Verification status:** SOURCE-STATED (visual document, explicit rules) / VERIFIED-SPEC (Killer Web spec v1.0 §4.3) / effectiveness UNVERIFIED.

---

## CONCEPT: Killer Web Strategy (Equity Adaptation)

**Definition:** The integrated strategy: OL/OH institutional candle on the daily chart as trigger, validated context, entry next session, cascading SL as exit. Source frames it for index/stock options; the options wrapper (strike/expiry selection) was never taught and is deferred — current implementation is equity-only.

**Full rule set (as encoded, Killer Web spec v1.0):**
1. Signal: daily candle passes OL/OH (±0.1% tol) + body ≥ 70% + range ≥ 0.5×ATR(14)
2. Location gate: within 2% of a prior pivot S/R level (120-day lookback, knowledge-delay respected)
3. Regime gate: RSI-SPNP daily regime agrees (bullish for OL, bearish for OH); mixed = no trade
4. Entry: next session's open
5. First-hour check: if the first hourly candle closes beyond the signal candle's extreme, exit immediately
6. Exit: cascading SL (see Cascading Multi-Timeframe Stop-Loss) or time exit at T+20 daily bars
7. No target in v1 (source gives none); MFE/MAE recorded for future target design

**Decisions that are OURS, not the source's:** entry timing (next open), first-hour validation definition, T+20 time exit, all tolerance parameters, equity-only scope. Logged in Killer Web spec decision table.

**Verification status:** VERIFIED-SPEC (encoding) / profitability UNVERIFIED pending dual-arm backtest.

---

## CONCEPT: RSI-SPNP Indicator (Regime + Zones)

**Definition:** RSI(14, Wilder) with three moving averages computed on the RSI series itself (not price): a fast fractional EMA (~2.618-period), a 21-period SMA, and a 50-period SMA. "SPNP" = StockPro brand indicator suite.

**Exact rules (as encoded, RSI-SPNP spec v1.1):**
- RSI: period 14, Wilder smoothing (alpha = 1/14); avg-loss=0 edge case → RSI=100
- Fast MA: EMA of RSI, fractional period 2.618, α = 2/(period+1) ≈ 0.5528, seeded with first valid RSI value
- Regime: `bullish` = RSI > 50 AND fast MA > 50; `bearish` = both < 50; `mixed` = disagreement (no signal)
- Signal event: regime FLIP into bullish or bearish
- 21/50 SMAs of RSI: chart overlays ONLY — visual reference for RSI-level support/resistance. They appear in NO signal condition. (This was clarified late by the user; earlier source-note versions describing a 21×50 crossover rule are SUPERSEDED.)
- Bands: 85/30 (written notes) or 80/70/60-20/30/40 aggressive-reversal zones (visual slide) — display-only, cosmetic config
- NOT valid intraday (5/15/30-min) per source; daily/weekly/monthly only

**Multi-timeframe usage:**
- Monthly = long-term bias; Weekly = noise filter / primary swing reference; Daily = timing
- Only act on daily signals agreeing with weekly/monthly; daily-bullish against weekly/monthly-bearish = liquidity-trap pattern, skip (source's Natural Gas example)
- Higher-timeframe regime must always use the last COMPLETED weekly/monthly bar (no-lookahead rule)

**Role in the system:** context/regime filter feeding entry strategies (gate for Killer Web §3.2) — NOT a standalone trading system. It marks where zones are and which direction to respect; entry/SL/target logic lives elsewhere.

**Source claim "~85% accuracy":** UNVERIFIED — no sample size, no backtest, no date range given. Treated as marketing until the v1.1 backtest reports.

**Verification status:** VERIFIED-SPEC (spec v1.1 + Killer Web addendum) / predictive power UNVERIFIED.

---

## CONCEPT: 21-Day Moving Average as "Institutional MA"

**Definition:** Source prefers the 21-day MA over common periods (50/100/200), reasoning: ~252 trading days per year ÷ 12 months ≈ 21 trading days per month — one calendar month of institutional activity.

**Assessment for AI reasoning:** the trading-days arithmetic is genuine; the conclusion (institutions specifically anchor to 21) is plausible folklore, not established fact — note the source also cites his own birth date falling on the 21st as reinforcing the choice, which is numerology, not evidence. Use the 21-day MA as a reasonable monthly-rhythm reference; do not present "institutional MA" as established market microstructure.

**Verification status:** SOURCE-STATED / institutional-anchoring claim UNVERIFIED.

---

## CONCEPT: FII Positioning Matrix (Equity/Futures/Options Combination Table)

**Definition:** Market-direction prediction from the combination of FII net activity across three segments:

| # | Equity | Futures | Options | Prediction |
|---|--------|---------|---------|------------|
| 1 | BUY | BUY | BUY | Super bullish |
| 2 | BUY | BUY | SELL | Bullish |
| 3 | BUY | SELL | SELL | Sideways |
| 4 | SELL | SELL | BUY | Bearish |
| 5 | SELL | SELL | SELL | Super bearish |
| 6 | SELL | BUY | BUY | Bottom out |
| 7 | SELL | BUY | SELL | Profit booking |

**Supporting definitions (from source):** FII call-long + put-short = bullish options stance; FII put-long + call-short = bearish. "Options BUY/SELL" in the table refers to net directional stance derived this way.

**Nature of this signal:** positioning/flow data, categorically different from all price-action concepts above. Data source: daily FII/DII activity published by NSE/exchanges. NOT yet specified, NOT encoded, NOT backtested. Ambiguities pending: what threshold makes a segment "BUY" vs "SELL" (net value? contracts?), single-day vs multi-day aggregation, and whether the missing 8th combination (BUY/SELL/BUY) is deliberate or lost in transcription.

**Verification status:** SOURCE-STATED / PARKED pending walkthrough and specification.

---

## CONCEPT: Fundamentals Checklist (for AI deep-dive analysis)

**Components to check per stock (from source, Lecture 8):**
- Balance sheet: assets, liabilities, shareholders' equity — liquidity and solvency read
- Market capitalization: size classification and market perception
- PE ratio vs peers and history: over/under-valuation flag
- ROCE: EBIT ÷ (total assets − current liabilities) — profitability on capital
- Revenue/profit growth consistency (multi-year) and debt-to-equity trend
- Price action context: trend, key S/R (technical-fundamental cross-check)
- Market depth: order-book liquidity at price levels

**Usage:** checklist for the Sonnet deep-dive prompt when performing fundamental verification of technically-flagged stocks. Standard material — no proprietary claims to verify.

**Verification status:** SOURCE-STATED, uncontroversial.

---

## CONCEPT: PCR / IV / Options-Sentiment Family

**Summary (documented for completeness — PARKED, not in active use):**
- PCR = total puts ÷ total calls; > 1 bearish sentiment, < 1 bullish. Weekly/monthly PCR for trend, daily/intraday for timing. Sustained PCR > 1 over weeks = downtrend signal.
- IV spikes near expiry; source prescribes checking every 10–15 minutes near expiry — an intraday options discipline.
- SL/target setting via PCR+IV; hedging strategies for sideways markets (range-bound futures/options positioning).
- Source prescribes a 120-day daily practice routine for mastery.

**Why parked:** this family is an index-options intraday methodology — a different trading business from the positional equity system. It conflicts with the user's time constraints and current app architecture. Revisit only if options trading is deliberately taken up.

**Verification status:** SOURCE-STATED / PARKED.

---

## META: Source-Material Reliability Rules (apply to ALL concepts above)

1. **Origin:** all Naga Prasad content derives from auto-transcribed lecture notes ("living study notes"). Transcription errors are documented facts of this corpus: "SPNB/Stock Pro New Brand" was an auto-summarizer invention (actual: SPNP/StockPro); "2.16", "2.61", "2.613" all referred to the same 2.618 fast-MA period; an earlier 21×50 crossover rule was superseded by direct clarification.
2. **Unsourced statistics:** every precision claim in this corpus (85% accuracy, 84% probability, 80% stop-hunt avoidance, 94% match-up, 3.13% weekly returns) arrives with zero sample size, methodology, or date range. The AI must NEVER cite these numbers as evidence. Each is a hypothesis; the backtest specs are the verification path.
3. **Chart-example evidence:** all worked examples (Reliance, Natural Gas, Ruchira) are single hand-picked instances. Marked-up charts are the most persuasive and least reliable evidence form; they define rules, they do not validate them.
4. **Position-sizing schemes in the source (1/3 portfolio, 3-way capital split, 18–24 stock diversification, weekly 3–5% mechanical exits) are NOT adopted** — they belong to a different (high-frequency rotation) style and conflict with the app's ₹15L / 1% risk / 4–5 position architecture. The app's own sizing rules govern.
5. **Signal information content scales with surprise:** any signal that context makes near-inevitable (OL on a gap day, bullish candle in a raging uptrend) carries little information. Always condition on context (gap, news, location, regime) before weighting a signal.
6. **When methodology and app architecture conflict, the app's decision log governs.** Our-parameter decisions (tolerances, lookbacks, entry timing) are documented in the KIRO spec decision tables and are the operative rules.
