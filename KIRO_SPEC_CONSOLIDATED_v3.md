# CHARTLINK — POST-TRADE INTELLIGENCE LAYER
# CONSOLIDATED KIRO BUILD SPECIFICATION

**Version:** 3.4 — supersedes v3.3 (§2.4.3–2.4.5, §2.2 schema, §3.3, decision log).
**Date:** 2026-08-16
**Depends on:** Kite Connect (auth + historical API), `indicators/`,
`journal/journal_db.py`, `scanner/` output, `scanner/rag_retriever.py`, Streamlit UI
**Blocks on:** journal schema fix (§0.2)

> **Restructure note — v3.0 vs v2.0.**
> v2.0 had two modules writing to `personal_edge.md` under different evidentiary
> standards, and no way to express that a simulated observation is weaker than a
> real fill. v3.0 fixes both:
> - **Knowledge writing consolidated into one module (M3).** Single gate, single
>   approval queue, single writer.
> - **Evidence tiering introduced (§3.2).** Closed trades, scored reviews and
>   cohort synthetics carry different weights, and hard rules now require
>   real-trade corroboration.
> - **M1 kept separate** from cohort measurement. Rationale in §0.5.
> - Cohort analysis renumbered M3 → M2; knowledge synthesis is now M3.

---

## 0. OVERVIEW

### 0.1 Pipeline

```
        COLLECT              MEASURE                 SYNTHESISE
   ┌──────────────┐    ┌──────────────────┐    ┌──────────────────┐
   │ M1  Position │───▶│                  │    │                  │
   │     Review   │    │  M2  Signal      │───▶│  M3  Knowledge   │
   │  (decisions) │    │      Cohort      │    │      Synthesis   │
   └──────────────┘    │   (measurement)  │    │  (single writer) │
          │            └──────────────────┘    └──────────────────┘
          │                     ▲                        │
          └─────── scored ──────┘                        ▼
                   reviews                       personal_edge.md
                                                         │
                                                         ▼
                                                  daily scanner
```

| Module | Scope | Volume | Answers |
|---|---|---|---|
| **M1** Position Review | 5 open positions | ~5/week | Hold or exit this position? |
| **M2** Signal Cohort | All weekly recommendations, taken **and not taken** | ~200/month | Does the scanner work? What does my execution cost? |
| **M3** Knowledge Synthesis | All three evidence tiers | 1 run/week | What has been proven well enough to write down? |

### 0.2 Prerequisite — journal integrity (BLOCKING)

| Defect | Fix |
|---|---|
| `outcome` typed by hand — 4 `SL_HIT` rows are profitable | Derive from `exit_price` vs `sl`/`t1`/`t2` |
| `sl` overwritten on breakeven moves (3 rows) | Add `sl_current`; `sl` immutable after entry |
| Duplicate rows (MOTHERSON, RBLBANK, UJJIVANSFB) | Unique constraint on `symbol + entry_date` |
| `haiku_score`, `sonnet_score` blank on 43/43 | Populate at trade creation from originating scan |
| `planned_entry` / `actual_entry` absent | Add both — required for slippage measurement (§2.2.2) |
| No record of *why* a trade was taken | Add trigger flags + context capture (§0.2.1) |

Without these there is no link between prediction and outcome, no way to derive
slippage from own fills, and no way to condition any rule on why the trade was
entered.

### 0.2.1 Decision capture — trigger and context

Two independent layers. Keep them separate: triggers say why *this stock*,
context says whether it was a good time to buy *anything*.

**Layer 1 — Setup triggers · manual, 5 booleans, entered at trade creation**

```sql
trig_volume_character  INTEGER DEFAULT 0   -- volume behind the move
trig_pattern_break     INTEGER DEFAULT 0   -- breaking a chart pattern
trig_level_break       INTEGER DEFAULT 0   -- support / resistance break
trig_consolidation     INTEGER DEFAULT 0   -- exit from a range
trig_news              INTEGER DEFAULT 0   -- news-driven
```

Checkboxes, not free text. Free text produces 43 unique strings and no analysis;
booleans produce buckets that can reach n≥25. Two seconds at entry.

**Layer 2 — Market context · auto-derived from Kite, one manual field**

```sql
ctx_nifty50_regime      TEXT      -- BULLISH | BEARISH | FLAT
ctx_midcap_regime       TEXT
ctx_smallcap_regime     TEXT
ctx_cohort_leader       TEXT      -- LARGE | MID | SMALL - strongest cohort
ctx_sector_regime       TEXT
ctx_vix                 REAL
ctx_analyst_reco        INTEGER DEFAULT 0   -- MANUAL
```

`ctx_cohort_leader` is the highest-value context field for this book. Median
ticket is ₹77k and positions skew mid/small cap (INDSWFTLAB, HIRECT, RICOAUTO,
V2RETAIL, UJJIVAN); those behave very differently depending on whether smallcaps
lead or lag Nifty, which a Nifty-only regime cannot show. Feeds from the existing
Market Mood module.

`ctx_analyst_reco` is isolated from `trig_news` deliberately. An analyst upgrade
produces a volume spike that resembles accumulation and is not — a specific way
for a volume-character trigger to be fooled. Tagging it separately makes that
testable. Decision log #30.

**Analysis discipline — mandatory.** 5 triggers × 7 context fields is a large
combination space; at 43 trades that is roughly one observation per cell.

```
Analyse ONE dimension at a time.
Combinations only once a single dimension reaches n>=25 across >=2 windows.
```

The cohort module (M2) carries the same context fields on every signal, so
conditional patterns reach usable sample sizes there in a quarter rather than in
years.

### 0.3 Provenance convention

Every threshold carries a tag. **`UNVERIFIED` values are not evidence-backed**,
and several carry interlocks blocking downstream output until replaced.

| Tag | Meaning |
|---|---|
| `PRINCIPLE` | Standard practice; not derived from this book |
| `COMPUTABLE` | Exact, verifiable against an external source |
| `MEASURED` | Derived from own trade data |
| `UNVERIFIED` | Assumption pending evidence |

### 0.4 The pandas / LLM boundary — all modules

| Layer | Responsibility |
|---|---|
| **pandas** | Every count, rate, mean, expectancy, R value, bucket split, simulation |
| **LLM** | Receives computed numbers. Interprets, drafts rule text, recommends. |
| **LLM never** | Computes a figure, sees raw trade rows, writes a percentage |

Precedent: a prior few-shot example contained arithmetically impossible depth and
R:R values. Decision log #1.

### 0.5 Why M1 is not merged into M2

Both concern weekly analysis of the same universe, but they differ operationally
in ways that make merging a coupling defect:

| | M1 | M2 |
|---|---|---|
| Time direction | Forward — what do I do now? | Backward — what happened? |
| Output | An action on live money | A statistic |
| Determinism | LLM judgement | Fully deterministic |
| Cadence | Weekly **+ daily event check** | Weekly only |

Merged, a failed OHLCV backfill or a cohort-scoring bug blocks position
management. The stop-breach and earnings checks must not sit downstream of a
statistics job. Decision log #21.

### 0.6 Shared services — extract, do not duplicate

| Service | Used by | Purpose |
|---|---|---|
| `market_data/path_builder.py` | M1, M2 | Walk price forward from a date; compute MFE, MAE, path shape |
| `scoring/forward_scorer.py` | M1, M2 | Backfill returns at N sessions against any keyed table |
| `market_data/intraday_resolver.py` | M2 | 15-min resolution of same-bar SL/T1 conflicts |

`position_reviews.ret_plus_5/10` and `cohort_outcomes.ret_5/10/20` are the same
operation on different keys. One implementation.

---

# M1 — WEEKLY POSITION REVIEW

## 1.1 Triggers

| Trigger | Schedule | Scope |
|---|---|---|
| Weekly review | Sunday 18:00 IST | All open positions, full pipeline |
| Daily event check | Weekdays 16:00 IST | Deterministic §1.4 only — no LLM |
| Manual | UI button | Single position |

**Rationale:** weekly matches the positional horizon. Event risk does not — a
Tuesday results announcement is missed entirely by a Sunday-only cadence, which
is precisely how RAMCOSYS, CHENNPETRO and MANKIND were lost. Decision log #3.

---

## 1.2 Data contract

Assembled in `review/data_builder.py`. **All values computed in pandas. The LLM
receives numbers; it never calculates one.** Decision log #1.

### Window A — since entry

```
entry_price, entry_date, days_held, sessions_held
ltp, unrealised_pct, unrealised_R
dist_to_sl_pct, dist_to_sl_R
dist_to_t1_pct, dist_to_t2_pct
mfe_pct, mfe_R, mfe_date          # peak favourable excursion
give_back_pct                      # mfe_pct - unrealised_pct
mae_pct, mae_R
ema_alignment_at_entry, ema_alignment_now, alignment_changed  bool
rsi_spnp_regime_at_entry, rsi_spnp_regime_now, regime_flipped bool
volume_trend_since_entry           # slope of 5d VMA over holding period
quadrant_sequence                  # ordered list, e.g. ["Q1","Q1","Q3","Q4"]
q4_bars_since_entry                # int - distribution warning count
```

`quadrant_sequence` is the highest-value field in the payload. A single bar's
quadrant says little; the ordered sequence is the distribution narrative.
Q1→Q1→Q3→Q4 after a run is the signature the methodology exists to catch.

### Window B — 90 calendar days

```
trend_structure                    # HIGHER_HIGHS | LOWER_HIGHS | RANGING
higher_lows_intact                 bool
range_position_pct                 # 0-100, where LTP sits in 90d range
swing_high_above, swing_low_below  # nearest untested S/R
volume_profile                     # rising | flat | declining vs 20d VMA
distance_from_90d_high_pct
atr_14, atr_pct_of_price
```

### Window C — weekly bars, 2 years

```
weekly_regime                      # from RSI-SPNP on weekly resample
weekly_ema_alignment
major_resistance[], major_support[]   # up to 3 each
position_in_weekly_trend           # EARLY | MID | EXTENDED
```

**No-lookahead rule (inherited from RSI-SPNP spec §4):** weekly values on any
given day reflect the last *fully completed* weekly bar. Shift the weekly series
by one bar before forward-filling onto the daily index. Mandatory unit test.

### Window D — context

```
days_to_results                    # from events module; null if unavailable
nifty_regime, sector_regime
open_position_count, sector_concentration_pct
gtt_status                         # ACTIVE | MISSING | STALE_LEVEL
days_held_vs_median                # median win hold = 13 sessions
```

---

## 1.3 Indicator payload

Reuse `indicators/` unchanged. Emit both value and state:

| Indicator | Emit |
|---|---|
| EMA 9/20/50/200 | values, alignment state, nearest EMA acting as support |
| RSI (Wilder 14) | value, RSI-SPNP fast MA (2.618), regime, flip date if any |
| MACD | histogram value, direction, crossover date if within window |
| OBV | value, vs OBV-MA, divergence flag vs price |
| ATR 14 | value, and `atr_multiple_to_sl` |
| VMA 20 | current volume ratio, 5-session mean ratio |

NaN/inf sanitisation before serialisation. Non-negotiable.

---

## 1.4 Hard overrides — run BEFORE the LLM

Deterministic. These positions are resolved in code and the LLM is not consulted.

```python
if ltp <= sl_current:
    return Verdict(EXIT, reason="SL_BREACHED", source="RULE")

if days_to_results is not None and days_to_results <= REVIEW_EARNINGS_TRIM_SESSIONS:
    return Verdict(TRIM_50, reason="EARNINGS_PROXIMITY", source="RULE",
                   force_time_stop=results_date - 1)

if gtt_status in ("MISSING", "STALE_LEVEL"):
    raise_alert("GTT_INTEGRITY", symbol)   # blocks review until resolved
```

**Rationale:** these three account for the largest identified losses.
Earnings-window entries cost ₹29,371 (32% of gross loss); unexecuted stops cost
~₹22,000. Neither is a judgement call. Decision log #2.

> **`REVIEW_EARNINGS_TRIM_SESSIONS = 5` is `UNVERIFIED`.** The earlier draft used
> 3, which is too tight against the evidence: of the three earnings losses, holds
> were 1 session (CHENNPETRO), 4 (MANKIND) and 7 (RAMCOSYS). A 3-session window
> catches only the first and misses ₹19,720 of the other two.
>
> Note this is a **different control** from the entry gate. The entry gate
> (`personal_edge.md` A3, 15 sessions) prevents the exposure and is the primary
> defence — 15 is chosen to exceed the 13-session median win hold. The review
> trim is a safety net for positions already open when a results date is first
> published or revised. Two decisions, two thresholds. Decision log #11.
>
> Derive the real value once `days_to_results` is populated on cohort rows
> (M2 §2.1.1): plot adverse move magnitude against days-to-results and set the
> threshold where the distribution turns. Until then it is judgement.

---

## 1.5 LLM call

**Model:** strongest reasoning model available (DeepSeek V4 Pro / GLM-5.2 /
Claude Sonnet). ~5 calls per week — cost is immaterial, quality is not.
Do **not** route this to Groq; that tier is for Phase 1 volume only.

**Settings:** `temperature=0`, `max_tokens=3000`.
If routing via OpenRouter, **pin the provider explicitly** — provider routing
varies quantization and breaks determinism at temperature=0. Decision log #7.

### Prompt structure

```
[STATIC — cache_control: ephemeral]
  - VSA / Wyckoff exit principles from RAG (top 3 chunks)
  - Quadrant framework: Q1-Q4 definitions and meaning
  - Output schema definition
  - CALIBRATION BLOCK (below)

[DYNAMIC]
  - Position data contract (§1.2)
  - Indicator payload (§1.3)
  - personal_edge.md Section A + C
```

### Calibration block — verbatim

```
TRADER BASELINE (derived from 43 closed trades, own book):
- Historical discretionary exits captured 46% of target
  (mean realised +4.13% vs mean T1 +8.99%)
- Holds >25 sessions:   n=10, WR 70%, +Rs 36,296
- Holds 11-25 sessions: n=15, WR 67%, -Rs 2,760   <- give-back window
- Overall WR 65%, expectancy +0.20R

DEFAULT VERDICT IS HOLD.

Recommend EXIT only when structure is BROKEN. Qualifying conditions:
  - Lower low on expanding volume
  - Q4 bar (wide spread, small move) following an advance
  - EMA alignment lost (price closes below 50-EMA after holding above)
  - RSI-SPNP regime flip against the position
  - Volume dries up at resistance after a Q1 advance

The following are NOT exit conditions:
  - Consolidation or a flat week
  - Normal pullback to a rising EMA
  - Unrealised profit that feels "good enough"
  - Time elapsed without a hard structural break
```

**Why this exists:** a model asked "should I exit?" always finds a reason,
because reasons always exist. Without an explicit prior the module automates the
exact behaviour that produced the 46% capture rate. Decision log #4.

---

## 1.6 Output schema

Strict JSON. Validate every field; retry once on malformation; on second failure
log and fall back to `HOLD` with `thesis_status: UNKNOWN`.

```json
{
  "symbol": "UNIMECH",
  "verdict": "HOLD | TRIM_50 | EXIT | ADD",
  "conviction": 7,
  "thesis_status": "INTACT | WEAKENING | BROKEN",
  "evidence": {
    "structure": "Higher lows intact since entry; 20-EMA held on three tests",
    "volume": "Declining on pullbacks, expanding on advances - no distribution",
    "vsa_quadrant": "Q3 last 3 bars - consolidation, no Q4 since entry",
    "momentum": "RSI-SPNP bullish, no flip since entry",
    "structure_since_entry": "Q1,Q1,Q3,Q3 - advance then rest"
  },
  "revised_sl": 1180.0,
  "sl_reasoning": "Trail below 20-EMA and last swing low; locks +0.8R",
  "target_status": "T1 valid at 1280 | T1 unreachable, revise to 1240",
  "risk_flags": ["EARNINGS_IN_12_SESSIONS"],
  "reasoning": "2-3 paragraphs"
}
```

**Arithmetic validator (post-parse, deterministic):** recompute every figure the
model states and reject the response on mismatch. Precedent: a prior few-shot
example contained arithmetically impossible depth and R:R values. Decision log #5.

---

## 1.7 Persistence

```sql
CREATE TABLE position_reviews (
    id                INTEGER PRIMARY KEY,
    trade_id          INTEGER NOT NULL REFERENCES trades(id),
    symbol            TEXT NOT NULL,
    review_date       DATE NOT NULL,
    price_at_review   REAL NOT NULL,
    days_held         INTEGER,
    verdict           TEXT NOT NULL,
    verdict_source    TEXT NOT NULL,        -- RULE | LLM
    conviction        INTEGER,
    thesis_status     TEXT,
    evidence_json     TEXT,
    revised_sl        REAL,
    risk_flags        TEXT,
    model_id          TEXT NOT NULL,
    -- forward scoring, filled by scheduled job
    price_plus_5      REAL,
    price_plus_10     REAL,
    ret_plus_5_pct    REAL,
    ret_plus_10_pct   REAL,
    verdict_correct   INTEGER,              -- see 1.8

    -- opportunity cost (see 1.8b) - filled when the position finally closes
    mfe_after_review_pct  REAL,             -- peak between review and exit
    mfe_after_exit_pct    REAL,             -- peak in 20 sessions after exit
    capture_ratio         REAL,             -- realised move / MFE available
    exit_triggers         TEXT              -- trigger flags recorded at exit
    UNIQUE(trade_id, review_date)
);
```

## 1.8 Forward scoring

Job runs daily, backfills reviews aged 5 and 10 sessions.

```
EXIT   correct if ret_plus_10 < 0
HOLD   correct if ret_plus_10 > 0
TRIM   correct if |ret_plus_10| < 3%   (chop - trimming was right)
ADD    correct if ret_plus_10 > 3%
```

This is the module's own scoreboard. Without it, "is the review any good?" is
unanswerable — the same blind spot that left `haiku_score` empty on 43 trades.

## 1.8b Opportunity-cost measurement

Early exits are the trader's own call from live market reads and are **not**
blocked. The module's job is to price them.

| Field | Computation |
|---|---|
| `mfe_after_review_pct` | Peak favourable excursion between review date and exit |
| `mfe_after_exit_pct` | Peak in the 20 sessions after exit |
| `capture_ratio` | realised move ÷ MFE available |
| `exit_triggers` | Trigger flags (§0.2.1) recorded at exit, not entry |

Weekly aggregate: `1 − capture_ratio` in rupees, grouped by `exit_triggers`.

```
Exits tagged "market falling":  n=4,  captured 95%,  cost Rs 900
Exits tagged "looked weak":     n=8,  captured 43%,  cost Rs 31,000
```

**This is the answer to "how could I have avoided it."** Not a rule forbidding
discretionary exits — evidence separating skilled live reads from expensive ones.
At present they are indistinguishable and are treated identically.

Baseline: 12 winning manual exits captured **46%** of target (+4.13% realised vs
+8.99% T1). `notes` is empty on 43/43 trades, so no attribution is currently
possible.

## 1.10 Knowledge eligibility — what M1 may and may not export

M1 measures two different things. Only one generalises.

| May reach the knowledge base (T2 evidence, weight 0.40) | Stays a journal KPI, never a rule |
|---|---|
| Which evidence signals preceded genuine breakdowns | `capture_ratio` |
| Which pattern families hit `BROKEN` within 10 sessions | Manual-exit-before-T1 count |
| Median sessions from `WEAKENING` to loss | Rupee opportunity cost |
| Accuracy of each `thesis_status` value at +10 sessions | Exit-trigger cost breakdown |

**The test:** does the trader's own exit decision form part of the measurement?
If yes, it measures behaviour, not market structure.

**Explicitly excluded — hold-period rules derived from closed trades.** Holds are
entangled with exit behaviour: winners were held longer *because* they were
winning and losers were cut earlier. "Held >25 days performed best" is
survivorship. The uncontaminated version of that question lives in M2's
synthetics (§3.3). Decision log #32.

Tracking behavioural metrics changes behaviour. Encoding them as scanner rules
teaches the scanner the trader's habits as if they were market structure.

## 1.9 Shadow mode — first 30 days

```
REVIEW_SHADOW_MODE = True   # default at launch
```

While true: reviews are computed, logged and displayed, but **no action is taken
unless `verdict == EXIT and conviction >= 8`**. GTT orders remain the primary
exit mechanism. Disable only after §4 acceptance criteria are met.

**Rationale:** an untested recommendation engine acting on the book reintroduces
discretionary exits with an authoritative voice attached. Shadow mode gives the
comparison without the exposure. Decision log #6.

---

# M2 — SIGNAL COHORT MEASUREMENT

## 2.0 Scope

### 2.0.1 What this is

A standalone weekly engine that reads the week's scanner recommendations, tracks
what the recommended stocks actually did, and proposes knowledge-base updates.

**Read-only.** It does not alter Phase 1 or Phase 2 behaviour, thresholds, or
prompts. Its output is analysis and proposed knowledge — never a live scanner change.

### 2.0.2 Cohort

| Included | Excluded |
|---|---|
| Phase 2 `TAKE TRADE` | Phase 1 `AVOID` |
| Phase 2 `WAIT` | Phase 1 verdicts not promoted to Phase 2 |

Both taken and not-taken signals are tracked. **Not-taken signals are the more
valuable half** — they contain no human execution, so they measure scanner
quality in isolation.

### 2.0.3 Three functions

1. **Cohort attribution** — did the week's recommendations behave as predicted?
2. **Behaviour pattern extraction** — recurring post-recommendation shapes
3. **Sudden-move detection** — isolate exogenous moves from structural ones

Function 3 gates functions 1 and 2. See §3.

---

## 2.1 Cohort capture

### 2.1.1 Schema

```sql
CREATE TABLE signal_cohort (
    id              INTEGER PRIMARY KEY,
    scan_date       DATE NOT NULL,
    week_id         TEXT NOT NULL,          -- ISO week, e.g. '2026-W33'
    symbol          TEXT NOT NULL,
    verdict         TEXT NOT NULL,          -- TAKE_TRADE | WAIT
    sonnet_score    INTEGER,
    haiku_score     INTEGER,
    conviction      INTEGER,
    pattern_family  TEXT,
    sector          TEXT,

    -- proposed levels as issued
    prop_entry REAL, prop_sl REAL, prop_t1 REAL, prop_t2 REAL,
    sl_distance_pct REAL,
    planned_rr      REAL,

    -- state at recommendation
    ema_alignment   TEXT,
    rsi_value       REAL,
    rsi_spnp_regime TEXT,
    volume_ratio    REAL,
    quadrant        TEXT,
    days_to_results INTEGER,

    -- market context, auto-derived (mirrors journal §0.2.1 layer 2)
    ctx_nifty50_regime  TEXT,
    ctx_midcap_regime   TEXT,
    ctx_smallcap_regime TEXT,
    ctx_cohort_leader   TEXT,
    ctx_sector_regime   TEXT,
    ctx_vix             REAL,

    -- linkage
    taken           INTEGER DEFAULT 0,
    trade_id        INTEGER REFERENCES trades(id),

    model_id        TEXT NOT NULL,
    UNIQUE(scan_date, symbol)
);
```

Written at scan time in the same transaction as the scan. If the scan fails
midway, no partial cohort rows persist.

### 2.1.2 Backfill

Historical scans were not persisted. The cohort begins from build date forward.
Do not attempt reconstruction — reconstructed signals would carry hindsight in
the level values and contaminate every downstream statistic.

---

## 2.2 Post-recommendation behaviour tracking

### 2.2.1 Forward measurement

Nightly job. Daily OHLCV from Kite, from the session **after** the scan date.

```sql
CREATE TABLE cohort_outcomes (
    cohort_id       INTEGER PRIMARY KEY REFERENCES signal_cohort(id),
    bars_elapsed    INTEGER,

    ret_5 REAL, ret_10 REAL, ret_20 REAL,
    mfe_20 REAL, mae_20 REAL,
    mfe_bar INTEGER, mae_bar INTEGER,      -- when the extremes occurred

    -- path-dependent simulation (proposed levels)
    synth_outcome   TEXT,                  -- SL_HIT | T1_HIT | T2_HIT | OPEN
    synth_exit_price REAL,
    synth_bars      INTEGER,
    synth_R_gross   REAL,
    synth_R_net     REAL,                  -- after cost model
    synth_gap_fill  INTEGER,               -- exit filled at gap, not level

    -- behaviour shape
    path_shape      TEXT,                  -- see 2.3
    max_adverse_before_favourable REAL,

    -- post-signal volume behaviour (see 2.4.4)
    vol_ratio_5d_post   REAL,
    vol_ratio_20d_post  REAL,
    quadrant_sequence_post TEXT,           -- ordered list, 10 sessions
    vol_expansion       INTEGER,           -- bool

    -- contamination (see section 3)
    sudden_move_flag INTEGER DEFAULT 0,
    sudden_move_class TEXT,
    contaminated    INTEGER DEFAULT 0
);
```

### 2.2.2 Path-dependent simulation rules

**Provenance tags used below:** `PRINCIPLE` (standard practice, not derived from
this book) · `COMPUTABLE` (exact, verifiable against source) · `MEASURED`
(derived from own data) · `UNVERIFIED` (assumption pending evidence).

Applied in this order per bar:

#### Rule 1 — Gap fill · `PRINCIPLE`

```
if open <= prop_sl:  exit at open, synth_gap_fill = 1
else if low <= prop_sl:  exit at prop_sl
```

A resting stop is a trigger, not a guaranteed fill. Modelling every stop as
filling exactly at its level overstates results.

> **Evidence note.** RAMCOSYS (planned risk 4.89%, realised −15.60%) is
> *consistent* with a gap-through but does not establish one — the same outcome
> arises from holding past the stop over several sessions.
> `[UNVERIFIED — resolve via trade_attribution.py]`. The rule stands on
> principle regardless of how that trade resolves.

#### Rule 2 — Same-bar SL and T1 conflict · `COMPUTABLE`

When a daily bar satisfies both `low <= prop_sl` and `high >= prop_t1`, the
sequence is not recoverable from OHLC.

**Resolve with intraday data. Do not guess.**

```python
if daily_bar_touches_both(prop_sl, prop_t1):
    m15 = kite.historical_data(token, bar_date, bar_date, "15minute")
    first = first_level_touched(m15, prop_sl, prop_t1)
    synth_outcome = first
    conflict_resolved_intraday = True
```

Fallback when intraday is unavailable (data gap, API failure): assume SL first,
and set `conflict_resolved_intraday = False` so affected rows can be excluded
from any analysis where the bias matters.

> **Why not simply assume SL.** A blanket SL-first convention systematically
> understates wide-range setups, since any bar spanning both levels scores as a
> loss. The 6–10% stop band — the best-performing band in the closed-trade
> record — produces exactly these bars, so the convention would bias against the
> setups most worth measuring. Conflict bars are rare enough that per-bar
> intraday fetches are negligible in cost.

Track `conflict_rate` in the weekly report. Above ~10%, targets are sitting too
close to stops and that is itself a finding.

#### Rule 3 — Costs · decomposed

Two components with different provenance. **Do not collapse them into one
constant.**

**3a · Regulatory — `COMPUTABLE`, delivery equity, round trip**

| Component | Rate |
|---|---|
| Brokerage (Zerodha delivery) | 0% |
| STT | 0.10% buy + 0.10% sell |
| Exchange transaction | ~0.006% |
| Stamp duty | 0.015% (buy only) |
| SEBI + GST | ~0.001% |
| DP charge (sell) | ~₹16 flat |
| **Total** | **~0.24%** + flat DP |

Verify against actual contract notes before locking the constant. Rates change.

**3b · Slippage — `UNVERIFIED` at launch, `MEASURED` thereafter**

Slippage is not one number. It varies by liquidity: negligible on SBI, material
on small-caps such as INDSWFTLAB or HIRECT.

Launch defaults, explicitly provisional:

```python
SLIPPAGE_PCT_LIQUID = 0.05   # Nifty 100
SLIPPAGE_PCT_MID    = 0.20   # Nifty 500 ex-100
SLIPPAGE_PCT_SMALL  = 0.40   # outside Nifty 500
```

**Replace with measured values once the journal fix lands.** With
`planned_entry` vs `actual_entry` and `planned_sl` vs `actual_exit` populated,
own slippage becomes a computation across closed trades rather than an
assumption. Recompute per liquidity tier every 25 closed trades and write the
measured value back to config.

Until that happens, every `synth_R_net` carries an unverified component and the
weekly report must state so.

`synth_R_gross` is retained alongside `synth_R_net` so cost impact stays visible
rather than buried in a single figure.

### 2.2.3 Path shape classification

Deterministic labels for pattern mining:

| Shape | Definition |
|---|---|
| `CLEAN_RUN` | MFE reached before MAE exceeds 0.5R |
| `SHAKEOUT_THEN_RUN` | MAE < −0.8R first, then MFE > +1.5R |
| `IMMEDIATE_FAIL` | SL hit within 3 bars |
| `SLOW_BLEED` | No SL hit, `ret_20` < 0, MFE < 0.5R |
| `CHOP` | \|ret_20\| < 3%, MFE < 1R, MAE > −1R |
| `GAP_KILL` | `synth_gap_fill = 1` |

`SHAKEOUT_THEN_RUN` is the highest-value shape to count. A high rate means stops
sit inside noise — the empirical case for the 6–10% band, measured on signals
rather than on your executed trades.

---

## 2.3 Sudden move detection — runs before analysis

### 2.3.1 Why this gates everything else

A cohort week can look excellent because three names had unexpected news. That is
not scanner skill, and a pattern extracted from it is false. Contaminated
observations must be identified **before** attribution or pattern mining, and
reported separately — never silently dropped.

### 2.3.2 Detection

A bar is flagged when any condition holds:

```
gap_pct        = |open - prev_close| / prev_close
range_atr      = (high - low) / atr_14
ret_zscore     = daily_return / stdev(daily_returns, 90d)
vol_ratio      = volume / vma_20

FLAG if  gap_pct    > SUDDEN_GAP_PCT
    or   range_atr  > SUDDEN_RANGE_ATR_MULT
    or   |ret_zscore| > SUDDEN_RET_ZSCORE
    or   (vol_ratio > SUDDEN_VOL_RATIO and range_atr > 2.0)
```

> **`UNVERIFIED` — the launch values (2.5% gap, 3.0× ATR, 2.5 z-score, 4.0×
> volume) are conventions, not values derived from NSE data or from this book.**
> They are starting points for calibration, nothing more.

**Calibration is mandatory before the module is trusted.** Run detection over 90
days of Nifty 500 daily bars and tune each threshold until the aggregate flag
rate lands inside `TARGET_FLAG_RATE` (2–4% of bars). A rate of 15% detects
nothing; a rate of 0.2% misses real events. Record the calibrated values and the
date, and re-calibrate whenever market volatility regime shifts materially.

Until calibration is complete, contamination figures are directional only and
must not gate KB proposals (§3.6).

### 2.3.3 Classification

```
if gap_pct > 0.025 and no volume build in prior 3 bars:
    class = EXOGENOUS_GAP
elif days_to_results in [-2, +2]:
    class = EVENT_SCHEDULED
elif vol_ratio > 4 and quadrant in (Q1, Q2) and direction matches setup:
    class = STRUCTURAL          # the setup working as designed
elif index_move_same_day > 1.5%:
    class = MARKET_WIDE
else:
    class = UNCLASSIFIED
```

| Class | Contaminated? | Meaning |
|---|---|---|
| `STRUCTURAL` | No | Setup worked — this is signal |
| `EVENT_SCHEDULED` | **Yes** | Foreseeable; should have been gated pre-entry |
| `EXOGENOUS_GAP` | **Yes** | Unforeseeable news |
| `MARKET_WIDE` | **Yes** | Beta, not selection |
| `UNCLASSIFIED` | **Yes** | Manual review queue |

The `STRUCTURAL` / `EXOGENOUS_GAP` distinction is the substance of this module.
Both are large moves; one validates the scanner and one is a coin flip.

### 2.3.4 Optional news enrichment

If a news source is available, attach headlines within ±1 session of a flagged
bar. **Enrichment only** — classification must not depend on news availability,
or the module breaks whenever the feed does. Consistent with the standing
principle that hard logic applies only to verifiable signals.

`EVENT_SCHEDULED` is the exception: it derives from the results calendar, which
is structured and verifiable, not from sentiment.

---

## 2.4 Weekly analysis output

Computed in pandas. All figures traceable to a named expression.

### 2.4.1 Cohort attribution

| Metric | Computation |
|---|---|
| Verdict separation | mean `ret_10` for TAKE_TRADE vs WAIT |
| Synthetic hit rate | share reaching T1 before SL, net of costs |
| Contamination rate | flagged / total, by class |
| **Clean separation** | verdict separation on `contaminated = 0` only |

Clean separation is the headline number. The raw figure without it is
uninterpretable.

### 2.4.2 Selection delta

For `verdict = TAKE_TRADE`, split by `taken`:

```
taken:      mean synth_R_net,  actual R (from trades)
not taken:  mean synth_R_net
```

Two readings, both actionable:
- **Not-taken outperforms taken** → your discretionary pick from the list subtracts value
- **Actual R below synth_R_net on taken trades** → execution cost, measured directly on the same signals

### 2.4.3 Path-shape distribution

`path_shape` (§2.2.3) is aggregated across two dimensions each week:

| Cut | Tests |
|---|---|
| shape × `sl_distance_band` | Whether stops sit inside noise — a high `SHAKEOUT_THEN_RUN` rate in a band means the band is too tight |
| shape × `pattern_family` | Which setup types fail immediately (`IMMEDIATE_FAIL`) vs bleed out (`SLOW_BLEED`) |

The first cut is the independent test of the 6–10% depth band in
`SL_ENTRY_FRAMEWORK_v2` Rule 2. That band was derived from 11 executed trades;
this measures the same question on ~200 signals a month with no execution in
them. **If `SHAKEOUT_THEN_RUN` is concentrated below 6% depth, Rule 2's band is
independently corroborated. If it is flat across bands, the band is likely an
artefact of setup quality rather than stop width.**

Reported as a distribution table only. No thresholds, no verdicts.

### 2.4.4 Post-signal volume behaviour

Volume is captured at recommendation (§2.1) but its evolution afterwards is the
test of whether the volume component of a setup carries predictive weight.

| Field | Meaning |
|---|---|
| `vol_ratio_5d_post` | Mean volume / VMA-20 over 5 sessions after signal |
| `vol_ratio_20d_post` | Same over 20 sessions |
| `quadrant_sequence_post` | Ordered quadrants, 10 sessions after signal |
| `vol_expansion` | bool — `vol_ratio_5d_post` > `volume_ratio` at signal |

Weekly cut: `synth_R_net` split by `vol_expansion`. A setup type whose winners
require follow-through volume behaves differently from one that does not, and
that distinction is invisible in the signal-date snapshot alone.

### 2.4.5 Handoff to M3

M2 **does not** group observations into knowledge candidates. It writes
`cohort_outcomes` rows and produces the weekly report above.

All cross-week accumulation, bucket grouping and gate evaluation is owned by M3
(§3.3, §3.4), which queries `cohort_outcomes` directly.

**Rationale.** Gate G2 requires persistence across ≥4 distinct weeks. If M2
emitted candidates weekly and M3 re-derived its own, `weeks_observed` would be
computed by neither and G2 would be silently unenforceable — candidates would
qualify on a single week's cluster, which decision log #18 exists to prevent.
One module owns synthesis. Decision log #25.

---

# M3 — KNOWLEDGE SYNTHESIS

**The single writer to `personal_edge.md`.** No other module writes to the
knowledge base. M1 produces reviews, M2 produces measurements; M3 is the only
path from either into scan context.

---

## 3.1 Why one writer

v2.0 had two modules writing knowledge under different evidentiary standards —
M2 required n≥25 with no persistence, contamination or regime test; M3's cohort
gate required all four. A rule's rigor then depended on which pipeline happened
to produce it. Decision log #22.

A single writer also solves a problem neither module could solve alone:
**evidence is not fungible.**

---

## 3.2 Evidence tiers

| Tier | Source | Contains execution? | Contains real fills? | Volume/month |
|---|---|---|---|---|
| **T1** | Closed trades | Yes | Yes | ~3 (post-gates) |
| **T2** | Scored position reviews (M1 §1.8) | Partial — real position, no exit | No | ~20 |
| **T3** | Cohort synthetics (M2 §2.2) | No | No | ~200 |

**T1** is the only tier where slippage, partial fills and your own execution are
present. It is the ground truth and it is scarce.

**T2** observes real positions but scores a hypothetical hold. It answers "did
the thesis hold?" not "what did I make?"

**T3** is abundant and clean — no human in it, so it isolates scanner quality —
but every figure is simulated. Its costs are modelled, its fills are assumed, and
while `SLIPPAGE_SOURCE == "ASSUMED"` its net R carries an unverified component.

Twenty-five T3 observations are **not** worth twenty-five T1 observations.
Treating them as equivalent is the failure mode this module exists to prevent.

### 3.2.1 Tier weights

```python
EVIDENCE_WEIGHT = {"T1": 1.00, "T2": 0.40, "T3": 0.15}   # UNVERIFIED - convention

def weighted_n(observations):
    return sum(EVIDENCE_WEIGHT[o.tier] for o in observations)
```

> **`UNVERIFIED`.** These weights are judgement, not derived. The ordering
> (T1 > T2 > T3) is defensible on construction; the magnitudes are not.
> Re-derive once ≥25 T1 observations coexist with T3 coverage of the same
> buckets: regress T3 `synth_R_net` against T1 realised R on matched setups. If
> T3 tracks T1 closely, raise its weight; if it diverges, lower it.
>
> Record the calibration date. Until then, weights are provisional and the
> weekly report states so.

---

## 3.3 Aggregation inputs

Computed in pandas. Every figure traceable to a named expression. §0.4 applies.

**From T1 — closed trades**
- Win rate, expectancy, avg R by: pattern family, sector, stop-distance band,
  planned R:R bucket, market regime at entry
  *(hold-period bucket deliberately excluded — see note under T3)*
- Planned vs realised R:R
- Manual-exit-before-T1 count
- **Measured slippage** per liquidity tier (feeds §2.2.2 cost model)

**From T2 — scored reviews**
- Accuracy of each `thesis_status` value at +10 sessions
- Which evidence signals preceded genuine breakdowns
- Median sessions from first `WEAKENING` to eventual loss
- Share of each pattern family reaching `BROKEN` within 10 sessions of entry

**From T3 — cohort synthetics**

M3 owns all grouping. It queries `cohort_outcomes` directly and accumulates
across weeks; M2 does not pre-group (§2.4.5).

- Verdict separation (clean subset only)
- Synthetic hit rate net of costs by bucket
- Dominant `path_shape` by bucket, and shape × `sl_distance_band`
- Outcome by simulated hold duration (`synth_bars`) — the **uncontaminated**
  version of the hold-period question; see the note below
- `vol_expansion` split of `synth_R_net`
- Selection delta: taken vs not-taken within TAKE_TRADE
- Execution delta: `synth_R_net` vs actual R on the same signals
- Per bucket, required by the gate: `weeks_observed`, `contamination_rate`,
  `regimes_observed`

> **Hold period must not be aggregated from T1.** Closed-trade hold durations are
> entangled with exit behaviour — winners were held longer *because* they were
> winning and losers were cut earlier. "Held >25 days performed best" is
> survivorship, not a holding rule. T3 synthetics answer the same question
> cleanly because no human is in them. Decision log #26.

The execution delta is a **T1×T3 join** and is the highest-value single output in
the document — it isolates what your execution costs on identical signals.

---

## 3.4 The unified qualification gate

One gate. Applies regardless of source tier.

### 3.4.1 Universal gates

| # | Gate | Threshold |
|---|---|---|
| G1 | Weighted sample | `weighted_n ≥ 25` |
| G2 | Persistence | Present across ≥ 4 distinct weeks |
| G3 | Contamination | Bucket contamination rate < 30% |
| G4 | Effect size | ≥ 10 points clear of the relevant baseline |
| G5 | Regime spread | Observed in ≥ 2 distinct `nifty_regime` values |
| G6 | Direction | Consistent sign across weeks; no sign flips |

G2 exists because signals cluster — one strong week in one sector produces
correlated observations that resemble independent ones.

G5 will fail for months while the market holds one regime. **That is the gate
working.** Do not relax it to generate output.

### 3.4.1b Enforcement — the guard that must exist in code

The gate table above is a specification. This is the line that enforces it. It
runs **before** the LLM sees anything, so no model ever has the opportunity to
write a win rate for an under-sampled bucket.

```python
def emit_bucket_stat(bucket_name, observations):
    wn = weighted_n(observations)
    if wn < KB_MIN_WEIGHTED_N:
        return (f"INSUFFICIENT_DATA "
                f"(weighted_n={wn:.1f}, raw_n={len(observations)}, "
                f"T1={count_tier(observations,'T1')})")
    return compute_stats(observations)      # only reachable above threshold
```

**Never return a percentage below threshold.** Not "roughly 70%", not
"trending positive" — the string `INSUFFICIENT_DATA` and the counts, nothing else.

**Why this is load-bearing.** A small-sample rate written into scan context
creates a self-confirming loop: the boosted bucket is selected more often, which
generates apparent confirmation from the same noise that produced the original
estimate. At present **six of seven tracked buckets** sit below the threshold, so
this guard governs almost all current output.

Applies identically to Section C tracked signals — a descriptive line may carry
`n`, never a rate, until the threshold is met.

### 3.4.2 Tier corroboration rule

Weighted sample alone is not sufficient for a hard rule.

```
Section C (tracked signal, no scoring weight):
    G1-G6 on any tier mix

Section A (hard rule, enforced in filter-layer code):
    G1-G6  AND  raw T1 count >= 10  AND  T1 direction agrees with T3
```

**Rationale.** A Section A rule rejects setups outright. Promoting one on T3
evidence alone means a simulated result — with modelled costs and assumed fills —
starts blocking real trades. T3 can *propose*; only T1 can *confirm*.

Ten T1 observations is itself `UNVERIFIED` — chosen as a floor at which direction
is meaningful even where magnitude is not. Decision log #23.

### 3.4.3 Interlocks

| Condition | Effect |
|---|---|
| `SUDDEN_CALIBRATED is False` | **All** proposals refused — contamination rates from uncalibrated thresholds cannot support G3 |
| `SLIPPAGE_SOURCE == "ASSUMED"` | T3 evidence may support Section C only, never Section A |
| `weighted_n` computed with provisional weights | Stated on every proposal |

The second interlock is important: while slippage is assumed, every T3 net-R
figure is partly fabricated. Such evidence must not harden into a rule that
rejects live setups.

---

## 3.5 LLM drafting

**Input:** computed statistics, tier composition, gate results.
**Output:** rule text and rationale.
**Never:** raw trades, raw cohort rows, or any computed figure.

Model per §4 routing — same tier as M1's reviewer, low volume, cost immaterial.

---

## 3.6 Human approval

No unattended writes. The module produces a diff surfaced in Streamlit:

```
PROPOSED KB ADDITION — requires approval
  Target:        Section C (tracked signal)
  Dimension:     sl_distance_band = 6-10%
  Weighted n:    26.4   [T1: 8 x 1.00 | T2: 12 x 0.40 | T3: 90 x 0.15]
  Raw T1 count:  8      -> below 10, Section A blocked
  Persistence:   6 weeks
  Contamination: 19%
  Regimes:       BULLISH (n=22), FLAT (n=9)
  Effect:        synth hit 74% vs baseline 58%  (+16 pts)
  Path shape:    SHAKEOUT_THEN_RUN dominant (13/31)
  Caveat:        T3 weights provisional; slippage ASSUMED
  Source:        cohort_outcomes.groupby('sl_distance_band')
  [ APPROVE ]  [ REJECT ]  [ DEFER ]
```

The `Raw T1 count → Section A blocked` line makes the tier rule visible at the
point of decision rather than buried in config.

---

## 3.7 Target zones — Section A vs Section C

### Section B — execution rules

Each Section B line is tagged `MANDATE` or `PARAMETER`.

```
M3 MAY    propose a value change to a line tagged PARAMETER
M3 MAY NOT propose removing, weakening or adding any line
M3 MAY NOT touch any line tagged MANDATE
```

| M3 may propose | M3 may not propose |
|---|---|
| Time stop 10 → 14 sessions | Removing the time stop |
| Checkpoint session 5 → 6 | Relaxing the GTT mandate (B1) |
| Backstop 1.5× → 1.3× | Relaxing exit-reason logging (B2) |

Parameter changes are execution-affecting and require the same raw T1 ≥ 10
corroboration as Section A. Mandates are commitments the trader makes to
themselves; a module that can weaken them will eventually learn the habit it was
built to constrain. Decision log #29.

**Section D** (known data defects) is a status list, not learned knowledge. M3
does not write to it.

### Sections A and C

| | Section A — hard rules | Section C — tracked signals |
|---|---|---|
| Lives in | filter-layer code | scan prompt context |
| Effect | rejects setups outright | background only, no score weight |
| Entry bar | G1–G6 **+ T1 ≥ 10 + direction agreement** | G1–G6 |
| Form | `if` statement | descriptive line with n |

Section A rules never enter a prompt. A threshold an LLM merely read is not a
threshold it enforces.

Section C must stay **descriptive, never prescriptive**:

```
SAFE:   "Banking sector: INSUFFICIENT_DATA (n=7)"
SAFE:   "Ascending triangle: weighted_n 26.4, synth hit 74% vs 58% baseline"
UNSAFE: "Banking sector: 100% WR — boost score +2"
```

The unsafe form creates a self-confirming loop: the boosted bucket is selected
more often and manufactures confirmation from the noise that produced the
estimate.

---

## 3.7b Evidence lifecycle — repetition, not accumulation

A rule qualifies on **repeated independent observation**, not on sample size
alone. Twenty-five observations from one month is one observation of one month.

| Stage | Requirement | May be used as |
|---|---|---|
| `OBSERVED` | Seen in one window. Any n. | Provisional guidance. Never a hard gate in code. |
| `CANDIDATE` | weighted_n ≥ 25, ≥ 2 independent windows, stable direction | Section C scan context |
| `VALIDATED` | weighted_n ≥ 25, ≥ 4 windows, ≥ 2 regimes, raw T1 ≥ 10, direction agreement | Section A hard rule |
| `CONTRADICTED` | Sign flips in a later window | Demote immediately; log the reversal |

Every rule written to `personal_edge.md` carries its stage and window count.
`window` = an independent observation period, not a rolling slice of the same one.

**Contradiction handling.** A sign reversal demotes immediately and unconditionally
— a flip is stronger evidence of noise than a gradual decline. Log both windows so
the reversal survives in the record. This is distinct from §3.8 demotion, which
handles gradual underperformance. Decision log #28.

**Current state:** every rule in `personal_edge.md` and
`KB_UPDATE_execution_rules_v1.md` is `OBSERVED` — a single 43-trade window in one
market regime. Nothing is VALIDATED.

---

## 3.8 Promotion, demotion, expiry

| Transition | Condition |
|---|---|
| New → Section C | G1–G6 pass |
| Section C → Section A | §3.4.2 tier corroboration satisfied |
| Section A → Section C | bucket falls below baseline over the following 25 T1-weighted observations |
| Any → archived | contradicted by a rule with higher weighted evidence |
| Any → flagged stale | no new observations in 90 days |

Expiry matters: a rule derived in one regime and never re-observed should not
silently keep rejecting setups two years later.

---

## 3.9 Cadence

| Job | Schedule |
|---|---|
| Aggregation + diff generation | Sunday 19:00 IST, after M1 and M2 |
| ChromaDB re-embed | On approval only |
| Tier weight re-derivation | Every 25 T1 observations |
| Stale-rule sweep | Monthly |

---

## 3.10 What to expect

Very little promotes in the first months, and the arithmetic says so plainly.

Largest current bucket is 14 T1 observations. Post-gate trade frequency falls to
~2–3/month, so T1 alone reaches n=25 in a bucket around 2027.

Weighted evidence changes the picture: 90 T3 + 12 T2 + 8 T1 gives
`weighted_n = 13.5 + 4.8 + 8 = 26.3` — Section C qualifies within a quarter.
Section A still waits for T1 ≥ 10, which is correct.

**The first genuinely useful output is not a rule.** It is the T2 signal —
share of each pattern family reaching `BROKEN` within 10 sessions — which
accumulates ~20 observations a month and flags deteriorating entry quality
months before closed trades would.

---

# 4. CONSOLIDATED CONFIGURATION

```python
# ═══ M1 — POSITION REVIEW ═══════════════════════════════════════════════
REVIEW_DAY                    = "SUNDAY"
REVIEW_HOUR_IST               = 18
DAILY_EVENT_CHECK_HOUR_IST    = 16
REVIEW_LOOKBACK_DAYS          = 90
REVIEW_WEEKLY_YEARS           = 2
REVIEW_EARNINGS_TRIM_SESSIONS = 5      # UNVERIFIED - see §1.4
MEDIAN_WIN_HOLD_SESSIONS      = 13     # MEASURED
REVIEW_SHADOW_MODE            = True
SHADOW_EXIT_CONVICTION_MIN    = 8

# ═══ M2 — SIGNAL COHORT ═════════════════════════════════════════════════
COHORT_VERDICTS               = ["TAKE_TRADE", "WAIT"]
COHORT_FORWARD_BARS           = [5, 10, 20]

REGULATORY_COST_PCT           = 0.24   # COMPUTABLE - verify vs contract notes
DP_CHARGE_FLAT_INR            = 16.0   # COMPUTABLE
SLIPPAGE_PCT_LIQUID           = 0.05   # UNVERIFIED -> MEASURED
SLIPPAGE_PCT_MID              = 0.20   # UNVERIFIED -> MEASURED
SLIPPAGE_PCT_SMALL            = 0.40   # UNVERIFIED -> MEASURED
SLIPPAGE_SOURCE               = "ASSUMED"
SLIPPAGE_RECOMPUTE_EVERY      = 25

RESOLVE_CONFLICT_INTRADAY     = True
CONFLICT_INTRADAY_INTERVAL    = "15minute"
CONFLICT_FALLBACK_SL_FIRST    = True

SUDDEN_GAP_PCT                = 0.025  # UNVERIFIED - convention
SUDDEN_RANGE_ATR_MULT         = 3.0    # UNVERIFIED - convention
SUDDEN_RET_ZSCORE             = 2.5    # UNVERIFIED - convention
SUDDEN_VOL_RATIO              = 4.0    # UNVERIFIED - convention
TARGET_FLAG_RATE              = (0.02, 0.04)
SUDDEN_CALIBRATED             = False
SUDDEN_CALIBRATION_DATE       = None

# ═══ M3 — KNOWLEDGE SYNTHESIS ═══════════════════════════════════════════
EVIDENCE_WEIGHT               = {"T1": 1.00, "T2": 0.40, "T3": 0.15}  # UNVERIFIED
EVIDENCE_WEIGHT_CALIBRATED    = False
KB_MIN_WEIGHTED_N             = 25
KB_MIN_WEEKS                  = 4
KB_MAX_CONTAMINATION          = 0.30
KB_MIN_EFFECT_PTS             = 10
KB_MIN_REGIMES                = 2
KB_SECTION_A_MIN_T1           = 10     # UNVERIFIED - tier corroboration floor
BASELINE_WIN_RATE             = 0.65   # MEASURED
REQUIRE_HUMAN_APPROVAL        = True
STALE_RULE_DAYS               = 90

# ═══ MODEL ROUTING ══════════════════════════════════════════════════════
LLM_ROUTES = {
    "phase1":   {"provider": "groq",       "model": "openai/gpt-oss-120b"},
    "phase2":   {"provider": "openrouter", "model": "deepseek/deepseek-v4-pro",
                 "provider_pin": "deepseek"},
    "review":   {"provider": "openrouter", "model": "deepseek/deepseek-v4-pro",
                 "provider_pin": "deepseek"},
    "synthesis":{"provider": "openrouter", "model": "deepseek/deepseek-v4-pro",
                 "provider_pin": "deepseek"},
}
LLM_TEMPERATURE = 0
LLM_MAX_TOKENS  = 3000
```

## 4.1 Interlocks — implement as assertions, not comments

| Condition | Effect |
|---|---|
| `SUDDEN_CALIBRATED is False` | M3 refuses **all** proposals (G3 unsupportable) |
| `SLIPPAGE_SOURCE == "ASSUMED"` | T3 evidence supports Section C only, never Section A |
| `EVIDENCE_WEIGHT_CALIBRATED is False` | Every proposal states weights are provisional |
| `REVIEW_SHADOW_MODE is True` | No action on M1 verdicts unless EXIT + conviction ≥ 8 |

---

# 5. CONSOLIDATED ACCEPTANCE CRITERIA

## M1 — position review

| # | Criterion |
|---|---|
| M1-1 | Weekly indicators match TradingView ±0.5% on 5 sampled positions |
| M1-2 | No-lookahead: mid-week daily bar shows prior Friday's completed weekly regime |
| M1-3 | All three hard overrides fire on synthetic fixtures |
| M1-4 | Arithmetic validator rejects a deliberately corrupted response |
| M1-5 | Two identical runs produce identical verdicts (temperature=0 + pinned provider) |
| M1-6 | Malformed JSON triggers one retry, then falls back to HOLD without crashing |
| M1-7 | Forward scoring backfills correctly at +5 and +10 sessions |
| M1-8 | **Calibration check:** 20 replayed historical positions, EXIT rate ≤ 30%. Higher means the calibration block is not holding and the module reproduces the 46%-capture behaviour. |

## M2 — signal cohort

| # | Criterion |
|---|---|
| M2-1 | **Replay validation (gates the module):** synthetic outcomes reproduce actual outcomes on 20 historical trades with clean execution. Divergence > 20% invalidates everything downstream. |
| M2-2 | Gap-fill verified on a confirmed gap-down bar sourced from OHLCV |
| M2-3 | Same-bar conflict triggers 15-min fetch; fallback only on genuine unavailability, sets `conflict_resolved_intraday = False` |
| M2-4 | `conflict_rate` reported weekly |
| M2-5 | Sudden-move flag rate inside `TARGET_FLAG_RATE` on 90 days of Nifty 500 |
| M2-6 | Classification labels three known cases correctly, confirmed from OHLCV |
| M2-7 | Regulatory cost 0.24% reconciles against ≥3 actual contract notes |
| M2-8 | Regulatory and slippage reported separately, never merged |
| M2-9 | Slippage recompute derives per-tier values at ≥25 clean closed trades, flips `SLIPPAGE_SOURCE` |
| M2-10 | Cohort rows not written when a scan fails partway |

## M3 — knowledge synthesis

| # | Criterion |
|---|---|
| M3-1 | Every figure in a diff traces to a named pandas expression |
| M3-2 | A bucket with weighted_n < 25 emits `INSUFFICIENT_DATA` — never a percentage |
| M3-3 | `weighted_n` computed correctly across a mixed-tier fixture |
| M3-4 | **Tier corroboration:** a candidate with weighted_n 40 but raw T1 = 4 is offered for Section C and **refused** for Section A |
| M3-5 | With `SUDDEN_CALIBRATED = False`, every proposal is refused |
| M3-6 | With `SLIPPAGE_SOURCE = "ASSUMED"`, no T3-supported candidate reaches Section A |
| M3-7 | No write to `personal_edge.md` without recorded approval |
| M3-8 | ChromaDB re-embed triggers on approval; scanner picks it up next run |
| M3-9 | Promotion, demotion and stale-flag all fire on synthetic fixtures |
| M3-10 | Proposal diff displays tier composition and the Section A block reason |

---

# 6. CROSS-MODULE BUILD ORDER

Ordered by rupee impact per unit of effort.

### Phase A — deterministic, no LLM, no model choice

| # | Task | Serves |
|---|---|---|
| A1 | **Journal schema fix** (§0.2) | blocking |
| A2 | Events module — results calendar, `days_to_results` | M1, M2, entry gate |
| A3 | Hard overrides: SL breach, earnings trim, GTT integrity | M1 §1.4 |
| A4 | `market_data/path_builder.py` + `scoring/forward_scorer.py` | shared |
| A5 | `signal_cohort` table + write hook at scan time | M2 |
| A6 | Nightly OHLCV fetch + forward measurement | M2 |

Phase A is the highest-impact work in this document and uses no LLM. A3 alone
addresses the three largest identified losses (~₹50,000).

### Phase B — simulation and measurement

| # | Task | Gate |
|---|---|---|
| B1 | Path-dependent simulator + decomposed cost model + intraday resolver | **must pass M2-1** |
| B2 | Selection delta + execution delta reports (§2.4.2) | — |
| B3 | `position_reviews` table + forward scoring | — |

B2 answers the postmortem's two open questions with no pattern mining and no LLM.

### Phase C — LLM layer

| # | Task | Gate |
|---|---|---|
| C1 | M1 review LLM call + arithmetic validator | shadow mode ON |
| C2 | Streamlit review tab | — |
| C3 | Sudden-move detection + 90-day calibration | **must pass M2-5** |
| C4 | Classification (§2.3.3) | — |

### Phase D — knowledge synthesis

| # | Task | Gate |
|---|---|---|
| D1 | Tier weighting + `weighted_n` (§3.2) | — |
| D2 | Unified qualification gate (§3.4) | blocked while `SUDDEN_CALIBRATED = False` |
| D3 | LLM drafting + approval diff UI | — |
| D4 | ChromaDB re-embed hook | — |
| D5 | Promotion / demotion / stale sweep | — |

---

# 7. CONSOLIDATED DECISION LOG

| # | Decision | Rationale | Provenance |
|---|---|---|---|
| 1 | LLM never computes numbers | Prior incident: arithmetically impossible depth and R:R in a few-shot example | PRINCIPLE |
| 2 | SL breach, earnings proximity, GTT integrity are deterministic overrides | Largest identified losses; not judgement calls | MEASURED |
| 3 | Weekly review + daily event check | Sunday-only cadence misses mid-week results — the RAMCOSYS/CHENNPETRO/MANKIND failure mode | MEASURED |
| 4 | Explicit calibration block with own base rates | Uncalibrated models always find exit reasons; would automate the 46% capture rate | MEASURED |
| 5 | Arithmetic validator on every LLM response | Same precedent as #1 | PRINCIPLE |
| 6 | Shadow mode 30 days | Untested engine acting on the book = discretionary exits with an authoritative voice | PRINCIPLE |
| 7 | Pin OpenRouter provider | Provider routing varies quantization; breaks reproducibility at temperature=0 | PRINCIPLE |
| 8 | Sample floors enforced in code, not prompt | Six of seven current buckets below threshold; small-sample rates create self-confirming loops | PRINCIPLE |
| 9 | Human approval before knowledge writes | KB is the system's memory; corruption compounds silently | PRINCIPLE |
| 10 | `quadrant_sequence`, not current quadrant | Distribution is a narrative across bars | PRINCIPLE |
| 11 | Entry gate (15 sessions) and review trim (5) are separate controls | One prevents exposure, one is a safety net for dates published after entry | UNVERIFIED |
| 12 | Contamination detection gates pattern extraction | A news-driven week produces false patterns | PRINCIPLE |
| 13 | Same-bar conflict resolved via 15-min intraday | Blanket SL-first biases against wide-range bars — the 6–10% band that performs best | COMPUTABLE |
| 14 | Gap fills at open, not level | A resting stop is a trigger, not a fill. RAMCOSYS consistent but not confirming | PRINCIPLE / UNVERIFIED |
| 15 | Costs decomposed: regulatory exact, slippage measured | A blended constant hides which half is verifiable | COMPUTABLE + UNVERIFIED |
| 16 | Not-taken signals are primary evidence for scanner quality | Contain no execution | PRINCIPLE |
| 17 | No historical cohort backfill | Reconstructed levels carry hindsight | PRINCIPLE |
| 18 | Persistence gate ≥4 weeks | Signals cluster; 25 correlated observations ≠ 25 independent | PRINCIPLE |
| 19 | News is enrichment; classification not dependent on it | Module must function when the feed is down | PRINCIPLE |
| 20 | M2 is read-only w.r.t. scanners | Analysis and live scoring decoupled until evidence justifies a change | PRINCIPLE |
| 21 | **M1 kept separate from M2** | Position management must not sit downstream of a statistics job | PRINCIPLE |
| 22 | **Single writer to `personal_edge.md`** | v2.0 had two writers with different evidentiary bars; a rule's rigor depended on which pipeline produced it | PRINCIPLE |
| 23 | **Evidence tiering with T1 corroboration for Section A** | A Section A rule rejects real setups; promoting one on simulated evidence alone lets modelled costs and assumed fills block live trades | UNVERIFIED (weights) |
| 24 | Stale-rule expiry at 90 days | A rule derived in one regime and never re-observed should not keep rejecting setups indefinitely | PRINCIPLE |
| 25 | **M2 does not group candidates; M3 owns all synthesis** | Split ownership leaves `weeks_observed` computed by neither, silently disabling gate G2 | PRINCIPLE |
| 26 | **Hold-period analysis moved from T1 to T3** | Closed-trade holds are entangled with exit behaviour; synthetics have no human in them | MEASURED |
| 27 | **Path-shape × depth-band is the independent test of the 6–10% band** | Rule 2's band rests on n=11 executed trades; ~200 signals/month test it without execution | PRINCIPLE |
| 28 | **Evidence lifecycle: repetition across windows, not sample size** | 25 observations from one month is one observation of one month | PRINCIPLE |
| 30 | **Analyst recommendation tagged separately from news** | An upgrade produces a volume spike resembling accumulation; isolating it makes the failure mode testable | PRINCIPLE |
| 32 | **M1 exports signal-quality findings only; behavioural metrics stay journal KPIs** | If the trader's exit decision is part of the measurement, it measures behaviour rather than market structure | PRINCIPLE |
| 33 | **`INSUFFICIENT_DATA` guard enforced in code before the LLM** | Six of seven current buckets are below threshold; a spec table without an enforcing line is not a gate | PRINCIPLE |
| 31 | **Trigger capture as booleans, not free text** | Free text yields unique strings and no buckets; booleans reach n≥25 | PRINCIPLE |
| 29 | **Section B split into MANDATE and PARAMETER** | A module that can weaken a self-imposed constraint will eventually learn the habit it was built to constrain | PRINCIPLE |

---

# 8. OPEN ITEMS

| Item | Blocks | Resolution |
|---|---|---|
| Gap-through vs held-past-stop on RAMCOSYS, CHENNPETRO, ZEEL | Decision log #14 evidence label; GTT vs earnings-gate priority | Run `trade_attribution.py` |
| Slippage per liquidity tier | `SLIPPAGE_SOURCE` → MEASURED; Section A via T3 | Journal fix + 25 clean closed trades |
| Sudden-move thresholds | **All** KB proposals (interlock) | 90-day Nifty 500 calibration |
| Evidence tier weights | Proposal caveat; weighted_n accuracy | Regress T3 synth_R_net vs T1 realised R on matched buckets, ≥25 T1 |
| `KB_SECTION_A_MIN_T1 = 10` | Section A promotions | Judgement floor; revisit at 50 T1 observations |
| `REVIEW_EARNINGS_TRIM_SESSIONS = 5` | Nothing — safe default | Derive from cohort `days_to_results` distribution |
| Model: DeepSeek V4 Pro vs GLM-5.2 | C1 | 20-position replay against M1-8 |
