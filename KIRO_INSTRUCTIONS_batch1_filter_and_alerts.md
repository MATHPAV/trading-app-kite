# KIRO IMPLEMENTATION INSTRUCTIONS — BATCH 1
# Filter Layer Correction + Position Alerts

**Reference specs:** `SL_ENTRY_FRAMEWORK_v2.4`, `personal_edge.md`
**Scope:** filter layer, Sonnet prompt gates, rejection logging, Telegram alerts
**Out of scope:** M1/M2/M3 modules, LLM routing, knowledge synthesis

---

## 0. WHY THIS CHANGE

The current Sonnet gate was validated against 43 closed trades and found
inverted. Trades it would classify `TAKE TRADE` won **40%** of the time and
returned **+₹4,759**. Trades it excluded won **69%** and returned **+₹22,012**.

Root cause: `R:R >= 2.0` combined with `SL depth <= 6%` is only jointly
satisfiable with a tight stop. Eight of the eleven trades passing the R:R gate
had stops below 3% — the worst-performing band in the record (avg R −0.12).

Compounded pass rate was `0.49 × 0.28 × 0.95 = 13%` before three further filters,
which is why 100-stock scans return nothing.

---

## 1. CONFIG — add to `config.py`

Every value below is a threshold that will move as evidence accumulates.
**No inline constants anywhere in the filter code.**

```python
# ── Stop depth band (SL_ENTRY_FRAMEWORK v2.4 Rule 2) ─────────────────
SL_DEPTH_HARD_MIN_PCT      = 3.0    # below this: REJECT, whipsaw zone
SL_DEPTH_PREFERRED_MIN_PCT = 6.0
SL_DEPTH_PREFERRED_MAX_PCT = 10.0
SL_DEPTH_HARD_MAX_PCT      = 10.0   # above this: REJECT

# ── Expectancy gate (Rule 4) — REPLACES the R:R ratio gate ───────────
EXPECTANCY_MIN_PCT          = 2.0   # preferred depth band
EXPECTANCY_MIN_PCT_RAISED   = 3.0   # 3-6% depth band
TARGET_ZONE_MIN_PCT         = 5.0
TARGET_ZONE_MAX_PCT         = 8.0
REGULATORY_COST_PCT         = 0.24  # COMPUTABLE
SLIPPAGE_PCT_LIQUID         = 0.05  # UNVERIFIED -> measure from own fills
SLIPPAGE_PCT_MID            = 0.20  # UNVERIFIED
SLIPPAGE_PCT_SMALL          = 0.40  # UNVERIFIED

# ── Win rate (Rule 4) ────────────────────────────────────────────────
WIN_RATE_LOOKBACK_TRADES    = 25
WIN_RATE_FALLBACK           = 0.65  # used only when < 25 closed trades exist
WIN_RATE_FLOOR_MARGIN_PTS   = 5.0

# ── Events (Rule 9) ──────────────────────────────────────────────────
EARNINGS_BLACKOUT_SESSIONS  = 15    # was 3
EARNINGS_REVIEW_TRIM_SESSIONS = 5
EARNINGS_UNKNOWN_SIZE_MULT  = 0.5   # degraded path

# ── Portfolio (Rules 8, 10) ──────────────────────────────────────────
MAX_CONCURRENT_POSITIONS    = 5
DRAWDOWN_WARN_PCT           = -2.0
DRAWDOWN_HALT_PCT           = -3.0
DRAWDOWN_RESUME_PCT         = -1.5

# ── Sizing (Rule 5) ──────────────────────────────────────────────────
RISK_BUDGET_INR             = 6000   # stage 1 of 6000 -> 9000 -> 12000
MAX_POSITION_VALUE_INR      = 225000
TOTAL_CAPITAL_INR           = 1500000

# ── Alerts ───────────────────────────────────────────────────────────
ALERT_LOSS_PCT              = -5.0
ALERT_LOSS_R                = -0.70
ALERT_COOLDOWN_HOURS        = 24
TELEGRAM_BOT_TOKEN          = ""     # from env, never committed
TELEGRAM_CHAT_ID            = ""     # from env
```

---

## 2. FILTER LAYER — `filters/entry_gates.py`

### 2.1 Execution order — strict, cheapest first

Run **entirely in Python/pandas before any LLM call.** Zero hallucination risk on
gate decisions, and no tokens spent on candidates that were never eligible.

```
1. concurrency_gate     ← portfolio state, no market data needed
2. drawdown_gate        ← portfolio state
3. depth_gate           ← needs SL anchor
4. earnings_gate        ← needs events module
5. expectancy_gate      ← needs target level
   ────────────────────────────────────────
   survivors → Haiku (Phase 1) → Sonnet (Phase 2)
```

Short-circuit on first failure. Log every rejection (§3).

### 2.2 Depth gate — REPLACES the `<= 6%` ceiling

```python
def depth_gate(entry, sl_anchor):
    depth = (entry - sl_anchor) / entry * 100

    if depth < SL_DEPTH_HARD_MIN_PCT:
        return Reject("DEPTH_TOO_TIGHT", depth, SL_DEPTH_HARD_MIN_PCT)
    if depth > SL_DEPTH_HARD_MAX_PCT:
        return Reject("DEPTH_TOO_WIDE", depth, SL_DEPTH_HARD_MAX_PCT)

    if SL_DEPTH_PREFERRED_MIN_PCT <= depth <= SL_DEPTH_PREFERRED_MAX_PCT:
        return Pass(depth=depth, expectancy_bar=EXPECTANCY_MIN_PCT)
    # 3-6% band: allowed, but must clear a higher bar
    return Pass(depth=depth, expectancy_bar=EXPECTANCY_MIN_PCT_RAISED)
```

**Do not tighten a stop to bring it inside the band.** A stop outside the band
means the *setup* is unclear, not that the stop is wrong. Reject the candidate.

### 2.3 Expectancy gate — REPLACES `R:R >= 2.0`

```python
def expectancy_gate(entry, sl_anchor, t1, bar, liquidity_tier):
    target_pct = (t1 - entry) / entry * 100
    stop_pct   = (entry - sl_anchor) / entry * 100

    if not (TARGET_ZONE_MIN_PCT <= target_pct <= TARGET_ZONE_MAX_PCT):
        return Reject("TARGET_OUTSIDE_ZONE", target_pct, None)

    wr   = trailing_win_rate(WIN_RATE_LOOKBACK_TRADES) or WIN_RATE_FALLBACK
    cost = REGULATORY_COST_PCT + slippage_for(liquidity_tier)
    exp  = wr * target_pct - (1 - wr) * stop_pct - cost

    if exp < bar:
        return Reject("EXPECTANCY_BELOW_BAR", exp, bar)
    return Pass(expectancy=exp, win_rate_used=wr)
```

**`t1` must be a prior structural resistance level, not a multiplier applied to
the stop.** If no such level exists inside the 5–8% zone, reject.

**Win-rate floor — halt condition, checked once per scan run, not per candidate:**

```python
breakeven_wr = (stop_pct + cost) / (target_pct + stop_pct)
floor_wr     = breakeven_wr + WIN_RATE_FLOOR_MARGIN_PTS / 100
if trailing_win_rate(25) < floor_wr:
    halt_scan("WIN_RATE_BELOW_FLOOR")
```

### 2.4 Earnings gate — three states, never two

Two-state logic fails either way: fail-closed stops all trading on an API
outage, fail-open silently loses the gate.

```python
status, days = events.days_to_results(symbol)

if status == "KNOWN" and days <= EARNINGS_BLACKOUT_SESSIONS:
    return Defer("EARNINGS_BLACKOUT", days, re_evaluate_after=results_date)
if status == "KNOWN":
    return Pass()
# status == "UNKNOWN" -> degraded path
return Pass(size_multiplier=EARNINGS_UNKNOWN_SIZE_MULT,
            flag="EARNINGS_DATE_UNKNOWN")
```

**Defer, not reject.** Queue for automatic re-evaluation the session after results
publish — post-results setups carry a real volume signature rather than an
anticipatory one.

**Source hierarchy for `days_to_results`:**

```
1. NSE/BSE board-meeting intimation      exact, filed >= 2 working days ahead
2. Same quarter last year, +/- 10 days    probable window, no API needed
3. SEBI LODR deadline from quarter end    outer bound, calendar arithmetic only
4. UNKNOWN                                degraded path above
```

Levels 2 and 3 require no external feed. Track the UNKNOWN rate weekly; above
10%, the source needs fixing.

### 2.5 Concurrency and drawdown gates

```python
if open_position_count() >= MAX_CONCURRENT_POSITIONS:
    return Reject("CONCURRENCY_CAP", open_position_count(), MAX_CONCURRENT_POSITIONS)

dd = min(calendar_month_pnl_pct(), peak_drawdown_pct())
if dd <= DRAWDOWN_HALT_PCT and market_regime() != "BEARISH":
    return Reject("DRAWDOWN_HALT", dd, DRAWDOWN_HALT_PCT)
if dd <= DRAWDOWN_HALT_PCT:          # bearish regime
    apply_size_multiplier(0.5)
elif dd <= DRAWDOWN_WARN_PCT:
    apply_size_multiplier(0.5)
```

Halt blocks **new entries only.** Open positions keep their GTTs, targets and
checkpoints. Nothing is force-closed.

---

## 3. REJECTION LOGGING — mandatory

Rejected candidates currently leave no trace. A mis-calibrated gate would be
undetectable: the stock never reaches Phase 2, never gets traded, never appears
in any table.

```sql
CREATE TABLE filter_rejections (
    id            INTEGER PRIMARY KEY,
    scan_date     DATE    NOT NULL,
    symbol        TEXT    NOT NULL,
    rule          TEXT    NOT NULL,   -- DEPTH_TOO_TIGHT | DEPTH_TOO_WIDE |
                                      -- TARGET_OUTSIDE_ZONE | EXPECTANCY_BELOW_BAR |
                                      -- EARNINGS_BLACKOUT | CONCURRENCY_CAP |
                                      -- DRAWDOWN_HALT
    trigger_value REAL,               -- the actual number that failed
    threshold     REAL,               -- what it was compared against
    stage         TEXT,               -- PRE_HAIKU | PRE_SONNET
    UNIQUE(scan_date, symbol, rule)
);
```

Weekly report: rejection count by rule. If one rule accounts for >60% of
rejections, it is the binding constraint and should be reviewed against outcomes.

---

## 4. SONNET PROMPT — gate changes

Sonnet still receives pre-computed values and **never computes a stop or a
position size.**

| Remove from prompt | Replace with |
|---|---|
| `R:R >= 2.0 required for TAKE TRADE` | `expectancy >= {bar}% required` |
| `SL depth <= 6% for TAKE TRADE` | `depth 6-10% preferred; 3-6% at raised bar` |
| `T1 >= 2.5%` | `T1 must fall in the 5-8% zone at a structural level` |
| `earnings within 3 sessions` | `earnings within 15 sessions -> already filtered` |

**Keep unchanged — these are sound:**
- `direction_contradiction == true` → mandatory SKIP
- Chase risk flags: single-day move > 5%, 5-day move > 15%
- `WAIT` verdict must specify an explicit `entry_zone: [low, high]`
- Sonnet uses the pre-computed SL anchor; it does not invent one

**Post-parse arithmetic validator:** recompute every figure Sonnet states — depth,
target %, expectancy — and reject the response on mismatch. Retry once, then fall
back to `SKIP` with `thesis_status: UNKNOWN`.

---

## 5. TELEGRAM ALERTS — `alerts/telegram_notifier.py`

### 5.1 Trigger

```python
loss_pct = (ltp - entry) / entry * 100
loss_R   = (ltp - entry) / (entry - sl_anchor)

if loss_pct <= ALERT_LOSS_PCT or loss_R <= ALERT_LOSS_R:
    if not alerted_within(symbol, ALERT_COOLDOWN_HOURS):
        send_alert(symbol)
```

**Both thresholds, because percent alone is ambiguous.** −5% on a 6% stop is
−0.83R and genuinely close to the stop. −5% on a 10% stop is −0.50R and is
routine. The R figure tells you which situation you are in.

Run on the same schedule as live price polling. One alert per position per
`ALERT_COOLDOWN_HOURS` — repeated pings on the same position across one session
manufacture urgency that the data does not support.

### 5.2 Message format

The alert must carry the context needed to decide **not** to act. A bare price
alert is a prompt to exit.

```
⚠️ UNIMECH  −5.2%  (−0.62R)

Entry ₹1,240  ·  LTP ₹1,175  ·  SL ₹1,128
Distance to SL: 4.0%  (0.38R remaining)

Since entry (day 6 of 10):
  Volume trend    declining on the pullback
  Quadrant seq    Q1,Q1,Q3,Q3   (no Q4 — no distribution)
  20-EMA          holding at ₹1,168
  MFE so far      +3.1% (day 3)
  Days to results 34

Context: NIFTY −1.8% today · smallcaps lagging

Stop is intact. This is a −0.62R excursion inside a 10-session cycle.
```

**Required fields:**

| Field | Why |
|---|---|
| Loss in **both** % and R | R is the meaningful unit |
| Distance to SL in % and R | How much room remains |
| Session N of 10 | Where in the cycle this is |
| Volume trend since entry | Distribution or ordinary pullback |
| Quadrant sequence | Q4 after an advance is the real warning |
| 20-EMA status | Structure intact or broken |
| MFE so far | What was available and given back |
| Days to results | Event risk in the remaining window |
| Index / cohort move today | Stock-specific or market-wide |

### 5.3 What the alert must NOT do

- **No verdict.** No "consider exiting", no "weakness detected", no recommendation.
- **No action buttons.** Notification only.
- **No repeats** inside the cooldown window.

**Rationale.** With a 6–10% stop, a −5% move is 50–83% of the way to the stop and
sits inside normal fluctuation — the 6–10% band won 91% of the time, and many of
those trades dipped materially before working. Every alert is a decision point,
and discretionary exits currently capture 46% of target (+4.13% realised against
+8.99% T1). An alert phrased as a warning would convert an informational signal
into the exact behaviour that costs the most money.

The alert exists so the trader is not surprised. The GTT stop is what protects
the position.

### 5.4 Log every alert

```sql
CREATE TABLE position_alerts (
    id           INTEGER PRIMARY KEY,
    trade_id     INTEGER REFERENCES trades(id),
    symbol       TEXT, alert_ts TIMESTAMP,
    loss_pct     REAL, loss_R REAL,
    ltp          REAL, sessions_held INTEGER,
    action_taken TEXT,        -- HELD | EXITED | TRIMMED, filled at close
    outcome_10d  REAL         -- forward return, backfilled
);
```

After ~25 alerts this answers the question that matters: **when you acted on an
alert, did it help?** If positions exited after an alert outperformed those held,
the alert is earning its place. If they underperformed, it is costing money and
the threshold should widen.

---

## 6. TEST FIXTURES — use real trades from the record

| # | Case | Input | Expected |
|---|---|---|---|
| T1 | Depth too tight | GLAND, depth 1.35% | `Reject(DEPTH_TOO_TIGHT)` |
| T2 | Depth too wide | V2RETAIL, depth 14.66% | `Reject(DEPTH_TOO_WIDE)` |
| T3 | Preferred band | RBLBANK, depth 6.72% | `Pass(bar=2.0)` |
| T4 | Allowed band, raised bar | SBI, depth 3.19% | `Pass(bar=3.0)` |
| T5 | Earnings blackout | CHENNPETRO, entered 23 Jul | `Defer(EARNINGS_BLACKOUT)` |
| T6 | Earnings unknown | any, events returns UNKNOWN | `Pass(size_multiplier=0.5)` |
| T7 | Concurrency | 5 positions open | `Reject(CONCURRENCY_CAP)` |
| T8 | Drawdown, bullish | dd −3.2%, NIFTY bullish | `Reject(DRAWDOWN_HALT)` |
| T9 | Drawdown, bearish | dd −3.2%, NIFTY bearish | `Pass(size_multiplier=0.5)` |
| T10 | Alert threshold | entry 1240, sl 1128, ltp 1175 | alert fires, −5.2% / −0.62R |
| T11 | Alert cooldown | second trigger within 24h | no alert |
| T12 | Validator | Sonnet returns depth 5% when actual is 8% | response rejected, one retry |

**Regression check — the whole point of this batch:** replay all 43 closed trades
through the new gates. The `TAKE TRADE` set must have a **higher win rate than
the rejected set.** Under the current rules it is 40% vs 69% — inverted. If the
new gates do not reverse that, do not deploy.

---

## 7. ACCEPTANCE CRITERIA

| # | Criterion |
|---|---|
| A1 | All 12 fixtures pass |
| A2 | Regression: `TAKE TRADE` win rate > rejected win rate on the 43-trade replay |
| A3 | No LLM call is made for any candidate rejected at the filter layer |
| A4 | Every rejection writes exactly one `filter_rejections` row |
| A5 | Earnings gate returns three distinct states; UNKNOWN does not block |
| A6 | Alert fires on both `%` and `R` conditions independently |
| A7 | Cooldown suppresses duplicate alerts within the window |
| A8 | Alert message contains all nine required context fields |
| A9 | Alert contains no verdict, recommendation or action button |
| A10 | Arithmetic validator rejects a deliberately corrupted Sonnet response |
| A11 | No threshold appears inline; all resolve from `config.py` |
| A12 | Scan pass rate is reported after one week of live scans |

**A12 matters.** These thresholds are derived from 43 trades in one window. If the
live pass rate lands near 0% or above 40%, they need recalibration — and that is
expected, not a failure.

---

## 8. BUILD ORDER

```
1. config.py additions                    no dependencies
2. filter_rejections table + logger       needed by everything below
3. depth_gate + expectancy_gate           core correction
4. concurrency_gate + drawdown_gate       portfolio state only
5. events module + earnings_gate          external dependency
6. Sonnet prompt update + validator       after gates are stable
7. Telegram alerts                        independent, can run in parallel
8. Regression replay (A2)                 gates deployment
```

Step 8 is the gate on the whole batch. If the replay does not reverse the
40%/69% inversion, the new thresholds are wrong and must be re-derived before
anything ships.
