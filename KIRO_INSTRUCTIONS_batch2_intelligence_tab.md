# KIRO IMPLEMENTATION INSTRUCTIONS — BATCH 2
# Intelligence & Strategy Analytics Tab

**Reference:** `SL_ENTRY_FRAMEWORK_v2.4`, `personal_edge.md`, Batch 1 config
**Scope:** `ui/intelligence_tab.py`, `review/position_review.py`,
`analytics/opportunity_loss.py`, `synthesis/knowledge_synthesizer.py`
**Depends on:** Batch 1 config, `sl_initial`/`sl_current`/`sl_backstop` schema,
3-way trade classification

---

## 0. WHAT CHANGED FROM THE DRAFT SPEC

| Contract | Problem in draft | Fix |
|---|---|---|
| A · Daily review | All five verdict rules are arithmetic; the LLM was asked to evaluate them. The four windows fetch MFE, MAE, trend structure and regime that **no verdict rule uses.** | Deterministic verdicts in Python; LLM answers only the judgement question |
| A · Earnings | `earnings <= 3 sessions → EXIT REQUIRED` | `<= 5 sessions → TRIM_50 + hard time-stop` per v2.4 |
| A · Calibration | Absent | Mandatory DEFAULT-TO-HOLD block with measured base rates |
| A · Inputs | `quadrant_sequence` missing | Added to Window A — the sharpest distribution signal available |
| B · Efficiency Index | Conflates filter quality with selection quality in one number | Split into three independent metrics |
| B · Window | 5 days only | 5, 10 and 20 sessions |
| B · Threshold | Fixed ±5% | Measured against each candidate's own T1, cost-adjusted |
| C · Gate | `n >= 10` only | Full six-gate check + human approval |
| C · Classification | Binary `pnl > 0` | 3-way WIN / SCRATCH / LOSS |

---

# A. DAILY OPEN-TRADES REVIEW — 20:00 IST

`review/position_review.py`

## A.1 Two layers, strictly ordered

```
LAYER 1  Python, deterministic       → resolves most positions, no LLM call
LAYER 2  LLM, judgement only          → runs on what survives Layer 1
```

**Nothing arithmetic reaches the LLM.** Every rule below is a comparison the model
could get wrong and adds nothing by evaluating.

## A.2 Layer 1 — deterministic resolution

```python
def resolve_deterministic(pos):
    # exits - no LLM call, no discussion
    if pos.ltp <= pos.sl_current:
        return Verdict("EXIT", "SL_BREACHED", source="RULE")
    if pos.ltp <= pos.sl_backstop:
        return Verdict("EXIT", "BACKSTOP_BREACHED", source="RULE")
    if pos.ltp >= pos.t2:
        return Verdict("EXIT_OR_TRAIL", "T2_MET", source="RULE")

    # protection integrity - blocks review until resolved
    if pos.gtt_status in ("MISSING", "STALE_LEVEL"):
        raise_alert("GTT_INTEGRITY", pos.symbol)
        return Verdict("BLOCKED", "GTT_INTEGRITY", source="RULE")

    # event risk - TRIM, not EXIT
    if pos.days_to_results is not None and \
       pos.days_to_results <= EARNINGS_REVIEW_TRIM_SESSIONS:
        return Verdict("TRIM_50", "EARNINGS_PROXIMITY", source="RULE",
                       force_time_stop=pos.results_date - 1)

    # T1 met - mechanical action, then LLM decides hold-to-T2
    if pos.ltp >= pos.t1:
        trail_sl_to_breakeven(pos)
        return NeedsJudgement(pos, question="HOLD_FOR_T2")

    # session-5 checkpoint (v2.4 Rule 7)
    if pos.sessions_held == 5:
        return NeedsJudgement(pos, question="CHECKPOINT")

    if pos.sessions_held >= 10 and pos.unrealised_R < 1.0:
        return Verdict("EXIT", "TIME_STOP", source="RULE")

    return NeedsJudgement(pos, question="ROUTINE")
```

**`EXIT REQUIRED` on earnings is removed.** Dumping a working position over a
date that may already be priced in is not supported by the record — the three
earnings losses were all *entries* into the window, not holds through it.

**Backstop check uses `sl_backstop`, not a recomputed value.** That column is the
price actually resting in the market.

## A.3 Layer 2 — LLM, judgement only

Single question: **is the thesis intact, weakening, or broken?**

### Data contract — every field must be used by the prompt

**Window A — since entry**
```
days_held, sessions_held, unrealised_pct, unrealised_R
dist_to_sl_current_pct, dist_to_sl_current_R
dist_to_sl_backstop_pct
mfe_pct, mfe_R, mfe_session, give_back_pct
mae_pct, mae_R
quadrant_sequence            # ordered list e.g. ["Q1","Q1","Q3","Q4"]
q4_bars_since_entry          # distribution warning count
volume_trend_since_entry     # slope of 5d VMA over the hold
ema_alignment_at_entry, ema_alignment_now, alignment_changed
rsi_spnp_regime_at_entry, rsi_spnp_regime_now, regime_flipped
```

`quadrant_sequence` is the highest-value field. A single bar's quadrant says
little; the ordered sequence is the distribution narrative. Q1→Q1→Q3→Q4 after an
advance is the signature this methodology exists to catch.

**Window B — 90-day structure**
```
trend_structure              # HIGHER_HIGHS | LOWER_HIGHS | RANGING
higher_lows_intact           bool
range_position_pct           # 0-100 within the 90d range
dist_from_90d_high_pct
nearest_swing_high, nearest_swing_low
volume_profile               # rising | flat | declining vs 20d VMA
atr_14, atr_pct
```

**Window C — weekly regime**
```
weekly_regime, weekly_ema_alignment
position_in_weekly_trend     # EARLY | MID | EXTENDED
major_resistance[], major_support[]
```

**No-lookahead rule:** weekly values reflect the last *fully completed* weekly
bar. Shift the weekly series by one before forward-filling onto the daily index.
Mandatory unit test.

**Window D — context and protection**
```
days_to_results
gtt_status, sl_current, sl_backstop
ctx_nifty50_regime, ctx_cohort_leader, ctx_sector_regime
open_position_count, sector_concentration_pct
sessions_held_vs_median      # median win hold = 13 sessions
```

### Calibration block — verbatim, non-negotiable

```
TRADER BASELINE (43 closed trades, 3-way classification):
- Win rate on decisive trades: 67.6%  (WIN 25 / LOSS 12 / SCRATCH 3)
- Average realised R: +0.23
- Discretionary exits captured 46% of target (+4.13% vs T1 +8.99%)
- Holds >25 sessions: n=10, WR 70%, +Rs 36,296
- Holds 11-25 sessions: n=15, WR 67%, -Rs 2,760   <- give-back window

DEFAULT VERDICT IS HOLD.

Recommend EXIT only when structure is BROKEN:
  - lower low on expanding volume
  - Q4 bar following an advance
  - price closes below 50-EMA after holding above it
  - RSI-SPNP regime flip against the position
  - volume dries up at resistance after a Q1 advance

NOT exit conditions:
  - consolidation or a flat week
  - normal pullback to a rising EMA
  - unrealised profit that feels sufficient
  - time elapsed without a structural break
```

**Why this exists.** A model asked "should I exit?" always finds a reason.
Without an explicit prior the module automates the behaviour that produces the
46% capture rate.

### Output schema

```json
{
  "symbol": "UNIMECH",
  "verdict": "HOLD | TRIM_50 | EXIT | ADD",
  "conviction": 7,
  "thesis_status": "INTACT | WEAKENING | BROKEN",
  "evidence": {
    "structure": "...",
    "volume": "...",
    "quadrant_read": "Q1,Q1,Q3,Q3 - advance then rest, no Q4",
    "momentum": "..."
  },
  "revised_sl_current": 1180.0,
  "sl_reasoning": "...",
  "target_status": "T1 valid at 1280 | T1 unreachable, revise to 1240",
  "risk_flags": ["EARNINGS_IN_12_SESSIONS"],
  "reasoning": "2-3 paragraphs"
}
```

**Post-parse arithmetic validator:** recompute every stated figure against the
input data; reject on mismatch, retry once, then fall back to `HOLD` with
`thesis_status: UNKNOWN`.

## A.4 Acceptance criteria

| # | Criterion |
|---|---|
| A-1 | No LLM call for any position resolved in Layer 1 |
| A-2 | Every Window A/B/C/D field appears in the prompt |
| A-3 | Weekly no-lookahead test passes |
| A-4 | **Replay 20 historical positions: EXIT rate ≤ 30%.** Higher means the calibration block is not holding. |
| A-5 | Arithmetic validator rejects a corrupted response |
| A-6 | Two identical runs produce identical verdicts |
| A-7 | Earnings within 5 sessions → `TRIM_50`, never `EXIT` |
| A-8 | Backstop breach uses `sl_backstop`, not a recomputed value |

---

# B. WEEKLY DIAGNOSTICS — FRIDAY 20:00 IST

`analytics/opportunity_loss.py`

## B.1 The Efficiency Index is withdrawn

```
Efficiency = Saved / (Saved + Missed) x 100
```

"Saved" measures candidates **the filter rejected**. "Missed" measures candidates
**that passed and were not taken**. These are different decision layers — scanner
quality versus trader selection — and averaging them lets a weak scanner be
masked by good picking, or the reverse. The index also excludes trades actually
taken, so it can read well while P&L is negative.

**Three independent metrics instead. Each has its own fix if it reads badly.**

## B.2 Metric 1 — Filter precision

Of candidates the filter rejected, what share subsequently fell?

```
Source:  filter_rejections
Window:  5 / 10 / 20 sessions
Measure: forward return vs the rejection rule that fired
```

Reported per rule:

```
DEPTH_TOO_TIGHT       n=34  median +1.2%   <- rejecting winners?
EXPECTANCY_BELOW_BAR  n=71  median -2.8%   <- working
EARNINGS_BLACKOUT     n=12  median -4.1%   <- working
```

**A rule whose rejects consistently rise is mis-calibrated.** This is the only
way to detect it — a rejected stock never reaches Phase 2, never gets traded, and
appears nowhere else.

## B.3 Metric 2 — Selection delta

Of signals that passed to `TAKE TRADE`, did the ones taken beat the ones skipped?

```
taken:      actual realised R
not taken:  synthetic R (path-dependent simulation, cost-adjusted)
```

If skipped signals outperform taken ones, discretionary selection on top of a
working scanner is subtracting value.

## B.4 Metric 3 — Execution delta

On trades actually taken: synthetic outcome versus real outcome, same signal.

```
synthetic: entry at planned_entry, exit at sl_initial or t1, whichever first
actual:    realised P&L
delta:     the price of execution
```

Baseline to beat: planned R:R 1.16 against realised 0.82 across 43 trades.

## B.5 Measurement rules — all three metrics

**Path-dependent, never close-to-close.**
```
1. gap check first: if open breaches the level, fill at open
2. same-bar SL and T1 conflict -> resolve with 15-minute candles;
   fall back to SL-first only when intraday is unavailable, and flag the row
3. costs applied: REGULATORY_COST_PCT + slippage for the liquidity tier
```

**Measure against the candidate's own T1, not a fixed ±5%.** A +5% move is not a
"missed rally" — it is a hit target. With the target ceiling removed, T1 varies
per candidate and the threshold must follow it.

**Windows 5, 10 and 20 sessions.** A 5-day window catches the midpoint of an
8–10 session cycle and systematically understates both rallies and drops.

**Contamination flag.** Mark candidates whose move was driven by a gap, a
scheduled event, or a market-wide move. Report clean and contaminated separately
— a week that looks excellent because three names had unexpected news is not
scanner skill, and a pattern extracted from it is false.

## B.6 Acceptance criteria

| # | Criterion |
|---|---|
| B-1 | Three metrics reported separately; no composite index |
| B-2 | Gap fills at open, verified on a known gap-down |
| B-3 | Same-bar conflicts resolved intraday; fallback flagged |
| B-4 | Costs applied — synthetic net < synthetic gross on every closed simulation |
| B-5 | Thresholds derived from each candidate's T1, not a constant |
| B-6 | Contaminated observations reported separately, never silently dropped |
| B-7 | **Replay validation:** synthetic outcomes reproduce actual outcomes on 20 cleanly-executed historical trades within 20% |

B-7 gates the module. An unvalidated simulator produces confident, well-formatted,
wrong conclusions.

---

# C. KNOWLEDGE SYNTHESIS

`synthesis/knowledge_synthesizer.py`

## C.1 The gate — all six, not `n >= 10`

```python
def qualifies(bucket):
    return (bucket.weighted_n        >= KB_MIN_WEIGHTED_N      # 25
        and bucket.distinct_weeks    >= KB_MIN_WEEKS           # 4
        and bucket.contamination     <  KB_MAX_CONTAMINATION   # 0.30
        and bucket.effect_pts        >= KB_MIN_EFFECT_PTS      # 10
        and bucket.distinct_regimes  >= KB_MIN_REGIMES         # 2
        and bucket.direction_stable)                           # no sign flips
```

`n >= 10` alone admits ten trades clustered in one good week — precisely the
noise-amplification loop evidence tiering was built to prevent. The persistence
gate (≥4 distinct weeks) is the one doing most of the work.

**Section A promotion additionally requires** `raw_T1_count >= 10` **and**
direction agreement between T1 and T3. A Section A rule rejects live setups;
promoting one on simulated evidence lets modelled costs and assumed fills block
real trades.

## C.2 The `INSUFFICIENT_DATA` guard — runs before the LLM

```python
def emit_bucket_stat(name, observations):
    wn = weighted_n(observations)          # T1 1.00, T2 0.40, T3 0.15
    if wn < KB_MIN_WEIGHTED_N:
        return (f"INSUFFICIENT_DATA (weighted_n={wn:.1f}, "
                f"raw_n={len(observations)}, T1={count_tier(observations,'T1')})")
    return compute_stats(observations)
```

**Never a percentage below threshold.** Not "roughly 70%", not "trending
positive" — the string and the counts, nothing else. Six of seven current buckets
sit below the threshold, so this guard governs almost all output.

## C.3 Three-way classification — replaces binary `pnl > 0`

```python
def classify(trade):
    if trade.net_pnl > 0:                    return "WIN"
    if trade.realised_R >= -0.5:             return "SCRATCH"
    return "LOSS"
```

`net_pnl` is after brokerage, STT and all charges.

**Report all three counts plus average realised R.** A rising scratch rate is
otherwise invisible while it silently depresses win rate.

**Why this matters beyond accuracy.** v2.4 Rule 7 trails stops to breakeven at
+1R, which manufactures scratch exits. Counted as losses they depress measured
win rate, and win rate feeds the halt condition:

```
10% scratch rate, 70% WR on decisive -> measured 63%
20% scratch rate                     -> measured 56%   <- below floor
30% scratch rate                     -> measured 49%   <- below floor
```

A rule protecting capital would trigger a rule that stops it being used.

**Therefore: halt on realised expectancy over 25 trades, not on win rate.**
Expectancy handles scratches naturally — a −0.1R exit contributes −0.1R, not a
full loss. Win rate stays a diagnostic.

Current baseline on the record: **WIN 25 / LOSS 12 / SCRATCH 3 / UNKNOWN 3**,
decisive win rate **67.6%**, average realised R **+0.23**, scratch rate 7.0%.

The 3 UNKNOWN rows are pre-`sl_initial` trades where breakeven moves overwrote
the stop. Exclude via `data_quality = 'DEGRADED'`, not by NULL-checking.

## C.4 Human approval — no unattended writes

```
PROPOSED KB ADDITION - requires approval
  Target:        Section C (tracked signal)
  Dimension:     sl_distance_band = 6-10%
  Weighted n:    26.4   [T1: 8 x 1.00 | T2: 12 x 0.40 | T3: 90 x 0.15]
  Raw T1 count:  8      -> below 10, Section A BLOCKED
  Persistence:   6 weeks
  Regimes:       BULLISH (n=22), FLAT (n=9)
  Contamination: 19%
  Effect:        synth hit 74% vs baseline 58%  (+16 pts)
  Classification: WIN 19 / SCRATCH 3 / LOSS 9
  Caveat:        T3 weights provisional; SLIPPAGE_SOURCE = ASSUMED
  Source:        cohort_outcomes.groupby('sl_distance_band')
  [ APPROVE ]  [ REJECT ]  [ DEFER ]
```

The `Raw T1 count → Section A BLOCKED` line makes the tier rule visible at the
point of decision rather than buried in config.

## C.5 Evidence stage on every rule

```
OBSERVED      one window, any n        -> provisional, never a hard gate
CANDIDATE     >=2 independent windows  -> Section C
VALIDATED     >=4 windows, >=2 regimes -> Section A
CONTRADICTED  sign flips               -> demote immediately, log the reversal
```

**Display the stage in the UI.** Every rule currently in `personal_edge.md` is
`OBSERVED` — one 43-trade window in one regime. The depth band shown in the tab
is an *input* to the scanner, not an output of synthesis; label it
`OBSERVED (n=11, 1 window)` so it is never read as validated.

## C.6 Acceptance criteria

| # | Criterion |
|---|---|
| C-1 | All six gates evaluated; failing any one blocks the proposal |
| C-2 | A bucket with weighted_n < 25 emits `INSUFFICIENT_DATA` — never a rate |
| C-3 | weighted_n 40 with raw T1 = 4 → offered for Section C, **refused** for Section A |
| C-4 | 3-way classification applied; WIN/SCRATCH/LOSS counts and avg realised R all reported |
| C-5 | `SUDDEN_CALIBRATED = False` → all proposals refused |
| C-6 | No write to `personal_edge.md` without recorded approval |
| C-7 | Evidence stage displayed on every rule in the UI |
| C-8 | DEGRADED rows excluded by flag, not by NULL check |

---

# BUILD ORDER

```
1. sl_initial / sl_current / sl_backstop schema        blocking
2. 3-way classification helper                          used by A, B, C
3. A Layer 1 deterministic                              no LLM, highest value
4. A Layer 2 LLM + calibration + validator              gated on A-4
5. C INSUFFICIENT_DATA guard + six-gate check           small, high leverage
6. B path simulator + cost model                        gated on B-7
7. B three metrics                                      after simulator validates
8. C approval UI + stage display
```

Steps 1–3 and 5 need no LLM and no simulator. They deliver the deterministic
exits, the earnings trim, the GTT integrity check and the noise guard — which is
where the measurable money is.
