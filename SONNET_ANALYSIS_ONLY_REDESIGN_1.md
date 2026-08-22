# SONNET STAGE 2 — REDESIGN AS PURE ANALYSIS
**Version 1.1** — incorporates codebase review F1–F9
# Gates move to Python. Sonnet does the job only Sonnet can do.

**Reference:** `SL_ENTRY_FRAMEWORK_v2.4`, Batch 1 filter layer, `personal_edge.md`
**Depends on:** Batch 1 gates already routing to Python (§2 of that batch)

---

## 0. THE HANDOFF — what Python decides, what Sonnet decides

```
PYTHON (filters/entry_gates.py)          SONNET (this document)
────────────────────────────────         ─────────────────────────────
depth band (3-10%, prefer 6-10%)         Is the resistance level real?
expectancy > bar                         Multi-timeframe agreement?
target zone / structural floor           Volume signature — Q1 or Q4?
earnings proximity                       Is the base clean or ragged?
concurrency / drawdown                   Direction contradiction
chase-risk FLAG computed                 (structural read, not a threshold)
                                          Institutional footprint present?
```

Sonnet receives only candidates that have **already passed every arithmetic
gate.** It is never asked to compute or verify a number. If Sonnet's response
contains a number that contradicts the input payload, the post-parse validator
rejects it — Sonnet analyses, it does not calculate.

---

## 1. WHY THE OLD PROMPT FAILED

The prior verdict criteria were four numeric comparisons an LLM should never be
asked to evaluate:

```
R:R >= 2.0            AND
SL depth <= 6.0%       AND
T1 >= 2.5%              AND
direction_contradiction == false
```

Replayed against 43 closed trades, candidates satisfying all four returned
**40% win rate**; candidates the rule excluded returned **69%**. The gate was
inverted, and it was inverted specifically because R:R and depth are only
jointly satisfiable with a tight stop — which is your worst-performing band.

Moving the arithmetic to Python does two things: it removes the inversion risk
(a subtraction cannot hallucinate), and it frees Sonnet's tokens for judgement
it was never actually being asked to apply.

---

## 2. INPUT PAYLOAD — everything Sonnet receives

All values pre-computed. Sonnet transforms none of them.

```json
{
  "symbol": "UNIMECH",
  "gate_status": "PASSED",
  "entry": 1084.18, "sl_anchor": 1010.00, "t1": 1150.0, "t2": 1210.0,
  "depth_pct": 6.84, "expectancy_pct": 1.29, "target_pct": 6.09,

  "signal_candle": {
    "type": "OL",
    "date": "2026-08-15",
    "open": 1078.0, "high": 1090.0, "low": 1078.0, "close": 1086.0,
    "volume": 812000, "volume_vs_vma20": 2.1,
    "body_pct_of_range": 0.72
  },

  "quadrant_sequence_20d": ["Q3","Q3","Q2","Q2","Q1","Q1","Q3","Q1"],
  "current_quadrant": "Q1",

  "resistance_candidate": {
    "level": 1150.0,
    "source": "SWING_HIGH",
    "test_count": 3,
    "last_tested": "2026-05-02",
    "volume_on_tests": [1200000, 980000, 640000]
  },

  "wyckoff_context": {
    "sc_detected": false, "ar_detected": false, "st_detected": false,
    "phase_guess": "NONE"
  },

  "timeframes": {
    "daily":  {"trend": "UP", "ema_alignment": "9>20>50", "position_in_trend": "MID"},
    "weekly": {"trend": "UP", "ema_alignment": "9>20", "position_in_trend": "EARLY"}
  },

  "chase_risk": {
    "flagged": true, "day1_move_pct": 5.8, "day5_move_pct": 11.2
  },

  "context": {
    "ctx_nifty50_regime": "BULLISH", "ctx_cohort_leader": "MID",
    "sector_regime": "BULLISH", "days_to_results": 34
  }
}
```

**Every field above must be used by the prompt.** If a field is fetched and
never referenced in the verdict criteria, remove the field — that was the exact
defect in the old Window A/B/C/D design.

---

## 3. VERDICT CRITERIA — judgement only, nothing arithmetic

### 3.1 Direction contradiction — retained, but now correctly scoped

This is the one gate that genuinely belongs with Sonnet rather than Python,
because it requires a structural read, not a threshold comparison.

```
SKIP if the signal candle direction contradicts the trade thesis:
  - Long setup but signal_candle.type == "OH" (bearish institutional candle)
  - Long setup but the candle closed in the bottom half of its range
    despite high volume (Q4 signature on the entry bar itself)
```

Mandatory. No override.

### 3.2 Resistance legitimacy

```
Is resistance_candidate.level a REAL level, or an incidental high?

REAL if:
  - test_count >= 2, with volume declining on each successive test
    (supply exhaustion — mirrors the ST volume-decline logic in the
    accumulation filter spec)
  - OR a round-number / psychological level coinciding with prior
    structure

WEAK if:
  - test_count == 1 with no confirming volume pattern
  - level derived from a single spike high with no subsequent test

BLUE_SKY_NO_RESISTANCE if:
  - resistance_candidate is null, or source == "ALL_TIME_HIGH"
  - the stock is in price discovery with no overhead structure

Output: resistance_quality:
        STRONG | MODERATE | WEAK | BLUE_SKY_NO_RESISTANCE
If WEAK, this is a flag for the trader, not an automatic SKIP —
Python has already confirmed the expectancy math clears the bar.
```

> **All-time-high handling.** A stock in price discovery has `test_count == 0`
> by construction. Scored on the rule above it would read `WEAK` and be
> penalised for the very condition that makes it a momentum setup. Treat
> `BLUE_SKY_NO_RESISTANCE` as **neutral, not weak** — no conviction penalty.
>
> The T1 for such candidates comes from Python via a measured move (base height
> projected from the breakout point) with `t1_source = "MEASURED_MOVE"`, and
> already carries a raised expectancy bar. Sonnet must not penalise it a second
> time for the same reason.
>
> Do note in `evidence.resistance` that the target is projected rather than
> observed — that is genuine information for the trader.

### 3.3 Volume signature — Q1 vs Q4 on the signal candle and recent sequence

```
Read quadrant_sequence_20d and current_quadrant together, not in isolation.
A single bar's quadrant says little; the SEQUENCE is the narrative.

BULLISH signature:
  - Q2 or Q1 on the signal candle (per SPREAD_vs_PRICE_MOVEMENT_QUADRANTS.md)
  - Recent sequence shows Q3 (consolidation) transitioning into Q1/Q2
    (this is the textbook Q3->Q1 breakout transition)

WARNING signature:
  - Q4 appearing in the sequence AFTER an advance
  - Wide spread, high volume, close in bottom half = distribution,
    even if the setup otherwise looks clean

Output: volume_signature: CONFIRMS | NEUTRAL | CONTRADICTS
```

### 3.4 Institutional footprint (optional context, not a gate)

```
If wyckoff_context shows SC + AR + ST all detected: note it explicitly.
This is supporting evidence, not a requirement — the accumulation filter
spec (CHARTLINK_ACCUMULATION_FILTER_SPECIFICATION.md) is a SEPARATE,
stricter scan. A trade can be valid without a full Wyckoff sequence;
if one is present, it strengthens conviction.
```

### 3.5 Multi-timeframe agreement

```
Compare timeframes.daily and timeframes.weekly.

ALIGNED: both trending the same direction, similar EMA stack order
CONFLICTED: daily bullish, weekly flat/bearish (or reverse)

CONFLICTED does not auto-reject. It lowers conviction and must be
stated explicitly in the reasoning — per the source material's own
principle that a short-term signal needs validation from the larger
timeframe before being treated as reliable.
```

### 3.7 Market context — informs conviction, gates nothing

```
ctx_cohort_leader vs the stock's own cap segment:
  aligned (mid-cap stock, MID leading)      -> supports conviction
  opposed (small-cap stock, LARGE leading)  -> lowers conviction, state it

sector_regime:
  bullish sector          -> supports
  bearish/flat sector     -> lowers conviction

ctx_nifty50_regime:
  context for the timeframe read in 3.5 — a daily breakout against a
  bearish index deserves lower conviction even when the weekly agrees

days_to_results:
  already gated by Python (>15 sessions or the candidate would not be
  here). The MAGNITUDE still matters: 16 sessions means results land
  inside a 10-session hold plus any extension, 40 does not. State it
  where it constrains the hold.
```

Output: `context_read` — one sentence. None of these fields gate; all inform
`conviction`.

### 3.6 Chase risk — informational, not disqualifying

```
chase_risk.flagged is CONTEXT, not a gate.

A momentum breakout setup (pattern_family in MomentumBreakout,
GenericBreakout) is EXPECTED to show a large 1-day or 5-day move —
that IS the entry signal. Sonnet must distinguish:

  - Breakout day move with confirming volume signature (3.3) -> normal
  - Move with NO volume confirmation, extended >15% over 5 days with
    no base -> genuine chase risk, lower conviction

Do not SKIP on chase_risk.flagged alone.
```

---

## 4. OUTPUT SCHEMA — qualitative only, Python assigns the verdict

**Sonnet does not emit a verdict.** It emits a qualitative assessment; Python
combines that with gate state to produce the final verdict. This removes the
WAIT paradox (Sonnet has no input telling it whether a pullback is required) and
keeps all verdict assignment in one deterministic place.

```json
{
  "symbol": "UNIMECH",
  "qualitative_pass": true,
  "conviction": 7,
  "direction_contradiction": false,
  "resistance_quality": "STRONG | MODERATE | WEAK | BLUE_SKY_NO_RESISTANCE",
  "volume_signature": "CONFIRMS | NEUTRAL | CONTRADICTS",
  "timeframe_agreement": "ALIGNED | CONFLICTED",
  "chase_risk_assessment": "NORMAL_BREAKOUT | EXTENDED_NO_BASE",
  "context_read": "Mid-cap leadership supports the setup; 34 sessions to results",
  "evidence": {
    "structure": "...",
    "volume": "...",
    "quadrant_read": "Q3,Q3,Q2,Q2,Q1,Q1,Q3,Q1 - consolidation into breakout",
    "resistance": "..."
  },
  "reasoning": "2-3 paragraphs, no input figures restated"
}
```

### 4.1 Structural disqualifiers — `qualitative_pass = false`

Two conditions, both structural reads rather than thresholds:

```
direction_contradiction == true
    signal candle contradicts the thesis (OH on a long, or high-volume
    close in the bottom half of range)

volume_signature == "CONTRADICTS"
    Q4 signature on the entry bar or immediately preceding it — wide
    spread, high volume, close in bottom half. This is distribution,
    and it disqualifies the setup on the same structural basis as a
    contradictory signal candle.
```

Nothing else sets `qualitative_pass = false`. WEAK resistance, CONFLICTED
timeframes and EXTENDED chase risk lower `conviction` and are stated in
`evidence`.

### 4.2 Python verdict assignment

```python
def assign_verdict(gate_state, sonnet):
    if not sonnet["qualitative_pass"]:
        return "SKIP"
    if sonnet["conviction"] <= CONVICTION_SKIP_MAX:          # default 3
        return "SKIP"
    if gate_state["pullback_required"]:
        return "WAIT"                                        # entry_zone from gate
    return "TAKE TRADE"
```

### 4.3 Conviction maps to size, not primarily to rejection

```python
CONVICTION_SKIP_MAX     = 3     # UNVERIFIED - derive from forward scores
CONVICTION_FULL_SIZE    = 7     # UNVERIFIED
CONVICTION_HALF_SIZE    = 5     # UNVERIFIED

conviction >= 7   -> size multiplier 1.0
conviction 5-6    -> size multiplier 0.5
conviction 4      -> size multiplier 0.5, flagged LOW_CONVICTION
conviction <= 3   -> SKIP
```

> **Why size before rejection.** A conviction-based SKIP threshold is a new gate,
> and the last six gates we added compounded to a zero-output scan. Mapping
> conviction to position size expresses the same judgement without removing the
> candidate from the record — and it keeps the observation in
> `signal_cohort` so the threshold can be *derived* rather than guessed.
>
> All three thresholds are `UNVERIFIED`. After 30 forward-scored candidates,
> compare +10 session returns by conviction band and set `CONVICTION_SKIP_MAX`
> where the bands actually separate. Until then, 3 is deliberately permissive.

---

## 5. WHAT THIS PROMPT MUST NOT DO

- **Must not compute or restate depth, R:R, or expectancy.** Those are already
  in the input as `PASSED`. Restating them is where hallucination enters.
- **Must not reject on arithmetic.** No gate in §3 is a number comparison.
- **Must not treat a Wyckoff SC/AR/ST match as required.** It is supporting
  evidence only — most valid setups will not show the full sequence.
- **Must not emit a verdict.** Sonnet returns `qualitative_pass` and
  `conviction`; Python assigns TAKE TRADE / WAIT / SKIP (§4.2).
- **Must not silently downgrade WEAK / CONFLICTED / EXTENDED to a fail.** These
  lower conviction and get stated. Only the two structural disqualifiers in
  §4.1 set `qualitative_pass = false`.
- **Must not penalise BLUE_SKY_NO_RESISTANCE.** Price discovery is not weak
  structure.

---

## 6. POST-PARSE VALIDATOR

```python
EPSILON = 0.01

def validate(response: dict, payload: dict) -> ValidationResult:
    # 1. structural disqualifiers must be self-consistent (both directions)
    if response.get("direction_contradiction") is True \
       and response.get("qualitative_pass") is not False:
        return Reject("CONTRADICTION_MUST_FAIL_QUALITATIVE")

    if response.get("volume_signature") == "CONTRADICTS" \
       and response.get("qualitative_pass") is not False:
        return Reject("DISTRIBUTION_MUST_FAIL_QUALITATIVE")

    if response.get("qualitative_pass") is False \
       and not (response.get("direction_contradiction") is True
                or response.get("volume_signature") == "CONTRADICTS"):
        return Reject("FAIL_WITHOUT_STRUCTURAL_DISQUALIFIER")

    # 2. no altered input figures - epsilon tolerance, not exact equality
    for f in ["entry", "sl_anchor", "t1", "t2", "depth_pct", "expectancy_pct"]:
        if response.get(f) is not None:
            if abs(float(response[f]) - float(payload[f])) > EPSILON:
                return Reject("SONNET_ALTERED_INPUT_FIGURE", f)

    # 3. enum and range sanity
    if not 1 <= int(response.get("conviction", 0)) <= 10:
        return Reject("CONVICTION_OUT_OF_RANGE")

    return Accept(response)
```

**Both directions are checked.** The earlier draft caught `SKIP` without a
disqualifier but not a disqualifier returning a pass — the more dangerous of the
two, since it admits a structurally broken setup.

**Epsilon comparison, never `!=`.** A model returning `1084.2` for an input of
`1084.18` is a formatting artefact, not an alteration. Exact equality creates
false-positive retry loops.

### 6.1 Failure fallback — quarantine, never WAIT

```python
on second validation failure:
    verdict = "SKIP"
    flags   = ["NEEDS_MANUAL_REVIEW", "VALIDATOR_FAILED"]
    write to sonnet_failures table with the raw response
```

Falling back to `WAIT` would pollute the watchlist with broken LLM executions
presented as legitimate pullback setups. A failed parse is not a trade signal.

---

## 6.2 PYTHON MERGER — required before UI or DB write

Sonnet's output deliberately contains no price geometry. Something must
reassemble the full trade object, or `ui/watchlist_tab.py` and `scan_history`
will read `None` for `entry`, `sl`, `t1` and fail.

```python
def merge_sonnet_with_gate_payload(gate_payload: dict, sonnet: dict) -> dict:
    verdict = assign_verdict(gate_payload, sonnet)      # section 4.2
    return {
        # authoritative price geometry - from PYTHON, never from the LLM
        **gate_payload,          # entry, sl_anchor, sl_backstop, t1, t2,
                                 # quantity, actual_risk, depth_pct,
                                 # expectancy_pct, entry_zone, pullback_required

        # verdict assigned by Python, not returned by Sonnet
        "verdict":          verdict,
        "size_multiplier":  size_for_conviction(sonnet["conviction"]),

        # qualitative layer
        "conviction":       sonnet["conviction"],
        "resistance_quality":   sonnet["resistance_quality"],
        "volume_signature":     sonnet["volume_signature"],
        "timeframe_agreement":  sonnet["timeframe_agreement"],
        "chase_risk_assessment": sonnet["chase_risk_assessment"],
        "evidence":         sonnet["evidence"],
        "thesis":           sonnet["reasoning"],
        "sonnet_raw":       sonnet,
        "model_id":         MODEL_ID,
    }
```

**Rule: price fields come from `gate_payload` and are never overwritten by
anything in the Sonnet response.** This is what makes the "LLM cannot alter
arithmetic" guarantee hold end to end rather than only at validation time.

### 6.3 Verdict enum

Use `"TAKE TRADE"` (space), matching `scanner/sonnet_scanner.py` normalisation
and the UI. Do not introduce `"TAKE_TRADE"`. The normaliser should accept both
defensively, but the canonical form is the spaced one.

---

## 7. A/B COMPARISON — run before fully committing

Per the earlier agreement: this redesign is significant enough to validate
rather than deploy outright.

```
For 30 trading days, every candidate that passes the Python gates runs
through BOTH:
  (a) this analysis-only Sonnet prompt
  (b) the OLD prompt, on a shadow basis, logged but not acted on

Compare:
  - Verdict agreement rate
  - Where they disagree, which one's TAKE_TRADE candidates performed
    better at +10 sessions (forward-scored)
  - JSON schema conformance / retry rate
  - Reasoning quality (spot-check 20 responses manually)
```

Adopt (a) — this redesign — as primary only if it demonstrates better
selection on the inversion test — TAKE_TRADE win rate exceeding WAIT/SKIP win rate — not on
verdict volume or reasoning fluency alone.

---

## 8. ACCEPTANCE CRITERIA

| # | Criterion |
|---|---|
| S1 | Sonnet never receives a candidate that hasn't passed Python gates |
| S2 | Validator rejects any response that restates an altered input figure |
| S3 | `qualitative_pass = false` only with `direction_contradiction` or `volume_signature == CONTRADICTS` |
| S3b | Validator rejects a disqualifier paired with `qualitative_pass = true` (both directions checked) |
| S4 | WEAK resistance / CONFLICTED timeframe / EXTENDED chase lower conviction but do not fail the candidate |
| S4b | `BLUE_SKY_NO_RESISTANCE` carries no conviction penalty |
| S4c | Merger output contains price geometry from `gate_payload`, never from the Sonnet response |
| S4d | Float comparison uses epsilon 0.01, not exact equality |
| S4e | Verdict enum is `"TAKE TRADE"` with a space, matching `sonnet_scanner.py` |
| S4f | Validation failure quarantines to SKIP + `NEEDS_MANUAL_REVIEW`, never WAIT |
| S5 | chase_risk.flagged alone never triggers SKIP |
| S6 | Two identical inputs produce identical `qualitative_pass`, `conviction` and `direction_contradiction` (temperature=0, provider pinned) — free-text fields may vary |
| S7 | 30-day A/B shows this design's TAKE_TRADE win rate exceeds its WAIT/SKIP win rate |
| S8 | Every field in §2 payload is referenced somewhere in §3 criteria — no orphaned fetches |

---

## 9. BUILD ORDER

```
1. Confirm Batch 1 gates are live and S1 holds (nothing reaches Sonnet unfiltered)
2. Build payload assembler (§2) - quadrant sequence, resistance test history,
   Wyckoff context, timeframe agreement
3. New Sonnet prompt (§3) + validator (§6)
4. Shadow-run old prompt in parallel, logged only
5. 30-day A/B (§7)
6. Cut over based on S7, not on preference
```
