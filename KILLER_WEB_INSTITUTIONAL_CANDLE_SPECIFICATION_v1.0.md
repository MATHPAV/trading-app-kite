# KILLER WEB EQUITY STRATEGY & INSTITUTIONAL CANDLE DETECTOR — BUILD SPECIFICATION v1.0

**For:** KIRO implementation
**Depends on:** Kite Connect historical API (daily + 60-minute + 30-minute candles); RSI-SPNP engine per spec v1.1 (regime output is consumed here)
**Relationship to RSI-SPNP spec v1.1:** additive. v1.1 remains valid; changes to it are listed in Section 10 (Addendum) — nothing in v1.1 is reversed.
**Source methodology:** Naga Prasad — Killer Web strategy (Lecture 8), institutional candles (notes), SL methodology (Market Notes visual document). Gaps resolved per decision log, Section 9.

---

## 1. PURPOSE & SCOPE

Build and backtest an equity swing strategy assembled from three source components:

1. **Signal:** Open=Low (bullish) / Open=High (bearish) daily "institutional" candle
2. **Context gates:** candle at a prior support/resistance level + RSI-SPNP regime agreement
3. **Exit:** SL anchored below/above the signal candle, triggered only by the cascading multi-timeframe close-confirmation sequence (not by price touch)

**This spec is a STRATEGY test (v2-class), not a signal-quality test.** Unlike RSI-SPNP v1.1, this has entries, exits, and per-trade P&L — because the exit logic (cascade) is itself part of what is being tested.

**Scope decisions (fixed):**
- **Equity only.** The source frames Killer Web for options; strike/expiry selection was never taught. Options wrapper deferred until source material exists. (Decision #1)
- Long and short signals both detected; backtest reports them separately. (NSE shorting constraints for delivery are a live-trading concern, not a backtest concern — but the report must keep sides separate so the long-only subset is readable.)

---

## 2. SIGNAL CANDLE DEFINITIONS (daily timeframe)

### 2.1 OL / OH candles (with tolerance)
- `OL` (bullish): `low >= open × (1 − TOL_OLOH)` AND `close > open`
- `OH` (bearish): `high <= open × (1 + TOL_OLOH)` AND `close < open`
- Config: `TOL_OLOH = 0.001` (0.1%). Sensitivity runs at 0.0005 and 0.002 required.
- Rationale for tolerance: literal open==low to the paisa fails economically identical candles on liquid stocks. (Decision #2)

### 2.2 Institutional body condition
- `body_ratio = |close − open| / (high − low)` ; require `body_ratio >= 0.70`
- Guard: if `high == low` (no range), the candle is rejected — no division by zero, no signal.
- Config: `MIN_BODY_RATIO = 0.70`. Sensitivity at 0.60 and 0.80 required.

### 2.3 Minimum size condition
- Candle range must be meaningful: `(high − low) >= 0.5 × ATR(14)` computed on daily bars.
- Rationale: a 70% body on a 0.2% range candle is noise, not an institutional footprint. This threshold is OUR addition (the source implies "larger in size" without a number). (Decision #3)

**A daily candle is a `signal_candle` when 2.1, 2.2, and 2.3 all hold.**

---

## 3. CONTEXT GATES (both must pass for a signal candle to become a trade candidate)

### 3.1 Location gate — at a prior support/resistance level
Level definition (consistent with the existing Chartink accumulation filter's convention):
- **Support levels:** pivot lows on the daily chart — a bar whose low is strictly lower than the lows of the 2 bars on each side — within the last `LEVEL_LOOKBACK = 120` trading days, using only bars completed before the signal candle.
- **Resistance levels:** mirror with pivot highs.
- Gate: for an OL (bullish) signal, the signal candle's low must be within `LEVEL_PROXIMITY = 2%` of at least one prior support pivot. For OH (bearish), the high within 2% of a prior resistance pivot.
- Config: both parameters tunable; sensitivity at proximity 1% and 3% required.
- The matched level's price is recorded per signal (`anchor_level`) for audit.
- Source basis: every marked example in the SL visual document is location-anchored; the text says "at key levels." The pivot formalization is OURS. (Decision #4)

### 3.2 Regime gate — RSI-SPNP agreement
- Consume the daily regime series from the RSI-SPNP v1.1 engine (same computation path — do NOT re-implement).
- OL signal requires regime = `bullish` on the signal bar; OH requires `bearish`. `mixed` fails the gate.
- Higher-timeframe alignment (`htf_aligned` per v1.1 Section 4) is recorded as a column, NOT required — the backtest must show whether it helps. (Decision #5)

---

## 4. TRADE LIFECYCLE

### 4.1 Entry
- Trigger: signal candle passing both gates on day T.
- Entry: **next session's open (T+1 open)**, market price assumed = open price. (Decision #6)
- One open position per stock; a new signal in the same stock while a position is open is logged but not traded.

### 4.2 First-hour invalidation check
- If, during the first 60-minute candle after entry, that candle **closes** below the signal candle's low (long) / above the signal candle's high (short), exit at that hourly close. This is the "hourly validation" resolved as: entry stands unless the cascade's first stage fires immediately. (Decision #7)

### 4.3 Cascading stop-loss (the exit under test)
For a long position (mirror exactly for shorts):
- **Stage 1:** a 60-minute candle **closes** below the signal candle's daily low → arm Stage 2, record that 60-min candle's low as `stage1_low`.
- **Stage 2:** a subsequent 30-minute candle **closes** below `stage1_low` → **exit at that 30-minute close**.
- If price recovers such that a 60-minute candle closes back above the signal candle's low before Stage 2 fires, disarm (reset to unarmed state).
- No price-touch stop exists. The SL "level" (signal candle low) is an anchor for the cascade, never an order.

### 4.4 Target / time exit
The source specifies no target. v1 uses a time-based exit to keep the test clean: **exit at close of bar T+20 (daily)** if the cascade never fired. (Decision #8)
- Record MFE (maximum favorable excursion) and MAE (maximum adverse excursion) per trade so v1.1 of this spec can design a real target from data rather than invention.

### 4.5 Comparison arm (mandatory — this is the point of the backtest)
Every trade is simulated TWICE with identical entries:
- **Arm A (cascade):** exit per 4.2/4.3/4.4.
- **Arm B (hard stop):** classic price-touch stop at the signal candle's low (long) — exits intraday the moment any trade prints below it — same T+20 time exit otherwise.
- The claim under test ("cascade avoids ~80% of stop hunting") reduces to: Arm A's expectancy and stop-out rate vs Arm B's, on identical signals. This directly addresses the deep-SL/position-sizing problem: candle-anchored stops are tight enough to escape the 6.67% risk-cap binding, IF the cascade prevents them from being farmed by shakeouts.

---

## 5. DATA REQUIREMENTS (this is where this build differs most from v1.1)

- **Daily candles:** as v1.1 (7 years, chunked fetch).
- **60-minute and 30-minute candles:** required for the cascade. Kite historical API constraints: intraday intervals have shorter per-request windows (60-minute ≈ 400 days/request; 30-minute less) — chunked fetching mandatory; total intraday history availability from Kite is limited (typically back to ~2015 for large caps, less for others). **The backtest window is bounded by intraday data availability, not daily** — expect an effective window of roughly 5–7 years on large caps; the engine must report the actual window used per stock.
- Session-boundary correctness: hourly candles on NSE run 09:15–10:15, 10:15–11:15, … final short candle 15:15–15:30. The engine must use Kite's candle boundaries as-is, never resample intraday from minute data with naive clock alignment.
- Corporate-action integrity: signal logic compares today's intraday prices to a prior daily candle's low — a split/bonus between them corrupts the comparison. Use adjusted data consistently across all intervals; if adjustment consistency cannot be verified for a stock, exclude it with an explicit warning (no silent skip).
- v1 universe: same 5 stocks as v1.1 for engine validation. Signal frequency is expected to be LOW (OL+body+size+location+regime is a five-way AND); if the 5-stock run produces < 30 trades, widen to Nifty 100 before drawing any conclusion. (Decision #9)

---

## 6. OUTPUTS

1. `trades_<SYMBOL>.csv` — one row per simulated trade:
   `stock, signal_date, side, entry_date, entry_price, anchor_level, body_ratio, gap_pct_at_entry, regime, htf_aligned, armA_exit_date, armA_exit_price, armA_exit_reason (cascade|time|first_hour), armA_ret, armB_exit_date, armB_exit_price, armB_exit_reason (stop|time), armB_ret, mfe, mae`
2. `summary.csv` — per side (long/short) × arm (A/B): trade count, win rate, avg win, avg loss, expectancy, stop-out rate, avg holding days. Slices: all trades; htf_aligned = 1; gap vs no-gap at entry (`gap_pct_at_entry` above/below 1%) — the gap slice tests whether quiet-day signals outperform gap-manufactured ones.
3. Signal Chart view extension (reuses v1.1 D2): mark signal candles (▲/▼), anchor level line, and for reviewed trades the cascade stages. Same one-engine-two-consumers rule as v1.1.

---

## 7. NO-LOOKAHEAD & CORRECTNESS RULES

- Pivot levels (3.1) use only bars fully completed before the signal candle (the 2-bars-each-side pivot definition means a pivot is only "known" 2 bars after it forms — the engine must respect that knowledge delay).
- Regime on the signal bar uses that bar's close (signal is evaluated after the daily close; entry is next open — consistent).
- Cascade evaluation walks intraday candles strictly in time order; Stage 2 may only consult 30-minute candles that begin after the Stage 1 hourly candle closes.
- All v1.1 correctness rules (deterministic seed, no silent exceptions, config centralized) carry over.

---

## 8. ACCEPTANCE CRITERIA

**Engine correctness (KIRO):**
1. Candle classification spot-check: 20 flagged signal candles verified by eye on TradingView (OL/OH, body ratio, location) — dates and values must match.
2. Cascade replay: for 5 sample trades, a human can follow the printed intraday candle sequence and confirm each stage fired per the rules.
3. Pivot knowledge-delay unit test passes (a pivot must not gate a signal that occurs less than 2 bars after the pivot bar).
4. Synthetic random-walk input: Arm A and Arm B expectancies both ≈ 0 minus nothing (no costs in v1) — an engine finding edge in noise is broken.
5. Per-stock effective data window reported.

**Strategy verdict (Vivek's gate):**
- Primary: does Arm A (cascade) beat Arm B (hard stop) on expectancy at equal entries? If yes, the cascade earns its place and the "stop-hunt avoidance" claim has evidence; if no, hard stops are simpler and the cascade is dropped.
- Secondary: long-side expectancy positive and win rate ≥ random-baseline-adjusted threshold as in v1.1 philosophy.
- The gap/no-gap slice determines whether a `MAX_GAP` entry filter is added in v1.1 of this spec.

---

## 9. DECISION LOG

| # | Decision | Rationale |
|---|---|---|
| 1 | Equity-only; options deferred | Source never taught strike/expiry; encoding it would be invention |
| 2 | OL/OH tolerance 0.1% (sensitivity 0.05%/0.2%) | Literal tick-equality fails economically identical candles; source silent on tolerance |
| 3 | Minimum size = 0.5 × ATR(14) | Source says "larger in size" with no number; ours, sensitivity-tested |
| 4 | Location = pivot-based S/R (2-bar fractal, 120-day lookback, 2% proximity) | Formalizes "at key levels"; consistent with accumulation filter conventions; parameters ours |
| 5 | Regime gate required; HTF alignment recorded not required | Same test-the-claim philosophy as v1.1 decision #1 |
| 6 | Entry at next session open | Vivek accepted recommendation; simplest honest fill assumption |
| 7 | Hourly validation = first hour must not fire cascade Stage 1 | Vivek accepted recommendation; least-invented reading of "1-hour confirms" |
| 8 | Time exit T+20; MFE/MAE recorded for future target design | Source gives no target; inventing one would contaminate the cascade test |
| 9 | 5-stock pilot; auto-escalate to Nifty 100 if < 30 trades | Five-way AND condition makes signal scarcity likely |
| 10 | Dual-arm simulation (cascade vs hard stop) on identical entries | Isolates the exit mechanism — the actual claim under test |
| 11 | "80% stop-hunt avoidance" treated as unverified | Same standard as every other unsourced statistic in this material |

---

## 10. ADDENDUM — CHANGES TO RSI-SPNP SPEC v1.1

1. **Decision log #4 (85/30 bands): uncertainty resolved.** The Market Notes visual document confirms upper band 85 was a course-material claim, but the RSI slide in the same document shows the instructor's actual framing as 80/70/60 upper and 20/30/40 lower "aggressive reversal" zones, with 50 as the operative line. **No spec change** — bands remain display-only — but the Signal Chart may render 85/30 OR 80/20 dashed lines; treat as cosmetic config (`RSI_BAND_UPPER`, `RSI_BAND_LOWER`), default 85/30 per the written notes.
2. **New consumer:** the regime series (v1.1 Section 2.3) is now consumed by this spec's Section 3.2 gate. Engineering implication: the regime computation must be importable as a module function, not locked inside the backtest script. If KIRO built it as a standalone script, refactor to `indicators/rsi_spnp.py` exposing `regime(daily_close) -> pd.Series`.
3. **Confirmed non-changes:** signal definition (regime flip), 21/50 as overlays only, fast MA = EMA 2.618 — all unchanged. The instructor's note "I do not use RSI for intraday trading" (visual doc) reinforces v1.1's daily-and-above scope; no intraday RSI anywhere.

---

## 11. RELATIONSHIP MAP (why these pieces, for the record)

- OL/OH candle = session-level control detection (concept 1) — the trigger
- 70% body + size = institutional footprint filter (concept 3) — trigger quality
- Location gate = the condition that makes the candle evidence rather than momentum (concept 3/4 — the trapping-zone mechanism is the retest of these candles; explicit retest-entry variant deferred to a future spec)
- RSI-SPNP regime = context gate (spec v1.1) — direction agreement
- Cascading SL = exit under test (SL visual document) — the proposed cure for both stop-hunting and the deep-SL position-sizing erosion
- Luxman Ricka zone: covered implicitly (the signal candle's body IS the zone); a standalone retest-entry strategy can be specified later if this base strategy validates
