# SONNET STAGE 2 — REDESIGN AS PURE ANALYSIS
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

Output: resistance_quality: STRONG | MODERATE | WEAK
If WEAK, this is a flag for the trader, not an automatic SKIP —
Python has already confirmed the expectancy math clears the bar.
```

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

## 4. OUTPUT SCHEMA

```json
{
  "symbol": "UNIMECH",
  "verdict": "TAKE_TRADE | WAIT | SKIP",
  "conviction": 7,
  "direction_contradiction": false,
  "resistance_quality": "MODERATE",
  "volume_signature": "CONFIRMS",
  "timeframe_agreement": "ALIGNED",
  "chase_risk_assessment": "NORMAL_BREAKOUT",
  "evidence": {
    "structure": "...",
    "volume": "...",
    "quadrant_read": "Q3,Q3,Q2,Q2,Q1,Q1,Q3,Q1 - consolidation into breakout",
    "resistance": "..."
  },
  "reasoning": "2-3 paragraphs, no numbers restated from input"
}
```

**Verdict logic — SKIP only on:**
```
direction_contradiction == true
```
Everything else (WEAK resistance, CONTRADICTS volume, CONFLICTED timeframes)
lowers `conviction` and is stated in `evidence`. It does not force SKIP —
Python already confirmed the arithmetic clears the bar; Sonnet's job is to
grade quality, not re-gate.

`WAIT` is issued only when Python already flagged the candidate as failing
expectancy at CMP but qualifying within the pullback window (Batch 1 §2.3
qualifying-entry logic). Sonnet does not invent WAIT verdicts independently.

---

## 5. WHAT THIS PROMPT MUST NOT DO

- **Must not compute or restate depth, R:R, or expectancy.** Those are already
  in the input as `PASSED`. Restating them is where hallucination enters.
- **Must not reject on arithmetic.** No gate in §3 is a number comparison.
- **Must not treat a Wyckoff SC/AR/ST match as required.** It is supporting
  evidence only — most valid setups will not show the full sequence.
- **Must not silently downgrade WEAK/CONTRADICTS/CONFLICTED to SKIP.** These
  lower conviction and get stated. Only direction contradiction skips.

---

## 6. POST-PARSE VALIDATOR

```python
def validate(response, input_payload):
    # Sonnet must not have altered any input figure
    for field in ["entry", "sl_anchor", "t1", "depth_pct", "expectancy_pct"]:
        if field in response and response[field] != input_payload[field]:
            return Reject("SONNET_ALTERED_INPUT_FIGURE", field)

    if response["verdict"] == "SKIP" and not response["direction_contradiction"]:
        return Reject("SKIP_WITHOUT_DIRECTION_CONTRADICTION")

    return Accept(response)
```

Retry once on rejection; fall back to `WAIT` with `conviction: null` and a
`NEEDS_MANUAL_REVIEW` flag — never silently drop the candidate.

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

Adopt (b) as primary only if (a) demonstrates better selection on the
inversion test — TAKE_TRADE win rate exceeding WAIT/SKIP win rate — not on
verdict volume or reasoning fluency alone.

---

## 8. ACCEPTANCE CRITERIA

| # | Criterion |
|---|---|
| S1 | Sonnet never receives a candidate that hasn't passed Python gates |
| S2 | Validator rejects any response that restates an altered input figure |
| S3 | SKIP occurs only with `direction_contradiction: true` |
| S4 | WEAK resistance / CONTRADICTS volume / CONFLICTED timeframe lower conviction but do not force SKIP |
| S5 | chase_risk.flagged alone never triggers SKIP |
| S6 | Two identical inputs produce identical `verdict` and `direction_contradiction` (temperature=0, provider pinned) — free-text fields may vary |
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
