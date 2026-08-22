# PERSONAL EDGE — derived from closed trades & cohort intelligence

**Generated:** 2026-08-22 · **Sample:** 37 clean closed trades

**Decisive Win Rate:** 70.6% (Wins: 24, Losses: 10) · **Scratch Rate:** 8.1% (3 trades)

**Avg Realized R:** +0.38R · **Total Realized P&L:** ₹54,227.73

> **SINGLE WRITER RULE (M3):** This file is strictly written by Module 3 (Knowledge Synthesis).

> Evidence Stage: `OBSERVED` (n >= 10 Tier 1 corroboration required for Section A promotions).

---

## SECTION A — HARD RULES (Pre-AI Filter Layer)

### A1 · Stop-Distance Depth Band Preference

```
REJECT  if depth < 3.0%     -> Whipsaw zone
PREFER  6.0% <= d <= 10.0%  -> Standard expectancy gate (>= 2.0%)
ALLOW   3.0% <= d < 6.0%    -> Raised expectancy gate (>= 3.0%)
REJECT  if depth > 10.0%    -> Structure not clean
```

**Observed Performance by Depth Band:**

- **under_3pct:** n=8 [INSUFFICIENT_DATA], Decisive WR=42.9%, Avg R=+0.45R, P&L=₹-1,059.61
- **3_to_6pct:** n=11 [VALID], Decisive WR=88.9%, Avg R=+0.26R, P&L=₹20,861.25
- **6_to_10pct:** n=11 [VALID], Decisive WR=90.9%, Avg R=-0.74R, P&L=₹51,804.09
- **over_10pct:** n=7 [INSUFFICIENT_DATA], Decisive WR=50.0%, Avg R=+1.19R, P&L=₹-17,378.00

### A2 · Expectancy Gate

Expectancy = (WR × target%) − ((1−WR) × stop%) − cost% >= Bar

- Structural Resistance Target (T1 >= 5.0%): Bar = 2.0%

- Projected / Measured Move Target: Bar = 3.0%

### A3 · Earnings Blackout

REJECT if days_to_results <= 15 sessions (Stateless, re-surfaces post-earnings)

### A4 · Concurrency Cap

REJECT all new entries when open_positions >= 5

### A5 · Position Sizing & 1.5x GTT Backstop

Quantity = floor(₹6,000 / (entry − sl)), capped at ₹2,25,000. GTT Backstop at 1.5x planned risk.
