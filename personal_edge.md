# PERSONAL EDGE — derived from closed trades & cohort intelligence

**Generated:** 2026-08-18 · **Sample:** 43 closed trades

**Baseline:** WR 65.1% · Total P&L ₹41,266.73 · Profit Factor 1.45

> **SINGLE WRITER RULE (M3):** This file is strictly written by Module 3 (Knowledge Synthesis).

> Evidence Stage: `OBSERVED` (n >= 10 Tier 1 corroboration required for Section A promotions).

---

## SECTION A — HARD RULES (Pre-AI Filter Layer)

### A1 · Stop-Distance Depth Band Preference

```
REJECT  if depth < 3.0%     -> Whipsaw zone
PREFER  6.0% <= d <= 10.0%  -> Standard expectancy gate
ALLOW   3.0% <= d < 6.0%    -> Raised expectancy gate (+3.0%)
REJECT  if depth > 10.0%    -> Structure not clean
```

**Observed Performance by Depth Band:**

- **under_3pct:** n=11 [VALID], WR=54.5%, P&L=₹8,483.99
- **3_to_6pct:** n=12 [VALID], WR=66.7%, P&L=₹7,394.15
- **6_to_10pct:** n=11 [VALID], WR=90.9%, P&L=₹43,909.09
- **over_10pct:** n=9 [INSUFFICIENT_DATA], WR=44.4%, P&L=₹-18,520.50

### A2 · Expectancy Gate

Expectancy = (WR × target%) − ((1−WR) × stop%) − cost% > +2.0%

### A3 · Earnings Blackout

REJECT if days_to_results <= 15 sessions (3-State degraded path if date UNKNOWN)

### A4 · Concurrency Cap

REJECT all new entries when open_positions >= 5

### A5 · Position Sizing & 1.5x GTT Backstop

Quantity = floor(₹12,000 / (entry − sl)), capped at ₹2,25,000. GTT Backstop at 1.5x planned risk.
