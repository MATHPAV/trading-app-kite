# KIRO IMPLEMENTATION INSTRUCTIONS — BATCH 3
# SL Anchor Provenance, ATR Contamination Fix, Sonnet Placement Assessment

**Reference:** `SL_ENTRY_FRAMEWORK_v2.4` Rule 1, `SONNET_ANALYSIS_ONLY_REDESIGN` v1.1
**Modifies:** `scanner/sl_calculator.py`, `SL_ENTRY_FRAMEWORK_v2_4.md`,
`SONNET_ANALYSIS_ONLY_REDESIGN.md`, `filters/entry_gates.py`
**Depends on:** Batch 1 gates

---

## 0. TWO PROBLEMS, ONE ROOT

**Problem 1 — ATR contamination (a bug).** `SL Anchor = Signal Candle Low −
0.5 × ATR(14)` currently computes ATR over a window that *includes the signal
candle*. On a breakout bar the true range is large, so ATR inflates and the
buffer scales with the event being traded.

Worked example — stock consolidating 98–102, ATR(14) = 3.00, breaks out 20% in
one session (true range 20):

```
ATR before breakout : 3.00
ATR after breakout  : 4.21   (+40%)
```

Wilder smoothing decays slowly, so the contamination persists across the entire
hold window:

| Bars after breakout | ATR | Elevated by |
|---|---|---|
| 1 | 4.13 | +38% |
| 3 | 3.97 | +32% |
| 5 | 3.84 | +28% |
| 10 | 3.58 | +19% |

The buffer exists to clear normal wick noise. Sizing it off the breakout bar is
backwards.

**Problem 2 — anchor choice on large bars (not a bug, a gap).** On a bar whose
range far exceeds normal volatility, the candle low is not the meaningful
structure. The base that was broken is — broken resistance becomes support, and
that is where a retest finds buyers.

| Anchor | SL | Depth from close (120) | Entry for ≤10% depth |
|---|---|---|---|
| Candle low, contaminated ATR | 97.89 | 18.42% | — |
| Candle low, clean ATR | 98.50 | 17.92% | 109.44 (8.8% pullback) |
| **Base high, clean ATR** | **100.50** | **16.25%** | **111.67 (6.9% pullback)** |

All three depths exceed the 10% ceiling — correctly. Entering 20% above the
level that defines your risk *is* a 16–18% risk. The framework is not distorting;
it is reporting. The fix is not to accept the trade, it is to (a) anchor to the
right level and (b) route it to `WATCH` with a qualifying entry price rather than
discarding it.

---

# PART 1 — `scanner/sl_calculator.py`

## 1.1 ATR window — exclude the signal bar

```python
def atr_wilder(bars: list, period: int = 14) -> float:
    """Wilder's smoothing. Requires >= period + 100 bars for stability."""
    ...

def compute_anchor_atr(bars: list, signal_index: int) -> float:
    """
    ATR as of the bar BEFORE the signal candle.
    The buffer must reflect normal volatility, not the size of the
    breakout bar being traded.
    """
    if signal_index < ATR_MIN_WARMUP_BARS:
        raise InsufficientHistory(
            f"need >= {ATR_MIN_WARMUP_BARS} bars before signal, got {signal_index}")
    return atr_wilder(bars[:signal_index], ATR_PERIOD)
```

**Fail loudly on thin history.** Wilder ATR(14) needs roughly 100 bars to
stabilise, not 14. Computing on 60 bars produces a wrong number that looks
plausible. No silent fallback.

## 1.2 Anchor selection — three sources, explicit provenance

```python
def select_anchor(bars, signal_index, atr_pre) -> tuple[float, str]:
    sig   = bars[signal_index]
    rng   = sig.high - sig.low
    base  = base_range(bars, signal_index, BASE_LOOKBACK_BARS)   # 20d

    # large breakout bar -> the broken base is the meaningful level
    if rng > LARGE_BAR_ATR_MULT * atr_pre:
        return base.high, "BROKEN_RESISTANCE"

    if sig.low is not None:
        return sig.low, "SIGNAL_CANDLE_LOW"

    # fallback chain per Rule 1
    if (p := nearest_pivot_support(bars, signal_index)) is not None:
        return p, "PIVOT_SUPPORT"
    return recent_swing_low(bars, signal_index, 5), "SWING_LOW_5BAR"


def compute_sl_anchor(bars, signal_index) -> SLResult:
    atr_pre = compute_anchor_atr(bars, signal_index)
    base_px, source = select_anchor(bars, signal_index, atr_pre)
    anchor = base_px - ANCHOR_ATR_BUFFER * atr_pre
    sig = bars[signal_index]
    base = base_range(bars, signal_index, BASE_LOOKBACK_BARS)

    return SLResult(
        anchor                    = round(anchor, 2),
        anchor_source             = source,
        anchor_base_price         = base_px,
        atr_used                  = round(atr_pre, 4),
        atr_excluded_signal_bar   = True,
        signal_candle_range_vs_atr= round((sig.high - sig.low) / atr_pre, 2),
        prior_lows_within_2pct    = prior_lows_near(bars, signal_index, anchor, 0.02),
        base_low_20d              = base.low,
        base_high_20d             = base.high,
        bars_used                 = signal_index,
    )
```

## 1.3 Signal candle identification — tolerance, not exact equality

```python
def is_open_equals_low(bar) -> bool:
    return abs(bar.open - bar.low) <= OL_OH_TOLERANCE_PCT * bar.low

def is_open_equals_high(bar) -> bool:
    return abs(bar.open - bar.high) <= OL_OH_TOLERANCE_PCT * bar.high

def is_institutional_candle(bar) -> bool:
    rng = bar.high - bar.low
    if rng <= 0:
        return False
    return abs(bar.close - bar.open) / rng >= INSTITUTIONAL_BODY_MIN_PCT
```

**Why tolerance is required.** Kite returns `open = 1078.05, low = 1078.00` on
candles that visually opened at the low. Exact equality rejects the candle, falls
through to the pivot fallback, and produces a completely different stop from the
one intended.

## 1.4 Corporate action guard

```python
if corporate_action_between(symbol, bars[signal_index].date, today):
    raise StaleAnchor("split/bonus between signal candle and today")
```

A stop derived from an unadjusted historical low is catastrophically wrong and
looks entirely plausible. Fail rather than compute.

## 1.5 Config additions

```python
ATR_PERIOD                  = 14
ATR_MIN_WARMUP_BARS         = 100    # Wilder stability, not the period
ANCHOR_ATR_BUFFER           = 0.5
LARGE_BAR_ATR_MULT          = 2.0    # UNVERIFIED - see Part 4 validation
BASE_LOOKBACK_BARS          = 20
OL_OH_TOLERANCE_PCT         = 0.001  # UNVERIFIED - validate against 20 charts
INSTITUTIONAL_BODY_MIN_PCT  = 0.70
```

`LARGE_BAR_ATR_MULT` and `OL_OH_TOLERANCE_PCT` are both judgement values. See
Part 4 for how each is validated.

---

# PART 2 — `SL_ENTRY_FRAMEWORK_v2_4.md` Rule 1

Replace the Rule 1 placement block with:

```
ATR:     ATR(14), Wilder smoothing, computed on bars BEFORE the signal
         candle. The signal bar is excluded from its own buffer.

Anchor:  if signal_candle_range > 2.0 x ATR_pre:
             base = 20-bar base high        (BROKEN_RESISTANCE)
         else:
             base = signal candle low       (SIGNAL_CANDLE_LOW)

         fallback chain if no signal candle low exists:
             nearest pivot support          (PIVOT_SUPPORT)
             recent 5-bar swing low         (SWING_LOW_5BAR)

SL Anchor = base − 0.5 × ATR_pre
```

Add to the Rule 1 rationale:

> **ATR excludes the signal bar.** Including it lets a breakout bar inflate its
> own buffer — 40% on a 20% move, decaying to +19% ten bars later under Wilder
> smoothing. The buffer measures normal noise, not the event.
>
> **Large bars anchor to the broken base.** When the signal bar's range exceeds
> 2× normal volatility, its low is not structure — it is the far side of a gap.
> The base that was broken is where a retest finds buyers. `UNVERIFIED` — the
> 2.0 multiple is judgement; see Part 4.

Add to Rule 1 parameter table:

| Parameter | Value | Tag |
|---|---|---|
| ATR window | excludes signal bar | `PRINCIPLE` |
| Large-bar threshold | 2.0 × ATR | `UNVERIFIED` |
| OL/OH tolerance | 0.1% of price | `UNVERIFIED` |
| ATR warm-up minimum | 100 bars | `PRINCIPLE` |

---

# PART 3 — Sonnet placement assessment

## 3.1 §2 payload — add `sl_anchor_context`

```json
"sl_anchor_context": {
  "anchor_source": "SIGNAL_CANDLE_LOW | BROKEN_RESISTANCE | PIVOT_SUPPORT | SWING_LOW_5BAR",
  "anchor_base_price": 100.50,
  "signal_candle_range_vs_atr": 1.4,
  "prior_lows_within_2pct": [1008.0, 1012.5],
  "base_low_20d": 1002.0,
  "base_high_20d": 1095.0
}
```

`sl_anchor` itself is already in the payload. This block supplies the *provenance*
Sonnet needs to judge placement.

## 3.2 New §3.8 — SL placement assessment

Insert after §3.7 (market context). It belongs there, not inside §3.2 —
resistance quality concerns the target, this concerns the stop.

```
### 3.8 Stop placement — structural read, never arithmetic

Python has already computed the anchor. Assess whether it sits at a level
that means something.

SOUND if:
  - the anchor sits below a level with prior tests that held
  - anchor_source matches what the chart structure suggests
  - no cluster in prior_lows_within_2pct that invites a stop hunt

QUESTIONABLE if:
  - the anchor sits in open space with no structure beneath it
  - prior_lows_within_2pct shows a tight cluster just above the anchor
  - anchor_source is a fallback (PIVOT_SUPPORT / SWING_LOW_5BAR) where
    a signal candle low would have been more defensible

POOR if:
  - the anchor is inside the base rather than below it
  - anchor_source is BROKEN_RESISTANCE but the base was never a real
    resistance level (no tests, single spike)

Also report anchor_source_agrees: does the chosen source match what the
structure suggests? On a large bar in particular, state whether
BROKEN_RESISTANCE or SIGNAL_CANDLE_LOW is the better anchor here.

Output: sl_placement { assessment, anchor_source_agrees, reasoning }

DO NOT restate, recompute or propose a different anchor VALUE. Python's
number is authoritative. Assess the placement; do not move it.
```

## 3.3 §4 output schema — add

```json
"sl_placement": {
  "assessment": "SOUND | QUESTIONABLE | POOR",
  "anchor_source_agrees": true,
  "reasoning": "Anchor sits below the 3-week base low; two prior tests
                held within 1% of this level"
}
```

## 3.4 §4.3 conviction linkage

```
sl_placement.assessment == "SOUND"         -> no adjustment
sl_placement.assessment == "QUESTIONABLE"  -> lower conviction, state it
sl_placement.assessment == "POOR"          -> lower conviction materially
anchor_source_agrees == false              -> lower conviction, state it
```

**None of these fail the candidate.** `qualitative_pass = false` remains limited
to the two structural disqualifiers in §4.1 — direction contradiction and a Q4
distribution signature. Placement quality grades conviction; it does not gate.

## 3.5 Validator — extend

```python
# Sonnet must not propose a different anchor value
if response.get("proposed_sl") is not None:
    return Reject("SONNET_PROPOSED_ALTERNATIVE_SL")

if response.get("sl_placement", {}).get("assessment") not in \
        ("SOUND", "QUESTIONABLE", "POOR", None):
    return Reject("INVALID_PLACEMENT_ASSESSMENT")
```

`sl_anchor` is already covered by the epsilon check in §6.

---

# PART 4 — VALIDATION

Two `UNVERIFIED` thresholds are introduced. Both have a defined resolution path.

## 4.1 `OL_OH_TOLERANCE_PCT` — validate before anything else ships

Take 20 candles you have identified by eye as OL or OH. Run
`is_open_equals_low` / `is_open_equals_high` at 0.001.

| Result | Action |
|---|---|
| ≥18 of 20 match | Tolerance is correct |
| Systematic misses | Widen to 0.002 and re-test |
| False positives | Tighten to 0.0005 |

Signal candle identification is the single highest-leverage input in the whole
chain. The formula is exact; picking the wrong candle makes it exactly wrong.

## 4.2 `LARGE_BAR_ATR_MULT` — resolved by logging, not by guessing

Log `anchor_source` on every candidate and every trade. After 30 observations
with forward scores, compare outcomes for `BROKEN_RESISTANCE` versus
`SIGNAL_CANDLE_LOW` anchors. Also compare against `anchor_source_agrees` — the
cases where Sonnet disagreed with Python's choice are the informative ones.

Until then 2.0 stands as judgement, explicitly tagged.

## 4.3 Regression against the existing record — run this first

Recompute the SL anchor for 10 closed trades and compare to the `sl` actually
used.

| Result | Means |
|---|---|
| Within 0.5% | The formula reproduces the trader's judgement |
| Systematic divergence | Candle-selection logic differs from manual reading |
| Random divergence | ATR method or tolerance problem |

Everything downstream — depth band, expectancy, position size, R multiples —
inherits this number. Confirm it before the gates go live.

## 4.4 ATR cross-check

Wilder vs simple vs EMA differ by 5–10% on the same data, which on an 8% stop is
0.4–0.8 percentage points of depth — enough to move a candidate across the 6%
band boundary.

Validate ATR(14) Wilder against TradingView on 5 stocks, ±0.5% tolerance. Same
standard already applied to RSI in the RSI-SPNP spec.

---

# PART 5 — ACCEPTANCE CRITERIA

| # | Criterion |
|---|---|
| B3-1 | `compute_anchor_atr` excludes the signal bar — unit test on a synthetic 20% bar shows ATR unchanged from the pre-breakout value |
| B3-2 | `InsufficientHistory` raised when fewer than 100 bars precede the signal candle; no silent fallback |
| B3-3 | Signal range > 2× ATR → `anchor_source == "BROKEN_RESISTANCE"`; otherwise `SIGNAL_CANDLE_LOW` |
| B3-4 | OL/OH detection matches manual identification on ≥18 of 20 sampled candles |
| B3-5 | Corporate action between signal candle and today raises `StaleAnchor` |
| B3-6 | ATR(14) Wilder matches TradingView within ±0.5% on 5 stocks |
| B3-7 | Recomputed anchors match historical `sl` within 0.5% on ≥7 of 10 closed trades, or divergence is explained |
| B3-8 | `SLResult` provenance fields populate on every candidate |
| B3-9 | Validator rejects any Sonnet response containing `proposed_sl` |
| B3-10 | `POOR` placement lowers conviction but never sets `qualitative_pass = false` |
| B3-11 | A 20% breakout bar routes to `WATCH` with a qualifying entry price, not `SKIP` |

**B3-7 gates the batch.** If the automated anchor does not reproduce the stops
you would place by hand, every gate downstream is filtering on the wrong number.

---

# PART 6 — BUILD ORDER

```
1. atr_wilder + compute_anchor_atr (excl. signal bar)   ← the actual bug
2. OL/OH tolerance + validation 4.1                      ← highest leverage input
3. SLResult provenance fields
4. select_anchor with LARGE_BAR_ATR_MULT
5. Regression 4.3 against 10 closed trades               ← GATE
6. SL_ENTRY_FRAMEWORK Rule 1 update
7. Sonnet §2 payload + §3.8 + §4 schema + validator
8. Conviction linkage §4.3
```

Steps 1–5 are pure Python with no LLM involvement and contain the correctness
problem. Step 5 gates everything after it — if the anchor is wrong, a Sonnet
assessment of its placement is meaningless.
