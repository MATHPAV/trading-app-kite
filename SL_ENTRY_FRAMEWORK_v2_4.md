# RULE-BASED SL & ENTRY FRAMEWORK — v2.4

**Supersedes v1.0 (7-rule framework), v2.0 and v2.1-draft.**

> **v2.1 correction — read this first.**
> v2.0 retained the 2.0 R:R gate from v1.0 and only fixed its ordering. Combined
> with v2.0's own 6–10% stop band, that requires T1 at 12–20%. The observed
> median T1 is **6.96%** and the best-performing exit band is **5–8%** — so v2.0
> as written would have rejected substantially the entire strategy. Rule 4 is
> replaced with an expectancy gate. Rule 7 gains a 5-session checkpoint.
**Basis for revision:** 43 closed trades, 2026-02-11 → 2026-08-11.
**Date:** 2026-08-16

---

## CORE PHILOSOPHY (unchanged)

Control stop depth at the source and refuse trades where the risk arithmetic
does not pay at least 2:1. Deterministic rules, not judgement at the moment of
entry.

**What changed in v2.0:** the depth filter was inverted, position sizing was
found not to be running, and the exit cascade was given a bounded tail. The
philosophy is intact; three rules were fighting it.

---

## SUMMARY OF CHANGES

| Rule | v1.0 | v2.0 | Reason |
|---|---|---|---|
| 1 Anchor | — | unchanged | Sound |
| **2 Depth** | skip if >6%, hard limit 10% | **band: accept 6–10%, reject both tails** | 6–10% band returned +₹43,909 at 91% WR; v1.0 rejected it |
| 3 Proximity | — | unchanged | Sound |
| **4 Gate** | R:R ≥2.0, "min 1.5 acceptable" | **expectancy gate, R:R ratio test removed** | 2.0 R:R with a 6–10% stop demands a 12–20% target; actual best band is 5–8% |
| **5 Sizing** | ₹12,000 / depth, cap ₹2.25L | **same formula, staged risk budget** | Formula was correct but not running — actual median risk ₹4,238 |
| **6 Trigger** | cascade, optional backstop | **cascade retained, backstop MANDATORY at 1.5× planned risk** | Overshoot ran 3.2–3.4× planned on the three worst losses |
| **7 Trail/time** | breakeven, trail, 10-session time stop | **+ 5-session progress checkpoint** | Day 5 is the midpoint of a 9–10 session target cycle |
| **8 Concurrency** | — | **NEW** | Peaked at 18 open vs a 4–5 intent |
| **9 Event blackout** | — | **NEW** | Earnings-window entries = 32% of gross loss |

---

# THE RULES

## Rule 1 — Anchor · unchanged

**Placement:** `SL Anchor = Signal Candle Low − 0.5 × ATR(14)`

**Fallback priority** when no signal candle low exists:
1. Nearest pivot support − 0.5 × ATR(14)
2. Recent 5-bar swing low − 0.5 × ATR(14)

**Logic:** if price trades below the candle that marked institutional entry, the
thesis is invalidated. The 0.5×ATR buffer clears normal wick hunts.

**Direction consistency:** OL = bullish, OH = bearish. The signal candle
direction must match the trade thesis end to end.

---

## Rule 2 — Depth Band · REVISED

```
depth = (Entry − SL Anchor) / Entry

REJECT if depth < 3%      → whipsaw zone, avg R −0.12
REJECT if depth > 10%     → structure not cleanly defined, WR 44%
PREFER 6% ≤ depth ≤ 10%   → expectancy gate at standard bar (+2.0%)
ALLOW  3% ≤ depth < 6%    → expectancy gate at raised bar (+3.0%)
```

> **Softened from a hard band in v2.1.** Three explanations fit the 6–10% result
> equally: wide stops survive noise; setups needing wide stops were structurally
> better and width is incidental; or 11 trades in one quarter. The trader's own
> account of entry decisions cites volume character, pattern break, level break
> and consolidation — **stop width is not among them**, which is mild evidence
> for the second. The 3–6% band was mediocre (67% WR, avg R +0.14) but not
> negative; hard-rejecting it on n=11 is more confidence than the evidence
> supports, and contradicts the evidence lifecycle below.
>
> **Falsification test, stated before results arrive:** if `SHAKEOUT_THEN_RUN`
> rate is flat across depth bands after 100+ cohort signals, width is not causal.
> Revert to a wide filter (reject only >12%) and let the expectancy gate work
> alone.

### Why the v1.0 rule was inverted

| Band | n | Win rate | P&L | Avg R |
|---|---|---|---|---|
| <3% | 11 | 55% | +₹8,484 | **−0.12** |
| 3–6% | 12 | 67% | +₹7,394 | +0.14 |
| **6–10%** | **11** | **91%** | **+₹43,909** | **+0.78** |
| >10% | 9 | 44% | −₹18,520 | −0.18 |

v1.0 would have allowed 23 trades returning ₹15,878 and rejected 20 returning
₹25,389 — discarding the 6–10% band that produced more than the entire net P&L.

### Why the v1.0 rationale was arithmetically wrong

v1.0 argued that beyond 6%, *"position size becomes structurally starved…
impossible for standard targets to yield a 2R payout."*

Under Rule 5, quantity is derived from risk, so **rupee risk is constant
regardless of depth, and R is defined by the stop.** A 2R target pays ₹24,000
whether the stop is 3% or 9%. Depth cannot starve the payout.

The ₹2.25L position cap binds in the opposite direction — below **5.33%** depth:

| Depth | Position value | After cap | Actual risk |
|---|---|---|---|
| 2% | ₹600,000 | ₹225,000 | ₹4,500 |
| 3% | ₹400,000 | ₹225,000 | ₹6,750 |
| 4% | ₹300,000 | ₹225,000 | ₹9,000 |
| 5.33% | ₹225,141 | ₹225,000 | ₹11,992 |
| 6–10% | ≤₹200,000 | uncapped | **₹12,000** |

v1.0 confined trades to the region where the cap truncates risk — the tighter
the stop, the less risked. **Adopting the 6–10% band removes the cap conflict
entirely:** at 6% the position is ₹200,000 and at 10% it is ₹120,000, both under
the cap. Rules 2 and 5 stop fighting.

### Interpretation caveat

`UNVERIFIED — n=11 in the winning band.` The band may reflect setup quality
rather than stop width; correlation is not established as causal. What *is*
established is that the v1.0 rationale is arithmetically false and the v1.0
threshold rejected the better-performing trades. Re-derive the band boundaries
at n≥25 per band.

---

## Rule 3 — Entry Proximity · unchanged

- Enter at signal candle close, or on a retest into the candle body.
- Do not chase moves extended >6% above the anchor. Wait for a pullback or a
  fresh signal candle.

---

## Rule 4 — Expectancy Gate · REPLACES THE R:R GATE

### The strategy this gate must serve

Measured from 43 closed trades:

| Exit band | n | P&L | Median sessions |
|---|---|---|---|
| 0–3% | 5 | ₹5,468 | 14 |
| 3–5% | 7 | ₹24,226 | 10 |
| **5–8%** | **9** | **₹53,432** | **8** |
| 8–12% | 5 | ₹36,625 | 22 |
| >12% | 2 | ₹12,870 | 6.5 |

The 5–8% band is the largest P&L bucket and the fastest cycle. Median T1 as
actually set across the book is **6.96%**. This is a velocity strategy: take
5–8% in 8–10 sessions, release the capital, re-enter on the next setup.

### Why the ratio gate was wrong

Stop band 6–10% (Rule 2) **and** R:R ≥ 2.0 **and** target 5–8% are mutually
incompatible. Any two can hold; not all three.

```
stop 8%  ×  R:R 2.0  →  target 16%     (never set in practice)
target 7%  /  stop 8%  →  R:R 0.88     (fails a 2.0 gate outright)
```

### Why R:R 0.88 still works — the edge is win rate

| Stop band | Win rate | Median winner return | Median sessions |
|---|---|---|---|
| <3% | 50% | 6.09% | 9 |
| 3–6% | 67% | 5.31% | 15.5 |
| **6–10%** | **91%** | **7.02%** | **9.5** |
| >10% | 44% | 5.78% | 3 |

The wide stop *buys* the win rate — it gives the position room to survive noise
while a 5–8% target is collected. Expectancy check on the 6–10% band:

```
0.91 × 0.88R − 0.09 × 1.0R = +0.71R
```

against an observed +0.78R avg R for that band. **Low reward-to-risk, high win
rate.** The R:R ratio is the wrong instrument for this strategy.

### The gate

```
expectancy_pct = (WR × target_pct) − ((1 − WR) × stop_pct) − cost_pct

WR       = current measured win rate, trailing 25 trades, NOT the band figure
cost_pct = 0.24% regulatory + slippage tier (SL_ENTRY §Rule 5 / cohort spec)

ACCEPT if expectancy_pct > 2.0%
```

Target must still sit at a **prior structural resistance level**, and the stop is
still set first per Rules 1–2. The stop is never tightened to improve the
arithmetic — that constraint from v2.0 is retained; only the ratio test is gone.

### Win rate becomes the critical monitored metric

At 7% target on an 8% stop the strategy is sensitive to win rate, not to R:R:

*Computed, not estimated. Target 7%, stop 8%, round-trip cost 0.60%.*

| Win rate | Expectancy per cycle | × 6 cycles / 60 sessions |
|---|---|---|
| 91% | +5.05% | +30.3% |
| 75% | +2.65% | +15.9% |
| 70% | +1.90% | +11.4% |
| **65%** (measured) | **+1.15%** | **+6.9%** |
| 60% | +0.40% | +2.4% |
| 55% | −0.35% | −2.1% |

> **Correction note.** An earlier draft of this table overstated every row except
> the first (70% shown as +2.50%, 65% as +1.65%, 60% as +0.80%, 55% as +0.05%).
> The figures above are computed. At the measured 65% win rate the edge is
> **+1.15% per cycle, not +1.65%** — a third smaller than first stated.

### Cost sensitivity — this determines whether the strategy works

A velocity model pays round-trip costs six times per 60 sessions where a swing
model pays twice. With a per-cycle edge near +1.15%, cost is not a rounding
error.

| Round-trip cost | Breakeven WR | 60% WR yields | Share of gross edge consumed @65% |
|---|---|---|---|
| 0.24% (regulatory only) | 54.9% | +0.76% | 14% |
| 0.60% (current assumption) | 57.3% | +0.40% | 34% |
| **1.04% (small-cap slippage)** | **60.3%** | **−0.04%** | **59%** |

Gross edge at 65% WR is 1.75%. Cost consumes between 14% and 59% of it depending
on which slippage tier is real — and `SLIPPAGE_SOURCE` is currently `ASSUMED`.

Your largest losses were in small and mid caps (INDSWFTLAB, HIRECT, RICOAUTO,
V2RETAIL). If real slippage is 0.4% per side, **a 60% win-rate floor is a
breakeven floor**, and the strategy would be trading for nothing while appearing
to have an edge.

> **Highest-priority open item in the whole rule set:** measure slippage from
> `planned_entry` vs `actual_entry` and `planned_sl` vs `actual_exit` across
> closed trades, per liquidity tier. Until then every figure on this page carries
> an unverified component.

### Win-rate floor — computed, not fixed

```
breakeven_wr = (stop_pct + cost_pct) / (target_pct + stop_pct)
floor_wr     = breakeven_wr + 5 percentage points
```

| Cost tier | Breakeven | Floor |
|---|---|---|
| 0.24% | 54.9% | **60%** |
| 0.60% | 57.3% | **62%** |
| 1.04% | 60.3% | **65%** |

The floor is **not a fixed 60%**. It must be recomputed from live cost inputs, or
it silently becomes wrong the moment the slippage measurement lands.

**Hard monitoring rule:** if trailing-25 win rate falls below the computed floor,
halt new entries and re-derive before continuing. Win rate replaces R:R as the
primary health metric of the system.

`UNVERIFIED — 91% rests on n=11, one observation window.` Always use the
trailing-25 measured win rate in the gate, never the band figure.

---

## Rule 5 — Position Sizing · FORMULA UNCHANGED, ENFORCEMENT ADDED

```
Quantity        = floor(RISK_BUDGET / (Entry − SL Anchor))
Position value  = Entry × Quantity
Constraint      = Position value ≤ ₹2,25,000   (15% of ₹15L)
```

Risk budget is the **input**. Quantity is the **output**. Deployed capital is
the residual, never the starting point.

### The rule was not running

| | Rule 5 | Actual |
|---|---|---|
| Median deployed | up to ₹225,000 | **₹76,379** |
| Median risk | ₹12,000 | **₹4,238** |

Check: ₹76,379 × 5.64% median depth = **₹4,305** against an observed median risk
of ₹4,238. The match is exact — positions were sized to a ~₹77,000 ticket with
risk falling out as a by-product. Coefficient of variation confirms it: deployed
capital 0.37, rupee risk 0.74.

### Staged risk budget

Expectancy is **+0.20R** across 43 trades. Sizing amplifies whatever expectancy
exists; at +0.20R that is mostly variance. Do not jump straight to ₹12,000.

| Stage | Risk budget | Advance when |
|---|---|---|
| **1 (now)** | **₹6,000** (0.40%) | 25 trades under v2.0 with expectancy > +0.5R |
| 2 | ₹9,000 (0.60%) | a further 25 trades holding > +0.5R |
| 3 | ₹12,000 (0.80% nominal) | sustained |

Stage 1 is already a 1.4× increase on the current ₹4,238 median. `UNVERIFIED —
staging is judgement; the trigger metric (expectancy > +0.5R over 25 trades) is
the part that matters.`

---

## Rule 6 — Exit Trigger · CASCADE RETAINED, BACKSTOP MANDATORY

### The cascade (unchanged in mechanics)

1. Intraday touch or pierce of the SL anchor → **observe, do not exit**
2. A 60-minute candle **closes** below the anchor → arm; record that hourly low
3. A subsequent 30-minute candle **closes** below that hourly low → **EXIT**
4. An hourly close back above the anchor before step 3 → **disarm**

### Catastrophe backstop — now MANDATORY, and repositioned

```
GTT hard stop placed at entry, at the price where
loss = 1.5 × planned rupee risk

backstop_price = Entry − 1.5 × (Entry − SL Anchor)
```

v1.0 marked this optional and placed it at `anchor − 1.5 × ATR`, which floats
with volatility and can sit far below. v2.0 defines it in **R terms**, so the
tail is bounded at a known multiple of what was risked.

### Why this changed

| Trade | Planned risk | Realised | Overshoot |
|---|---|---|---|
| RAMCOSYS | 4.89% | −15.60% | **3.2×** |
| ZEEL | 3.88% | −12.62% | **3.3×** |
| CHENNPETRO | 2.69% | −9.03% | **3.4×** |

v1.0's note said ₹12,000 nominal risk *"provides a buffer for close-confirmation
slippage so effective risk remains ~1%"* — a buffer sized for ~25% overshoot.
Measured overshoot was **220–240%**.

Applying a 1.5× backstop to every breached stop in the book:

| Trade | Actual | Capped | Recovered |
|---|---|---|---|
| RAMCOSYS | −₹12,680 | −₹5,961 | **+₹6,719** |
| CHENNPETRO | −₹9,651 | −₹4,320 | **+₹5,331** |
| ZEEL | −₹8,664 | −₹3,996 | **+₹4,668** |
| CARYSIL | −₹4,141 | −₹4,080 | +₹61 |
| **Total** | | | **+₹16,779** |

Net P&L on the same 43 trades: **₹41,267 → ₹58,046**, with the anti-hunt cascade
fully intact. Only 4 of 15 losses are touched — the backstop binds exactly where
the cascade ran away and nowhere else.

### Operational limit — read with Rule 8

The cascade requires monitoring 60-minute and 30-minute closes on every open
position. With 18 positions open (19 June 2026) that is not executable, and the
observed failure mode was seven positions liquidated in one session on 8 July
for **−₹26,001**. Rule 6 is only operable within Rule 8's concurrency cap.

### Open item

`UNVERIFIED` — whether RAMCOSYS, CHENNPETRO and ZEEL **gapped through** the
anchor or **walked down** through it is unresolved. If they gapped, the cascade
is not at fault and the backstop still limits the damage. If they walked, the
cascade held through a controlled decline and the case for the backstop is
stronger still. Resolve via the attribution run; the backstop is correct either
way.

---

## Rule 7 — Trailing, Checkpoint & Time Stop · REVISED

- **Breakeven:** move SL to entry once +1R open profit is reached.
- **Trailing:** trail the anchor behind completed higher swing lows − 0.25 × ATR.

### 5-session progress checkpoint · NEW

A 5–8% target over 8–10 sessions makes session 5 the midpoint. Every open
position is evaluated there.

```
progress = current_return_pct / target_return_pct

progress >= 0.50   → ON TRACK   hold, no action
0 < progress < 0.50 → LAGGING    review
progress <= 0       → STALLED    review, bias to exit
```

The checkpoint **surfaces**, it does not decide. Review payload:

| Input | Question it answers |
|---|---|
| Volume trend since entry | Is participation building or drying? |
| `quadrant_sequence` since entry | Q4 appearing after an advance = distribution |
| 20-EMA still holding? | Structure intact? |
| Days to results | Event risk inside the remaining window? |
| Sessions remaining to time stop | How much runway is left? |

Exit at a checkpoint is discretionary and must be logged with a reason (see
`personal_edge.md` B2). Reasons are aggregated so that expensive reads are
distinguishable from skilled ones.

### Time stop

Exit flat if +1R is not reached within **10 trading sessions**.

The checkpoint at session 5 and the hard stop at session 10 form one structure:
half-time review, full-time whistle.

### Flag — verify before relying on the time stop

Winners held beyond ~10 sessions produced **₹65,645 — 49% of gross profit**:

| Trade | Hold (days) | P&L |
|---|---|---|
| SBI | 91 | +₹15,200 |
| LUMAXTECH | 71 | +₹10,060 |
| BHARAT FORGE | 48 | +₹7,440 |
| UNIMECH | 50 | +₹6,239 |

These may have reached +1R inside 10 sessions and then run, in which case the
time stop never fires and there is no conflict. **Do not change the rule** —
verify with price paths first. `[NEEDS-PRICE]`

**Re-entry is explicitly permitted.** A position closed at target or time stop
may be re-entered on a fresh qualifying signal in the same stock. The velocity
model depends on it: 5–8% captured repeatedly beats one position held through a
full cycle, provided win rate holds above 60%.

---

## Rule 8 — Concurrency Cap · NEW

```
REJECT all new entries when open_positions >= 5
```

| Month | Max concurrent | Max deployed |
|---|---|---|
| May 2026 | 10 | ₹841,264 |
| **Jun 2026** | **18** | ₹1,476,218 |
| Jul 2026 | 12 | ₹1,114,266 |
| Aug 2026 | 6 | ₹639,083 |

70 of 182 days ran more than 5 open positions.

**Mechanism this prevents.** On 8 July 2026, seven positions were closed in one
session for **−₹26,001** — 63% of that month's loss. Entry dates spanned four
weeks and holds ranged 7 to 36 days, so the exits shared no thesis. Beyond ~5
positions the book stops being managed position-by-position and gets cleared in
aggregate under stress.

Rule 6's cascade is unmonitorable above this cap. The two rules are a pair.

---

## Rule 9 — Event Blackout · NEW

```
days_to_results = next_results_date − entry_date

DEFER if days_to_results <= 15 sessions
    → queue for automatic re-evaluation the session after results publish
```

Deferral rather than rejection: post-results setups carry a real volume
signature rather than an anticipatory one, which is the condition VSA analysis
assumes.

| Trade | Entered | Dead | Planned risk | Realised |
|---|---|---|---|---|
| RAMCOSYS | 20 Jul | 27 Jul | 4.89% | −15.60% |
| CHENNPETRO | 23 Jul | 24 Jul | 2.69% | −9.03% |
| MANKIND | 31 Jul | 4 Aug | 5.36% | −6.72% |

**−₹29,371 = 32% of gross loss.** CHENNPETRO was entered at all-time high the
day before results and was dead in one session.

15 sessions is chosen to exceed the 13-session median winning hold. A resting
stop does not protect against a gap; the calendar removes the exposure and the
backstop caps everything else.

**Secondary control:** if a results date is published or revised *after* entry
and falls within 5 sessions, trim 50% and set a hard time-stop at the session
before the announcement.

---

## Rule 10 — Drawdown Circuit Breaker · NEW

```
month_pnl_pct = calendar-month realised P&L / capital
peak_dd_pct   = (cum realised P&L − peak cum P&L) / capital
dd            = min(month_pnl_pct, peak_dd_pct)

dd <= −2.0%                                → halve risk budget
dd <= −3.0%  AND market regime NOT bearish → HALT new entries
dd <= −3.0%  AND market regime IS bearish  → halve risk budget, keep trading
dd recovers above −1.5%                    → resume full size
```

**Halt applies to new entries only.** Open positions keep their GTTs, targets and
session-5 checkpoints. Nothing is force-closed.

### Why both measures

Calendar month is what the trader experiences and therefore follows; peak-to-peak
catches slow bleeds that straddle a month boundary. Either firing is sufficient.

### Why regime-conditional

Down 3% while Nifty is down 5% is beta — setups are fine, the tide is out.
Down 3% while Nifty is up 2% means the process has stopped working. Only the
second warrants stopping.

### Calibration and verification

Worst observed drawdown: **−₹49,640 (−3.31% of ₹15L)**, bottoming 2026-07-27
from a peak of ₹55,598. Reached once in six months.

**Tested against the record — the rule helps, it does not block recovery.**
First breach 27 Jul. Of the six trades producing August's +₹35,308, **five were
entered before the breach** (+₹42,348) and are untouched by a new-entry halt.
The one trade entered after was MANKIND at −₹7,040. **Net effect: +₹7,040.**

The intuition that a halt would have prevented the recovery is the reverse of
what the data shows — and it is precisely the intuition that causes circuit
breakers to be overridden at the worst moment.

### No consecutive-loss trigger

Four consecutive losses is expected roughly every 100 trades at 65% WR
(0.24 occurrences per 25 trades; observed max streak was 4). Triggering on streak
count teaches fear of normal variance — the same instinct producing 46% target
capture. Drawdown weights magnitude; streaks do not.

### Known limitation — this is a backstop, not a defence

The breaker measures *realised* P&L and therefore fires after the damage.
Drawdown was already −₹26,001 on 8 Jul and −₹36,960 on 24 Jul before triggering
on 27 Jul; RAMCOSYS, ALKYLAMINE and CHENNPETRO had all been entered and lost.

The preventive rules are **Rule 9** (earnings blackout, −₹29,371 of avoidable
loss) and **Rule 8** (concurrency cap, the −₹26,001 cluster). Rule 10 is the
floor under whatever they miss.

---

# PARAMETER SUMMARY

| Parameter | v1.0 | v2.0 | Tag |
|---|---|---|---|
| Anchor buffer | 0.5 × ATR(14) | 0.5 × ATR(14) | unchanged |
| Depth hard minimum | — | **3.0%** | `MEASURED` |
| Depth preferred band | — | **6.0–10.0%** (raised bar outside) | `UNVERIFIED` n=11 |
| Depth maximum | 6.0% (skip) / 10% (hard) | **10.0%** | `MEASURED` |
| Entry gate | R:R ≥ 2.0 | **expectancy > +2.0% per trade** | `MEASURED` |
| Target zone | — | **5–8%** (structural level required) | `MEASURED` |
| Win-rate floor | — | **computed from cost tier (60–65%)** | `MEASURED` |
| Risk budget | ₹12,000 | **₹6,000 → ₹9,000 → ₹12,000** | `UNVERIFIED` staging |
| Max position value | ₹2,25,000 | ₹2,25,000 | unchanged |
| Catastrophe backstop | optional, anchor − 1.5×ATR | **mandatory, entry − 1.5 × planned risk** | `MEASURED` |
| Breakeven trigger | +1R | +1R | unchanged |
| Progress checkpoint | — | **session 5** | `MEASURED` |
| Time stop | 10 sessions | 10 sessions | `[NEEDS-PRICE]` |
| Max concurrent positions | — | **5** | `MEASURED` |
| Drawdown warn / halt | — | **−2% / −3%** (regime-conditional) | `MEASURED` |
| Drawdown resume | — | **above −1.5%** | `UNVERIFIED` |
| Event blackout | — | **15 sessions, defer** | `MEASURED` |

---

# COMBINED EFFECT ON THE 43-TRADE RECORD

Individually verified, not additive — the sets overlap.

| Change | Effect |
|---|---|
| Rule 6 mandatory 1.5R backstop | +₹16,779 |
| Rule 9 event blackout (3 trades removed) | +₹29,371 |
| Rule 2 band (keeps 6–10%, drops <6% and >10%) | reshapes the book toward the +₹43,909 band |
| Rule 5 enforced at stage 1 (₹6,000) | ~1.4× on all outcomes, gains and losses |
| Rule 4 expectancy gate | admits the 5–8% target band that a 2.0 R:R gate would have rejected |

Rule 8 is not quantifiable trade-by-trade but prevented the −₹26,001 cluster.

---

# IMPLEMENTATION NOTES

1. **Rules 2, 4, 8, 9 belong in the filter layer, pre-AI.** Deterministic
   rejections cost nothing and reduce scan volume.
2. **Rule 5 must compute quantity from risk.** The current ticket-sizing
   behaviour is the entire 3.5× undersizing.
3. **Rule 6's backstop GTT is placed at entry**, same session, not later.
4. **Log every rejection** with symbol, rule fired, and the triggering value.
   Rejected setups are currently invisible, so a mis-calibrated gate would never
   be detected.
5. **Expect materially fewer trades.** Rules 2, 4 and 9 together would have
   removed a large share of the historical book. That is the intent.

---

# EVIDENCE STATUS — READ BEFORE TREATING ANY RULE AS SETTLED

**Every rule in this document is `OBSERVED`, not validated.**

All of it derives from a single 43-trade window (Feb–Aug 2026) in one market
regime. Twenty-five observations from one window is one observation of one
window — not twenty-five independent facts. Repetition means the pattern
reappears in *independent* windows with the same sign.

| Stage | Requirement | May be used as |
|---|---|---|
| **OBSERVED** | Seen in one window. Any n. | Provisional guidance. Never a hard gate in code. |
| **CANDIDATE** | n ≥ 25 weighted, ≥ 2 independent windows, stable direction | Scan context, soft weighting |
| **VALIDATED** | n ≥ 25, ≥ 4 windows, ≥ 2 regimes, T1-corroborated | Hard rule in filter-layer code |
| **CONTRADICTED** | Sign flips in a later window | Demote immediately; log the reversal |

Current status of every rule here:

| Rule | Evidence | n | Windows | Stage |
|---|---|---|---|---|
| 2 · depth band 6–10% (preference) | closed trades | 11 | 1 | OBSERVED |
| 4 · expectancy gate | closed trades | 43 | 1 | OBSERVED |
| 4 · win-rate floor | closed trades | 43 | 1 | OBSERVED |
| 5 · staged risk budget | judgement | — | — | OBSERVED |
| 6 · 1.5× backstop | breached stops | 4 | 1 | OBSERVED |
| 7 · session-5 checkpoint | judgement on cycle length | — | — | OBSERVED |
| 8 · concurrency cap 5 | one cluster event | 1 | 1 | OBSERVED |
| 9 · event blackout | earnings losses | 3 | 1 | OBSERVED |
| 10 · drawdown breaker | one drawdown event | 1 | 1 | OBSERVED |

**Nothing here is VALIDATED. Nothing should be, yet.**

### What OBSERVED means in practice

Use them — they are the best available estimate and materially better than the
judgement-only rules they replace. But:

- expect them to move as windows accumulate
- do not defend them when new data contradicts them
- do not let them harden into settled fact once their origin is forgotten

The failure mode this prevents: the 6–10% band gets retagged as verified, its
n=11 origin is forgotten, and two years later good setups are being rejected by a
small-sample artefact with no memory that it was ever provisional.

### Contradiction handling

A **sign reversal** in a later window demotes a rule immediately — a flip is
stronger evidence of noise than a gradual decline. Log the reversal with both
windows so the reasoning survives.

---

# DECISION LOG

| # | Decision | Evidence |
|---|---|---|
| 1 | Depth becomes a band, not a ceiling | 6–10% band: n=11, WR 91%, +₹43,909; both tails negative on avg R |
| 2 | v1.0 depth rationale rejected as arithmetically false | Rule 5 holds rupee risk constant; R is defined by the stop |
| 3 | ₹2.25L cap conflict resolved by the band itself | Cap binds below 5.33% depth; the 6–10% band never touches it |
| 4 | 1.5 R:R fallback deleted | Median achieved 1.16; 17 of 39 had targets inside their stops |
| 5 | R:R ordering made explicit | corr(R:R, depth) = −0.72; the gate is satisfiable by tightening |
| 6 | Risk budget staged, not stepped to ₹12,000 | Expectancy +0.20R at n=43 is mostly variance |
| 7 | Backstop mandatory and expressed in R | Overshoot 3.2–3.4× planned; ₹16,779 recoverable |
| 8 | Concurrency cap added | 18 peak vs 4–5 intent; 8 July cluster −₹26,001 |
| 9 | Event blackout defers rather than rejects | Post-results volume signature is real, not anticipatory |
| 10 | Time stop unchanged pending price paths | 49% of gross profit came from holds beyond 10 sessions |
| 11 | **R:R ratio gate replaced with expectancy gate** | Stop band 6–10% + R:R 2.0 + target 5–8% are mutually incompatible; v2.0 would have rejected the strategy it was written to support |
| 12 | **Edge identified as win rate, not reward-to-risk** | 6–10% band: 91% WR at R:R 0.88 → +0.71R. Wide stops buy win rate by surviving noise |
| 13 | **Win rate is now the primary health metric; floor at 60%** | At R:R 0.88 the strategy is near breakeven below 55% WR and insensitive to R:R |
| 14 | **5-session checkpoint added** | Session 5 is the midpoint of an 8–10 session target cycle; surfaces stalls before the hard time stop |
| 15 | **Re-entry explicitly permitted** | Velocity model requires capital recycling; repeated 5–8% captures beat a single held cycle while WR holds |
| 16 | **Win-rate floor computed from cost tier, not fixed at 60%** | Breakeven WR moves 54.9% → 60.3% across the plausible slippage range; a fixed floor is wrong at one end |
| 17 | **Slippage measurement elevated to highest-priority open item** | At 6 cycles per 60 sessions, cost consumes 14–59% of gross edge; it decides whether the strategy is viable |
| 20 | **Drawdown breaker is regime-conditional** | Down 3% in a falling market is beta; down 3% in a rising market is process failure. Only the second warrants stopping |
| 21 | **No consecutive-loss trigger** | 4-loss runs are expected variance at 65% WR; triggering on them teaches fear of normal outcomes |
| 22 | **Halt blocks entries, never exits** | Verified: 5 of 6 August recovery trades were opened pre-breach; a new-entry halt nets +₹7,040 |
| 19 | **Depth band softened from hard gate to preference** | Trader's stated entry inputs do not include stop width, favouring the setup-quality explanation over the width-causal one; 3–6% band is mediocre, not negative |
| 18 | **All rules in this document tagged OBSERVED, not VERIFIED** | Derived from a single 43-trade window in one market regime; see lifecycle below |
