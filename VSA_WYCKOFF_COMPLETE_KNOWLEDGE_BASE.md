# COMPLETE VSA/WYCKOFF KNOWLEDGE BASE
## Master Reference for Stock Analysis & Trading Automation

**Version:** 1.0
**Date:** June 2026
**Purpose:** Augment AI knowledge for automated stock analysis, pattern recognition, and filter building

---

## TABLE OF CONTENTS

1. [Quick Reference](#quick-reference)
2. [Foundational Concepts](#foundational-concepts)
3. [Accumulation Phase (Complete)](#accumulation-phase)
4. [Distribution Phase (Complete)](#distribution-phase)
5. [Filter Specifications](#filter-specifications)
6. [Trading Rules & Decision Framework](#trading-rules)
7. [Common Mistakes & Pitfalls](#common-mistakes)
8. [Implementation Guide](#implementation-guide)

---

## QUICK REFERENCE

### The Two Core Patterns

**ACCUMULATION** = Smart money BUYING at LOW prices
- Phase A: Supply exhaustion (Selling Climax + recovery)
- Phase B: Quiet accumulation (declining volume on down tests)
- Phase C: Testing (spring shakeout)
- Phase D: Markup (price rises)
- Phase E: Uptrend continues
- **Result:** Price RISES

**DISTRIBUTION** = Smart money SELLING at HIGH prices
- Phase A: Demand exhaustion (Buying Climax + reaction)
- Phase B: Quiet distribution (declining volume on up tests)
- Phase C: Testing (LPSY trap, upthrust)
- Phase D: Markdown (price falls)
- Phase E: Downtrend continues
- **Result:** Price FALLS

### The Key Difference

| Metric | Accumulation | Distribution |
|--------|--------------|--------------|
| Climax bar | DOWN (Selling Climax) | UP (Buying Climax) |
| Phase B UP bars | WIDE spread | NARROW spread |
| Phase B DOWN bars | NARROW spread | WIDE spread |
| Phase B volume trend | DOWN bars declining | UP bars declining |
| Phase C signal | Spring (bullish) | LPSY/UTAD (bearish) |
| Phase D | Markup (strong UP) | Markdown (strong DOWN) |

---

## FOUNDATIONAL CONCEPTS

### 1. Volume Spread Analysis (VSA) Principle

VSA is based on three elements:
1. **Volume:** How many shares traded
2. **Spread:** Range of the bar (High - Low)
3. **Analysis:** What the combination tells you about supply/demand

**Core Rule:** Never look at volume or spread in isolation. Always analyze them together.

### 2. Supply vs Demand

**SUPPLY** = Sellers at a price level
**DEMAND** = Buyers at a price level

**In Accumulation:**
- Supply is being absorbed by professionals
- Each successive down test = fewer sellers left
- Volume declining on down moves = supply exhausting

**In Distribution:**
- Demand is being distributed to retail buyers
- Each successive up test = fewer buyers left
- Volume declining on up moves = demand exhausting

### 3. Timeframe Hierarchy

**Weekly charts** = Institutional activity (real accumulation/distribution)
**Daily charts** = Noise, false signals, algorithmic chop
**4-hour charts** = Possible intermediate signals
**1-hour or less** = Pure noise, avoid for pattern identification

**Rule:** Identify patterns on weekly. Confirm on daily. Don't trade based on daily alone.

### 4. The Three Key Measurements

#### ATR (Average True Range) - Measures Volatility
```
ATR(20) = Average of last 20 bars' true range
True Range = MAX(High-Low, |High-Close[prev]|, |Low-Close[prev]|)

Use: Determine if a spread is "climactic"
- Climactic = Spread > 1.5x ATR(20)
```

#### Average Volume - Measures Activity
```
Avg_Vol(20) = SUM(volume last 20 bars) / 20

Use: Determine if volume is "high" or "low"
- High volume = Volume > 2x Avg_Vol(20)
- Low volume = Volume < Avg_Vol(20)
```

#### Spread - Measures Pressure
```
Spread = High - Low
Wide spread = Strong directional pressure
Narrow spread = Weak directional pressure

Compare: Current bar spread vs climax bar spread
```

---

## ACCUMULATION PHASE

### Phase A: Supply Exhaustion

**Components:**

1. **Selling Climax (SC)**
   - Large DOWN bar with WIDE spread
   - Volume > 2x average (climactic)
   - Often at a support level or previous significant low
   - Retail panic selling, professionals absorbing

2. **Automatic Rally (AR)**
   - UP move within 1-2 bars after SC
   - Recovery of 30-50% of the SC down move
   - Professionals bidding, showing they bought at climax

3. **Secondary Test (ST)**
   - DOWN move again within 3-5 bars after AR
   - Volume < SC volume (supply being absorbed)
   - Spread < SC spread (selling pressure weakening)
   - **Critical:** Low > SC low (support holds, no new lows)

**Phase A Signals:**
- ✓ SC, AR, ST all confirmed = Accumulation likely
- ✗ No AR within 2 bars = Not a climax, ignore
- ✗ ST breaks below SC low = Accumulation fails, continue selling

### Phase B: Building the Cause

**What Happens:**
- Price bounces in a trading range
- Support = SC low (or near it)
- Resistance = AR high (or near it)
- Professionals quietly accumulating

**Volume Pattern (CRITICAL):**
```
Down Test 1: Volume = 1,000,000
Down Test 2: Volume = 800,000    ← Lower
Down Test 3: Volume = 600,000    ← Lower
Down Test 4: Volume = 400,000    ← Lower
Pattern: DECLINING volume = supply absorption
```

**Spread Pattern:**
- UP bars: WIDE spread (demand building)
- DOWN bars: NARROW spread (supply weak)

**Duration:**
- Can last 1-2 weeks (too short = weak accumulation)
- Can last 3-4 weeks (strong accumulation)
- Can last 6+ weeks (very strong, institutional level)

**Phase B Confirmation:**
- ✓ Price bouncing in tight range
- ✓ Volume declining on successive down tests
- ✓ Support (SC low) holding
- ✓ No new lows being made
- ✓ Tight candles forming (equilibrium)

### Phase C: Testing (Spring)

**Spring Pattern:**
```
Price dips BELOW support (SC low)
         ↓
On LOW volume (weak sellers remain)
         ↓
Quick reversal back UP into range
         ↓
Support holds, weak sellers shaken out
```

**Why Spring Matters:**
- Clears out weak longs (forced to sell at low)
- Allows professionals to buy even cheaper
- Proves support is real (held after test)
- **Signal:** Bullish confirmation, accumulation real

**Spring Characteristics:**
- Volume on spring < volume on previous down tests
- Spread on spring < previous down bars
- Recovery happens quickly (usually 1-2 bars)
- Price doesn't stay below support for long

### Phase D: Markup (Demand Phase)

**What Happens:**
- Price breaks OUT of the range on the upside
- Professional buying + retail accumulation kickstart trend
- Volume increases on UP bars
- DOWN bars show no significant volume (weak selling)

**Phase D Signals:**
- ✓ Large UP bar breaking above resistance on HIGH volume
- ✓ Successive UP bars on increasing/stable volume
- ✓ DOWN bars on LOW volume (weak selling)
- ✓ Wide spreads on UP bars
- ✓ No return to the range (decisively leaves)

### Phase E: Sustained Uptrend

- Accumulation complete
- Stock now owned by institutions
- Rises on strength, declines are small pullbacks
- High probability of continuation up

---

## DISTRIBUTION PHASE

### Phase A: Demand Exhaustion

**Components:**

1. **Buying Climax (BC)**
   - Large UP bar with WIDE spread
   - Volume > 2x average (climactic)
   - Often at a resistance level or previous significant high
   - Retail FOMO buying, professionals distributing

2. **Automatic Reaction (AR)**
   - DOWN move within 1-2 bars after BC
   - At least 30-50% of the BC up move reverses
   - Professionals selling, showing they distributed at top

3. **Secondary Test (ST)**
   - UP move again within 3-5 bars after AR
   - Volume < BC volume (demand being distributed)
   - Spread < BC spread (buying pressure weakening)
   - **Critical:** High < BC high (resistance holds, no new highs)

**Phase A Signals:**
- ✓ BC, AR, ST all confirmed = Distribution likely
- ✗ No AR within 2 bars = Not a climax, ignore
- ✗ ST breaks above BC high = Distribution fails, continue buying

### Phase B: Building the Cause

**What Happens:**
- Price bounces in a trading range
- Resistance = BC high (or near it)
- Support = AR low (or near it)
- Professionals quietly distributing

**Volume Pattern (CRITICAL - OPPOSITE of Accumulation):**
```
Up Test 1: Volume = 1,000,000
Up Test 2: Volume = 800,000      ← Lower
Up Test 3: Volume = 600,000      ← Lower
Up Test 4: Volume = 400,000      ← Lower
Pattern: DECLINING volume on UP = demand distribution
```

**Spread Pattern (OPPOSITE of Accumulation):**
- UP bars: NARROW spread (demand weak)
- DOWN bars: WIDE spread (supply strong)

**Phase B Confirmation:**
- ✓ Price bouncing in tight range at high level
- ✓ Volume declining on successive up tests
- ✓ Resistance (BC high) holding
- ✓ No new highs being made
- ✓ Tight candles forming (equilibrium)

### Phase C: Testing (LPSY, SOW, UTAD)

#### Last Point of Supply (LPSY)

**Pattern:**
```
After range formation,
price rallies back UP
         ↓
On NARROW spread and LOW volume
         ↓
This is the LAST supply professionals are willing to distribute
         ↓
After this, downtrend begins
```

**Why LPSY Matters:**
- Last chance for weak longs to exit (they don't)
- Last chance for professionals to distribute
- Trap for retail buyers (they buy thinking recovery)
- **Signal:** Bearish, downtrend imminent

**LPSY Characteristics:**
- UP bar but with NARROW spread
- Volume LOW (not climactic)
- Reaches back toward or to the resistance area
- Followed by strong DOWN bar next

#### Sign of Weakness (SOW)

**Pattern:**
```
Price moves DOWN with WIDE spread and HIGH volume
         ↓
Breaking the equilibrium of Phase B
         ↓
Shows supply is strong, demand is weak
```

#### Upthrust After Distribution (UTAD)

**Pattern:**
```
Price breaks ABOVE resistance level
         ↓
On LOW volume (not enough buyers to sustain)
         ↓
Quick reversal back DOWN into range
         ↓
Weak shorts get trapped
```

### Phase D: Markdown (Supply Phase)

**What Happens:**
- Price breaks OUT of range on downside
- Retail panic selling + institutional distribution accelerate
- Volume INCREASES on DOWN bars
- UP bars show minimal volume (weak buying)

**Phase D Signals:**
- ✓ Large DOWN bar breaking below support on HIGH volume
- ✓ Successive DOWN bars on increasing/stable volume
- ✓ UP bars on LOW volume (weak buying)
- ✓ Wide spreads on DOWN bars
- ✓ No return to the range (decisively leaves)

### Phase E: Sustained Downtrend

- Distribution complete
- Stock now distributed to retail
- Falls on supply, rallies are weak pullbacks
- High probability of continuation down

---

## FILTER SPECIFICATIONS

### Accumulation Filter Logic

**Step 1: Detect Selling Climax**
```
Conditions (ALL must be true):
- Down bar spread > 1.5 × ATR(20)
- Volume > 2 × Avg_Vol(20)
- Bar is at or near support level
- Close < Open (red/down candle)
Output: Flag as "SC Detected"
```

**Step 2: Confirm Automatic Rally**
```
Within 1-2 bars after SC:
- Price rallies UP
- Recovery = 30-50% of SC down move
- Next bar closes above midpoint of SC
Output: Flag as "AR Confirmed"
```

**Step 3: Verify Secondary Test**
```
Within 3-5 bars after AR:
- Price tests DOWN again
- ST volume < SC volume (KEY)
- ST spread < SC spread
- ST low > SC low (support holds, CRITICAL)
Output: Flag as "Phase A Complete - Accumulation Likely"
```

**Step 4: Detect Phase B**
```
After ST, continuing 5-10+ bars:
- Price bounces in range
- Support = SC low area
- Resistance = AR high area
- Successive down bars have DECLINING volume
- Pattern: Down bar 1 > Down bar 2 > Down bar 3
- No new lows below ST low
Output: Flag as "Phase B Detected - Accumulation Forming"
```

**Invalidation Triggers:**
- Price closes below SC low on any volume = INVALIDATED
- Large volume UP bar in Phase B = INVALIDATED
- Down bars in Phase B showing INCREASING volume = INVALIDATED

### Distribution Filter Logic

**Step 1: Detect Buying Climax**
```
Conditions (ALL must be true):
- Up bar spread > 1.5 × ATR(20)
- Volume > 2 × Avg_Vol(20)
- Bar is at or near resistance level
- Close > Open (green/up candle)
Output: Flag as "BC Detected"
```

**Step 2: Confirm Automatic Reaction**
```
Within 1-2 bars after BC:
- Price reacts DOWN
- Reaction = 30-50% of BC up move
- Next bar closes below midpoint of BC
Output: Flag as "AR Confirmed"
```

**Step 3: Verify Secondary Test**
```
Within 3-5 bars after AR:
- Price tests UP again
- ST volume < BC volume (KEY)
- ST spread < BC spread
- ST high < BC high (resistance holds, CRITICAL)
Output: Flag as "Phase A Complete - Distribution Likely"
```

**Step 4: Detect Phase B**
```
After ST, continuing 5-10+ bars:
- Price bounces in range
- Resistance = BC high area
- Support = AR low area
- Successive UP bars have DECLINING volume (OPPOSITE of accum)
- Pattern: Up bar 1 > Up bar 2 > Up bar 3
- No new highs above ST high
Output: Flag as "Phase B Detected - Distribution Forming"
```

**Step 5: Detect LPSY**
```
After Phase B:
- Final UP bar with NARROW spread
- Volume LOW (not climactic)
- Reaches toward resistance area
- Followed by strong DOWN bar
Output: Flag as "LPSY Detected - Last chance to exit longs"
```

**Invalidation Triggers:**
- Price closes above BC high on high volume = INVALIDATED
- Large volume UP bar in Phase B = INVALIDATED
- Up bars in Phase B showing INCREASING volume = INVALIDATED

---

## TRADING RULES

### Rules for Accumulation Positions (LONG)

**Entry Conditions:**
- ✓ Phase A complete (SC, AR, ST confirmed)
- ✓ Phase B confirmed (declining volume on tests)
- ✓ Support holding
- ✓ Phase C spring test (optional but strengthens signal)

**Hold Conditions:**
- ✓ Price above support level
- ✓ No large volume DOWN bar
- ✓ Phase D showing (breakout up on volume)
- ✓ Weekly trend intact

**Exit Conditions:**
- ✗ Price closes below support level = EXIT IMMEDIATELY
- ✗ Large volume DOWN bar in range = REASSESS
- ✗ ED investigation or fundamental issue disclosed = REASSESS
- ✗ Stop loss hit = EXIT IMMEDIATELY

**Risk Management:**
- Position size = 2-3% of account per trade
- Stop loss = Below support level (SC low)
- Profit target = Take 50% at first resistance, let rest run
- Maximum loss per trade = 2% of account

### Rules for Distribution Positions (SHORT)

**Entry Conditions:**
- ✓ Phase A complete (BC, AR, ST confirmed)
- ✓ Phase B confirmed (declining volume on up tests)
- ✓ Resistance holding
- ✓ LPSY detected (weak rally with low volume)

**Hold Conditions:**
- ✓ Price below resistance level
- ✓ No large volume UP bar on increasing spread
- ✓ Phase D showing (breakdown down on volume)
- ✓ Weekly trend deteriorating

**Exit Conditions:**
- ✗ Price closes above resistance level = EXIT IMMEDIATELY
- ✗ Large volume UP bar in range = REASSESS
- ✗ Positive fundamental news = REASSESS
- ✗ Stop loss hit = EXIT IMMEDIATELY

**Risk Management:**
- Position size = 2-3% of account per trade
- Stop loss = Above resistance level (BC high)
- Profit target = Take 50% at first support, let rest run
- Maximum loss per trade = 2% of account

---

## COMMON MISTAKES & PITFALLS

### Mistake 1: False Climax
**Problem:** Identifying a large bar as climax when it's not
**Solution:** Verify AR within 1-2 bars. No AR = not a climax.

### Mistake 2: Confusing Noise with Signal
**Problem:** Trading daily chart bounces as accumulation/distribution
**Solution:** Identify patterns on weekly only. Daily = noise.

### Mistake 3: Missing the Support/Resistance Level
**Problem:** Not having a clear price level to reference
**Solution:** Define support (SC low for accum, AR low for dist) clearly at start.

### Mistake 4: Ignoring Volume
**Problem:** Looking only at spreads, ignoring volume confirmation
**Solution:** ALWAYS compare: Volume of climax vs secondary test.

### Mistake 5: Trading Before Phase A is Complete
**Problem:** Entering on just SC bar, missing AR and ST confirmation
**Solution:** Wait for all three bars (SC, AR, ST) confirmed.

### Mistake 6: Holding Through Invalidation
**Problem:** Price breaks support but trader hopes for recovery
**Solution:** Set hard rule: Break support = EXIT immediately, no exceptions.

### Mistake 7: Timeframe Confusion
**Problem:** Mixing daily signals with weekly analysis
**Solution:** Weekly patterns + Daily confirmation = Trade. Daily only = avoid.

### Mistake 8: Forgetting About Fundamentals
**Problem:** Trading accumulation when company has ED investigation
**Solution:** Technical pattern + Fundamental risk = Reassess position sizing.

### Mistake 9: Not Waiting for Phase B Confirmation
**Problem:** Trading immediately after SC/BC
**Solution:** Wait for 2-3 successive tests showing declining volume.

### Mistake 10: Missing LPSY (Distribution)
**Problem:** Holding long positions through LPSY without exiting
**Solution:** LPSY = Red alert for longs. Exit weak rally on low volume.

---

## IMPLEMENTATION GUIDE

### For Your Trading App

**Step 1: Data Collection**
- Fetch weekly + daily OHLCV from Kite Connect API
- Calculate ATR(20), Avg_Vol(20) for each stock
- Update daily

**Step 2: Accumulation Filter**
- Run filter on all NSE stocks
- Identify stocks in Phase A/B
- Output: List sorted by confidence

**Step 3: Distribution Filter**
- Run filter on all NSE stocks
- Identify stocks in Phase A/B
- Output: List sorted by confidence

**Step 4: Claude AI Analysis**
- Pass filtered stocks to Claude
- Request: Phase confirmation + risk assessment + probability
- Store results in database

**Step 5: Alert System**
- Set invalidation alerts on each position
- Alert when support/resistance breaks
- Alert when Phase C signals (spring, LPSY)
- Alert on fundamental news (ED, etc.)

**Step 6: Position Management**
- Track entry price + stop loss + target
- Monitor weekly for invalidation
- Exit on defined conditions
- Track P&L

**Step 7: Learning Loop**
- Track closed trades
- Extract: "When did this pattern fail?"
- Build conditional rules database
- Improve future scans

---

## HOW TO USE THIS DOCUMENT WITH AI

### For Stock Analysis Requests:
```
"Analyze this stock chart:
[Chart description]

Using the VSA/Wyckoff framework from the knowledge base:
1. What phase is it in? (Phase A/B/C/D/E?)
2. What are the exact technical signals? (SC, AR, ST confirmed?)
3. What invalidation points should I watch?
4. What's the probability of Phase D/E?
5. What fundamental risks exist?"
```

### For Filter Building:
```
"Build a filter using this specification:
[Include the filter logic from this document]

Conditions to check:
- ATR calculation
- Volume comparison
- Spread analysis
- Support/resistance validation

Output format:
[Specify output]"
```

### For Decision Support:
```
"I own a stock showing:
[Your observations]

Based on the VSA framework:
1. Is this accumulation or distribution?
2. What would prove me wrong?
3. Should I hold or exit?
4. What's my invalidation point?"
```

---

## QUICK DECISION TREE

```
1. Is price at a HIGH or LOW?
   ├─ HIGH → Look for Distribution signals
   └─ LOW → Look for Accumulation signals

2. Do you see a climactic bar (wide spread + high volume)?
   ├─ YES → Check for AR within 1-2 bars
   └─ NO → Not a phase A, not yet ready

3. Did price rally/react after climax?
   ├─ YES → Look for ST (secondary test)
   └─ NO → Not a true climax, false signal

4. Does ST have lower volume than climax?
   ├─ YES → Phase A confirmed, watch Phase B
   └─ NO → Weak signal, need more confirmation

5. Is price bouncing in a range?
   ├─ YES → Measure volume on successive tests
   └─ NO → Phase already concluded, missed it

6. Is volume declining on successive tests?
   ├─ YES → Accumulation (if low) or Distribution (if high, opposite pattern)
   └─ NO → Not a real phase B, false signal

7. What's your invalidation point?
   ├─ Define clearly
   └─ Set hard rule: If hit, exit immediately

```

---

## VERSION HISTORY

**Version 1.0** (June 2026)
- Complete VSA/Wyckoff framework
- Accumulation phase (A-E)
- Distribution phase (A-E)
- Filter specifications
- Trading rules
- Common mistakes

---

## REFERENCES

- Wyckoff, Richard D. - "The Richard D. Wyckoff Method of Trading & Investing in Stocks"
- VSA Quick Guide - Volume Spread Analysis Principles
- Original source: NSE stock patterns, 2026

---

## DISCLAIMERS

- This is educational material only
- Not financial advice
- Past performance does not guarantee future results
- Always use stop losses
- Risk management is critical
- Test all filters on historical data before live trading
- Fundamentals always override technicals

---

**End of Document**

This knowledge base should be used as a reference system for:
1. Training AI models on stock analysis
2. Building automated filters and scanners
3. Decision support for trading positions
4. Educational reference for your team
5. Continuous improvement of your trading system

**Usage:** Include relevant sections in AI prompts when analyzing stocks or building filters.
