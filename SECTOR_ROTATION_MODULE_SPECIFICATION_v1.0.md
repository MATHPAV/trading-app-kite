# SECTOR ROTATION MODULE — BUILD SPECIFICATION v1.0

**For:** KIRO implementation
**Nature:** standalone CONTEXT module (own tab + context lines into AI calls). It gates nothing in v1 — no scanner filtering on sector state. Purpose per user: (1) measure whether a sector is doing well, (2) check whether that strength is reflected in individual stocks from that sector.
**Provenance note (RAG convention):** this methodology is EXTERNAL/CONVENTIONAL (relative-strength & RRG-style rotation practice), NOT from the Naga Prasad corpus. Tag accordingly in the knowledge base — do not file under Naga Prasad concepts. All parameters are OURS (decision log, Section 8).
**Data:** entirely from Kite historical (sector index + constituent daily candles). No archive-reconstruction problem; fully backtestable from available data.

---

## 1. SECTOR UNIVERSE

All NSE sectoral indices available via Kite, config-listed. v1 default set:
NIFTY BANK, NIFTY IT, NIFTY PHARMA, NIFTY AUTO, NIFTY FMCG, NIFTY METAL, NIFTY ENERGY, NIFTY REALTY, NIFTY PSU BANK, NIFTY FINANCIAL SERVICES, NIFTY MEDIA, NIFTY INFRA, NIFTY CONSUMER DURABLES, NIFTY OIL & GAS, NIFTY HEALTHCARE
- Benchmark: NIFTY 50.
- Constituent mapping: NSE published lists, refreshed monthly into config. v1 uses CURRENT constituents (survivorship bias acknowledged and flagged in all backtest output — same convention as RSI-SPNP decision #8).

---

## 2. INDICATORS

All computed on WEEKLY bars (resampled from daily closes, W-FRI, completed bars only — same no-lookahead rule as every prior spec) unless marked daily.

### 2.1 Sector Relative Strength Ratio (RSR)
- `ratio = sector_close / nifty_close` (weekly)
- `RSR = 100 × ratio / SMA(ratio, 26 weeks)`
- RSR > 100: sector outperforming its 6-month norm vs the market; < 100: underperforming.
- Transparent normalization chosen deliberately over proprietary RRG math — auditable by hand.

### 2.2 Sector Relative Momentum (RSM)
- `RSM = 100 + ROC(RSR, 13 weeks)` (percentage rate of change of RSR)
- RSM > 100: relative performance improving; < 100: decaying.

### 2.3 Quadrant classification (per sector, per week)
| RSR | RSM | Quadrant |
|---|---|---|
| ≥ 100 | ≥ 100 | LEADING |
| < 100 | ≥ 100 | IMPROVING |
| ≥ 100 | < 100 | WEAKENING |
| < 100 | < 100 | LAGGING |
- Transition events (quadrant changes) logged with dates — these are the backtest events.
- The early-capture hypothesis under test: IMPROVING entry (especially LAGGING→IMPROVING) precedes outperformance.

### 2.4 Sector breadth (daily, two measures)
- `breadth_50ema` = % of constituents with close > their own 50-EMA
- `breadth_20dh` = % of constituents making a 20-day high (trailing 5-session window)
- Trend of breadth (10-session slope sign) recorded alongside level.

### 2.5 VSA cluster signal (daily; the differentiated component)
- Count constituent-level accumulation events in the trailing 10 sessions: Q2 bars (existing quadrant detector) + institutional OL signal candles (Killer Web detector §2, shape+size only, location gate optional here)
- `cluster_score = event_count / constituent_count` (normalized; 3 events in a 10-stock sector ≠ 3 in 40)
- Flag `CLUSTER` when cluster_score ≥ 0.15 (config; sensitivity at 0.10/0.20)
- Mirror for distribution events (Q4 / OH candles) → `DIST_CLUSTER`
- Reuses existing detectors via import — no re-implementation (same one-engine rule as always).

### 2.6 Stock-vs-sector correspondence (per stock, on demand — the user's requirement #1)
- `stock_rs = 100 × (stock_close / sector_close) / SMA(stock_close / sector_close, 26w)` (weekly)
- Classification: CONFIRMING (stock_rs ≥ 100 in a LEADING/IMPROVING sector), LAGGARD (stock_rs < 100 in a strong sector), FIGHTER (stock_rs ≥ 100 in a WEAKENING/LAGGING sector), ALIGNED-WEAK (both weak)
- This is the sector context attached to every scanned stock.

---

## 3. OUTPUTS & UI (Streamlit tab: "Sectors")

1. **Rotation table:** one row per sector — quadrant, RSR, RSM, weeks-in-quadrant, breadth levels + trend arrows, cluster flags. Sortable; IMPROVING sectors highlighted.
2. **Quadrant scatter:** RSR (x) vs RSM (y), one dot per sector, 8-week trail — the classic rotation picture, plotly.
3. **Sector drilldown:** constituents ranked by stock_rs, with each stock's correspondence class and any VSA events in the window.
4. **History strip:** quadrant sequence per sector, last 26 weeks, color-coded.
5. **AI context integration (two levels):**
   - Market-context block: `Sector rotation (unverified heuristic): IMPROVING: PHARMA (breadth 58%↑, cluster), METAL; LEADING: BANK; LAGGING: IT, MEDIA`
   - Per-stock scanner/deep-dive context: `Sector context: PHARMA — IMPROVING (3rd week), breadth 58% rising, accumulation cluster active; stock is CONFIRMING (stock RS 104)`
   - "Unverified heuristic" framing mandatory per knowledge-base META rules.

---

## 4. STORAGE

SQLite `sector_rotation_weekly` (per sector per week: rsr, rsm, quadrant, transition_flag) and `sector_breadth_daily` (breadth measures, cluster scores, event counts). Stock_rs computed on demand from cached candles, not stored.

---

## 5. BACKTEST (two-layer, per the Market Mood addendum pattern)

**Data window:** as far as Kite sector-index history allows (most sectoral indices: 10+ years). Current-constituent bias flagged on all breadth/cluster results; RSR/RSM/quadrant results are index-based and free of that bias.

### Layer 1 — State study (descriptive)
Weekly rows: quadrant vs forward SECTOR excess return (sector minus Nifty) at 4/8/13 weeks. Baseline: unconditional excess-return distribution. Autocorrelation caveat printed verbatim (overlapping windows; descriptive only).

### Layer 2 — Transition study (evidential)
- Events: quadrant transitions (each type separately; LAGGING→IMPROVING is the headline hypothesis)
- Outcome: forward sector excess return at 4/8/13 weeks; n reported; < 30 events → INSUFFICIENT SAMPLE label
- Confirmation slices: transition WITH breadth rising vs without; WITH cluster flag vs without — tests whether the confirmation layer adds anything or is decoration

### Layer 3 — The correspondence study (the user's actual question)
- Take historical stock-level signals the app already logs/backtests (Killer Web trades, RSI-SPNP flips)
- Slice their outcomes by the sector state at signal time (quadrant + stock correspondence class)
- Question answered: do the SAME stock signals perform better inside IMPROVING/LEADING sectors with CONFIRMING stocks than in LAGGING sectors? This — not sector return itself — is the result that would ever justify promoting this module from context to gate.

**Verdict gate:** context module ships regardless (it is display + framing). Any promotion to scanner gate requires Layer 3 to show a material, adequately-sampled performance split. Same discipline as everywhere: the composite/confirmation layers must beat their simplest component to stay.

---

## 6. ACCEPTANCE CRITERIA

**Engine (KIRO):**
1. RSR/RSM hand-verified for 3 sectors × 5 dates against manually computed ratios from Kite data
2. Quadrant no-lookahead test: weekly values on any daily date reflect the last completed Friday bar
3. Breadth verified against a hand count for one sector on one date
4. Cluster detector imports the existing Q2/OL detectors (code-identity test, same as Market Mood A5)
5. Constituent-list refresh is config-driven and logged; a stale list (> 45 days) surfaces a UI warning

**Product (Vivek):**
- Sectors tab readable in one glance; drilldown answers "is this stock confirming its sector" in one click; per-stock sector context line present in Sonnet deep-dive calls

---

## 7. OUT OF SCOPE (v1)

- Scanner gating/filtering by sector state (requires Layer 3 evidence)
- Historical constituent membership reconstruction (v2 if Layer 3 results warrant the data investment)
- FII sector-wise flows (NSDL fortnightly — lagging, confirmation-grade; possible v2 display column)
- Sector ETF/index trading strategies — this module informs stock selection context only

---

## 8. DECISION LOG

| # | Decision | Rationale |
|---|---|---|
| 1 | Context module, no gating | User's stated purpose; gate promotion gated on Layer 3 evidence |
| 2 | All NSE sectoral indices (15), config-listed | User: "ideally all, especially growth sectors" — growth sectors emerge from the data (IMPROVING quadrant), not from a hardcoded list |
| 3 | Weekly bars, 26w normalization, 13w momentum | Matches swing horizon; daily RRGs whipsaw; parameters ours, sensitivity-tested |
| 4 | Transparent RSR/RSM formulas over proprietary RRG math | Auditable by hand; RRG exact formula is proprietary anyway |
| 5 | Current constituents in v1, bias flagged | Historical membership data is a real cost; index-level results unaffected |
| 6 | Cluster threshold 0.15 of constituents / 10 sessions | Starting value; sensitivity 0.10/0.20 |
| 7 | Correspondence classes (CONFIRMING/LAGGARD/FIGHTER/ALIGNED-WEAK) | Directly implements the user's sector-vs-stock question as a per-stock label the AI can reason over |
| 8 | Layer 3 (signal-outcome-by-sector-state) is the decision study | Sector return alone doesn't answer how the USER trades; his signals' performance by sector context does |
| 9 | External-methodology provenance tag in RAG | Not Naga Prasad material; knowledge base must not misattribute |
