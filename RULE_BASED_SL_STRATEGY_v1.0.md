# RULE-BASED STOP-LOSS STRATEGY — v1.0

**Purpose:** Replace "SL = wherever structure is, size = 1% of capital" with a complete rule system where stop placement, trade selection, sizing, exit triggering, and trailing are each governed by an explicit rule — and trades whose stops are too deep are refused instead of undersized.

**The core diagnosis:** "Max 1% of capital loss" is a position-sizing rule, not an SL strategy. It reacts to wherever the SL lands. Deep structural stops (10–15%) force small quantities (risk cap binds before the ₹2.25L capital cap beyond 6.67% stop distance on ₹15L capital), so even full winners barely move capital — while targets, fixed by real resistance, cannot pay 2R against a deep stop. The fix is a system that controls stop DEPTH at the source and refuses trades that fail the arithmetic.

**Capital model:** ₹15,00,000 total; max position ₹2,25,000 (15%); risk per trade ~1% effective.

---

## THE SEVEN RULES (apply in order)

### Rule 1 — ANCHOR: where the SL lives
- SL anchor = **low of the signal candle** (the institutional / OL candle that triggered the trade) **minus 0.5 × ATR(14)**
- NOT below the entire structure/range. NOT at the obvious swing low (that is where retail stops cluster and get harvested).
- Logic: if price trades below the candle that marked institutional entry, the institution is underwater — the thesis is invalidated. The 0.5×ATR buffer places the anchor beyond the precise tick where hunt wicks reach.
- Bearish trades: mirror (signal candle high + 0.5×ATR).

### Rule 2 — DEPTH FILTER: refuse deep-stop trades
- If (entry − anchor) / entry > **6%** → **SKIP the trade. No exceptions.**
- Logic: beyond ~6.67%, the ₹15K risk cap binds before the ₹2.25L capital cap — the position is structurally starved and cannot pay even when right. 6% leaves margin under that crossover.
- A setup with a deep stop is not a bad setup — it is a bad setup FOR THIS ENTRY PRICE (see Rule 3).

### Rule 3 — ENTRY PROXIMITY: deep stops are an entry-timing problem
- Enter only NEAR the anchor: at the signal candle's close, or on the retest into the signal candle's body (the "deletion"/retest pattern).
- If price has already extended > 6% above the anchor, do not chase. Wait for: (a) a pullback toward the anchor, or (b) a NEW signal candle at a higher level, which resets the anchor.
- Chasing extended moves is what manufactures deep SLs.

### Rule 4 — R:R GATE: the target must pay for the risk
- Target = next real structural resistance (an actual prior level — not an invented multiple of risk).
- Require (target − entry) / (entry − anchor) ≥ **2.0**, else SKIP.
- This converts "targets don't cover losses" from a post-loss discovery into a pre-trade filter.

### Rule 5 — SIZE: quantity from risk, with the cascade buffer
- Quantity = **₹12,000 ÷ (entry − anchor)**, then cap position value at ₹2,25,000.
- Why 12,000 not 15,000: exits are close-confirmed (Rule 6), so actual fills land BEYOND the anchor. Nominal 0.8% risk ≈ 1% effective. Sizing to the full 15K quietly breaches the 1% rule on every stop-out.

### Rule 6 — TRIGGER: touch ≠ exit (anti-hunt cascade)
- Never exit because price touched the anchor. Exit sequence (long):
  1. Price touches/pierces anchor intraday → do nothing; observe.
  2. A **60-minute candle CLOSES below the anchor** → armed; note that hourly candle's low.
  3. A subsequent **30-minute candle CLOSES below that hourly low** → EXIT at that close.
  4. If an hourly candle closes back above the anchor before step 3 → disarm, reset.
- NSE hourly boundaries: 09:15–10:15, 10:15–11:15, …, 15:15–15:30.
- Logic: a resting stop at an obvious level is cheap to hunt (one wick). A sequence of held closes is expensive to fake. Cost accepted: when breakdowns are real, exits land lower than a touch-stop — this is priced into Rule 5's buffer.
- Optional catastrophe backstop: a hard GTT order at anchor − 1.5×ATR (far beyond hunt range) for black-swan gaps only.

### Rule 7 — TRAIL + TIME: stop giving profits back
- At **+1R** open profit (profit = entry − anchor): move SL to entry. The trade can no longer lose.
- Thereafter: trail the anchor to each completed higher swing low − 0.25×ATR; exit only via the Rule-6 cascade on the trailed level.
- Time stop: if +1R is not reached within **10 sessions**, exit flat. Dead capital pays opportunity cost.

---

## WORKED EXAMPLE (both systems, same trade)

Setup: entry ₹1,000, structure low ₹900, institutional signal candle low ₹965, ATR(14) ₹20, next resistance ₹1,100.

| | OLD (structure SL + 1% cap) | NEW (rule card) |
|---|---|---|
| SL | 900 (10% deep) | anchor 965 − 10 = **955** (4.5%) |
| Depth filter | n/a | 4.5% ≤ 6% ✓ pass |
| R:R | 100 ÷ 100 = 1.0 (never checked) | 100 ÷ 45 = 2.2 ✓ pass |
| Quantity | 15,000 ÷ 100 = 150 | 12,000 ÷ 45 = 266 → capped at 225 (₹2.25L) |
| Full win | +₹15,000 | **+₹22,500** |
| Full loss | −₹15,000 | ≈ −₹12,000 (incl. cascade slippage) |
| Breakeven win rate | > 50% | ≈ 35–40% |

Same stock, same target, same 1% philosophy. The entire difference is the anchor location and the refusal rules.

**Honest trade-offs:** tighter anchors are hit more often — expect MORE small stop-outs. Rule 2 will skip trades that then work without you. The system does not promise more winners; it promises losers stay ~1R and winners are 2R+ — the only arithmetic that survives a realistic win rate.

---

## IMPLEMENTATION STEPS

### Phase 0 — Journal diagnostic (one evening, do FIRST)
1. Pull the last 15–20 stopped-out trades from the journal.
2. For each, record: entry, SL used, SL depth %, what price did within 10 bars after the stop hit — (a) reversed and reached the original target zone = hunted, or (b) kept falling = wrong entry.
3. Re-run each trade through Rules 2–4: how many would have been SKIPPED outright?
4. Interpretation: mostly (a) → the cascade (Rule 6) is the money fix; mostly (b) → entry selection is the leak and the scanner work matters more than SL mechanics. The skip-count shows how much loss came from trades that should never have been taken.

### Phase 1 — Manual adoption (immediately, no code)
1. Print the seven-rule card; apply to every new trade.
2. Kite alerts at each position's anchor level (not orders — alerts).
3. On alert: watch the hourly close, then the 30-min sequence per Rule 6 before exiting.
4. Optional GTT catastrophe backstop at anchor − 1.5×ATR.
5. Journal every trade with: anchor, depth %, R:R at entry, rule outcomes (which rules passed/failed/skipped the trade), exit reason (cascade / trail / time / target).

### Phase 2 — App integration (KIRO)
1. **Position-sizing tab update:** inputs = entry, signal-candle low, ATR(14) (auto-fetch), target. Outputs = anchor, depth % with PASS/SKIP flag (Rule 2), R:R with PASS/SKIP flag (Rule 4), quantity per Rule 5. A SKIP verdict is displayed as prominently as a size.
2. **Sonnet deep-dive prompt update:** trade setups must output anchor (signal-candle-based, not structure-based), depth check, R:R check — and must return NO-TRADE when Rules 2 or 4 fail. Add the rule card to the system prompt / RAG knowledge base.
3. **Journal fields:** add anchor, depth_pct, rr_at_entry, exit_reason (cascade/trail/time/target/manual), rules_result JSON.
4. **Live Monitor:** alert states for anchor touch → hourly-close armed → 30-min confirm, per open position (display + notification only; execution stays manual).
5. **Self-learning hook:** exit_reason + rules_result feed personal_edge.md analysis — over time this answers "which rule saves/costs the most."

### Phase 3 — Validation (KIRO backtest, already specified)
1. The Killer Web spec v1.0 dual-arm backtest (Arm A cascade vs Arm B touch-stop on identical entries) IS the formal test of Rules 1+6.
2. Add one run variant: Arm C = full rule card (anchor + depth filter + R:R gate + trail + time stop) so the complete system's expectancy is measured, not just the exit mechanism.
3. Verdict standard: Arm C must beat the old system (structure SL, 1% sizing) on expectancy across the same signal set before the rule card graduates from "adopted on reasoning" to "validated on data."

---

## PARAMETER TABLE (all tunable; these are starting values)

| Parameter | Value | Source |
|---|---|---|
| Anchor buffer | 0.5 × ATR(14) | Ours — beyond hunt-wick range |
| Depth filter | 6% | Derived from ₹15L/1%/15% cap crossover (6.67%) with margin |
| R:R minimum | 2.0 | App's existing standard |
| Risk per trade (nominal) | ₹12,000 | ₹15K effective after cascade slippage |
| Position cap | ₹2,25,000 | Existing app rule |
| Breakeven trigger | +1R | Standard |
| Trail buffer | 0.25 × ATR | Ours |
| Time stop | 10 sessions | Ours — calibrate against journal data |
| Catastrophe backstop | anchor − 1.5 × ATR (GTT) | Optional |

**Status per knowledge-base convention:** Rules 1 and 6 are SOURCE-STATED (Naga Prasad SL document) with our parameters; Rules 2–5, 7 are OURS, derived from the capital model arithmetic. The full system is UNVERIFIED until Phase 3 reports. The "80% stop-hunt avoidance" claim remains unverified marketing.
