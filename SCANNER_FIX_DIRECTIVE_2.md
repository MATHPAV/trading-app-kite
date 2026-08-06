# SCANNER FIX DIRECTIVE #2 — CHENNPETRO CARD BUGS

**Trigger:** Production Sonnet card for CHENNPETRO (8.0/10, WAIT) exposed five defects.
Reference artifact: the card itself — keep it as a regression fixture (Section 6).
**Prerequisite:** Fix Directive #1 (SONNET_GATE_FIX_DIRECTIVE) is still not fully
deployed — the card says "10% maximum threshold," which is softened-prompt language.
Directive #1 (hard gates, DATA_INSUFFICIENT, corrected prompts, post-validator)
deploys FIRST. Everything below assumes it.

---

## FIX 1 — CANDLE DIRECTION CONTRADICTION (highest priority — money bug)

**Bug:** CHENNPETRO's signal candle was OH (open=high → forced red candle → sellers
in control from tick one), yet the momentum scorer gave 8/10 and the thesis said
"buyers dominated the entire session." An OH candle anchored a LONG setup.

**Root causes and fixes:**

1.1 **Signal-candle selector is direction-blind.** It picked the most recent
institutional candle regardless of direction.
- Rule: for a LONG track (Momentum long / Accumulation), the signal candle MUST be
  OL-class (close > open). For a SHORT thesis, OH-class only.
- If the most recent institutional candle is opposite-direction: it is NOT the
  anchor — it is a red flag. Selector returns `signal_candle: null,
  contradiction_candle: {date, type}` instead.

1.2 **Body ratio is unsigned.** `|close−open|/(high−low)` scores a conviction-red
candle as "strong body."
- Add `candle_direction: BULLISH|BEARISH` alongside body_ratio everywhere body_ratio
  is passed or displayed. Narrative text must agree with direction (a red candle can
  never be described as buyer dominance).

1.3 **Scorer awards setup points for opposite-direction candles.**
- code_scorer: setup/institutional-candle points on the long tracks require
  candle_direction = BULLISH. An OH candle on a long track scores 0 setup points AND
  sets `direction_contradiction: true`.

1.4 **Contradiction is a critical flag downstream.**
- If `direction_contradiction: true` reaches Sonnet: prompt instruction — "A
  bearish institutional candle against a long thesis is a distribution warning
  (gap-up open=high that fades = classic distribution footprint). Verdict SKIP
  unless a NEWER bullish signal candle exists."
- Post-validator: TAKE TRADE with direction_contradiction = true → override to
  SKIP, log `gate_violation: direction_contradiction`.

1.5 **Gap context recorded.** Pass `gap_pct_at_open` and `day_change_pct` with the
signal candle. A +7.49% day-change on a red candle (huge gap, all-day fade) is
distribution mechanics — the narrative and Haiku evidence both need the gap number
to see it.

---

## FIX 2 — TARGET (T1) SELECTION

**Bug:** T1 = 1249 with entry 1243.9 → R:R 0.03. "Nearest resistance" selected the
level being broken. Every breakout will show absurd R:R under this selector.

**Rules:**
2.1 T1 = nearest resistance at distance ≥ max(1 × ATR14, 2% of entry). Levels inside
that band are skipped (a level being broken is the trade's trigger, not its target).
2.2 A broken resistance (price closed above it on the signal candle) is reclassified
as support, never as T1.
2.3 At all-time/52-week highs with no structural level above: T1 = entry + 2 ×
(entry − sl), labeled `"t1_basis": "projected_2R_no_structure"`. Structural levels
when they exist; projection only when they don't, and always labeled.
2.4 R:R gate always evaluates against the selected T1 under these rules.

---

## FIX 3 — WAIT ZONES MUST PASS THE GATES THEY WAIT FOR

**Bug:** Card's suggested pullback entry 1131: depth (1131−1070.67)/1131 = 5.3% ✓
but R:R to T1 1249 = 118.33/60.33 = 1.96 — fails 2.0. The WAIT zone itself doesn't
qualify; it is a deferred SKIP.

**Rules:**
3.1 Any WAIT verdict must include `entry_zone: [low, high]` and gate math at the
zone's WORST edge (highest entry): depth and R:R with the re-selected T1 (Fix 2).
3.2 Post-validator recomputes both at the worst edge. Fail → downgrade WAIT → SKIP,
log `wait_zone_invalid: true` with the numbers.
3.3 Prompt: Example 3 in CORRECTED_SCANNER_PROMPTS already demonstrates passing
math at the stated zone — that is the required form.

---

## FIX 4 — RISK RUBRIC REPLACEMENT

**Bugs in current rubric:** counts gate-failures (depth > 6%, R:R < 2) as risk
factors although gates already exclude them; "wide SL" and "extended from anchor"
are the same measurement counted twice; the decrease-risk list affects nothing;
unconditioned "volume surge decreases risk" contradicts VSA (this card: 5.88x
volume on a distribution candle narrated as institutional interest); heuristic
factors weigh the same as arithmetic ones.

**Replacement (drop into Sonnet prompt verbatim):**

POST-GATE RISK FACTORS (grade only trades/setups that passed the hard gates):
CRITICAL (any one → HIGH, and for direction contradiction → SKIP per Fix 1):
- direction_contradiction = true
- Day move > 5% (chase risk)
- Known event (results/board meeting) within 3 sessions
STANDARD (+1 each):
- Volume surge with weak close (close in bottom two-thirds of range) or occurring
  AT resistance
- Depth in the upper band (5–6%)
- t1_basis = projected (no structural target)
HEURISTIC (max +1 combined, regardless of how many fire):
- Sector context negative (Lagging/Weakening)
- Higher-timeframe regime disagreement
CLASSIFICATION: LOW = 0 | MEDIUM = 1–2 | HIGH = ≥3 or any critical.
Volume surge WITH strong close at/near support is risk-NEUTRAL here — it is already
rewarded in the code score; do not double-count it as risk reduction.

---

## FIX 5 — DEPLOYMENT CONFIRMATION (Directive #1 closure)

5.1 Deploy CORRECTED_SCANNER_PROMPTS (hard gates, no 10% band, DATA_INSUFFICIENT,
verified few-shots). The CHENNPETRO card's "10% threshold" text is the detection
signature of the old prompt — after deployment, that phrase must not be producible.
5.2 Deploy the post-validator (recompute depth/R:R/size from returned JSON; override
violations; log gate_violation). Fixes 1.4 and 3.2 extend it.
5.3 Invalidate the 55 TAKE TRADE rows produced under quota language (same treatment
as the 68 SKIPs): `invalidated = true`, excluded from Act tab and self-learning.
5.4 Rewrite changelog Principle 3 to: "An LLM must never convert missing inputs into
a verdict. Missing data → DATA_INSUFFICIENT. Gates evaluate provided numbers; they
have no default direction."

---

## 6 — REGRESSION FIXTURES (add to test suite)

F1. CHENNPETRO replica: OH signal candle, long track, CMP 1243.9, anchor 1070.67 →
assert: signal_candle null + contradiction flag; scorer setup points 0; if forced to
Sonnet, verdict SKIP; post-validator overrides any TAKE TRADE.
F2. Breakout target: entry 1243.9, resistances [1249, 1350], ATR 25 → assert T1 =
1350 (1249 inside the 1×ATR/2% band).
F3. All-time high: no resistance above → assert T1 = entry + 2×risk with
t1_basis = projected_2R_no_structure.
F4. WAIT zone worst-edge: zone [1131, 1160], anchor 1070.67, T1 1350 → depth at 1160
= 7.7% → assert downgrade WAIT→SKIP with wait_zone_invalid.
F5. Signed body: red candle body_ratio 0.875 → assert candle_direction BEARISH and
zero long-track setup points.
F6. Prompt audit: deployed Sonnet prompt contains "6.0%" and "2.0" gates, contains
"DATA_INSUFFICIENT", does NOT contain "10%", "6-8%", "1.5-2.0", or "should get
TAKE TRADE".

## ACCEPTANCE
- All six fixtures pass. Re-scan produces no card mixing an OH signal with a bullish
thesis; no T1 inside the minimum-distance band; every WAIT shows passing math at its
zone's worst edge; risk labels use the post-gate rubric.
- Decision log entries: direction-consistency rule, T1 minimum distance, WAIT-zone
validation, rubric replacement — all recorded with today's date.
