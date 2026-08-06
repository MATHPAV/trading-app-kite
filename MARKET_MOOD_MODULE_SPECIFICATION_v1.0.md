# MARKET MOOD MODULE — OPTIONS-DERIVED DAILY DIRECTION INDICATORS — BUILD SPECIFICATION v1.0

**For:** KIRO implementation
**Nature:** daily data pipeline + classification + dashboard tab, same family and architecture as the FII Positioning Matrix spec. Shares the fetcher/scheduler/SQLite patterns; shares NO code with price-action modules.
**Scope guard:** this module consumes options DATA as market-direction context. It does NOT trade options, does NOT run intraday IV monitoring, and does NOT implement the source's intraday options discipline (that remains PARKED).
**Source:** Naga Prasad PCR/IV notes + standard NSE option-chain conventions. Interpretation forks resolved by data, not authority — see Section 3.1 and decision log.

---

## 1. PURPOSE

Every trading day post-market (and optionally at 09:30 IST for the opening read), compute a set of options-derived market indicators for NIFTY (and BANKNIFTY), classify each, combine into a Market Mood summary, store history, display a dashboard tab, and append a structured mood string to the app's AI market-context block.

---

## 2. INDICATORS (each computed for NIFTY; BANKNIFTY as second instrument)

### 2.1 PCR-OI (Put-Call Ratio, open interest based)
- `PCR_OI = total put OI ÷ total call OI` across the current weekly expiry chain (nearest expiry with ≥ 2 days to expiry; roll forward otherwise — expiry-proximity distortion guard)
- Also compute for the monthly expiry as the slower reference (mirrors the source's weekly/monthly trend framing)

### 2.2 PCR-Volume
- Same ratio on the day's traded volume instead of OI — faster, noisier; captures the day's flow rather than standing positions

### 2.3 OI Support/Resistance Levels
- Support = strike with maximum put OI; Resistance = strike with maximum call OI (current weekly chain)
- Also record the top-3 strikes each side and the day-over-day OI CHANGE at each — a resistance strike gaining heavy call OI is being defended; one losing OI is being abandoned
- These map directly onto the app's existing S/R logic as market-level reference lines

### 2.4 Max Pain
- Strike minimizing total option-writer payout. Recorded daily; its day-over-day drift direction is the signal component (drifting up = writers repositioning higher), not the absolute level

### 2.5 India VIX
- Level + day change (source: Kite quote, already available in the app's top bar)
- Classification bands (config, calibrate against history): < 12 complacent; 12–18 normal; 18–25 elevated fear; > 25 high fear
- VIX is the regime-modifier: signals from all other components degrade in reliability when VIX > 25 (consistent with the source's own caveat that indicator reliability drops in high-volatility conditions)

### 2.6 IV context (bounded scope)
- Store daily ATM IV (average of ATM call/put IV, weekly expiry) as a series; report its percentile vs trailing 60 sessions
- NO intraday IV monitoring. IV percentile is context ("options are pricing large moves"), not a directional signal

---

## 3. CLASSIFICATION

### 3.1 The PCR interpretation fork (encoded, not assumed)
Two contradictory readings exist for the SAME number:
- **Variant A — literal (source's reading):** PCR > 1 → bearish sentiment; sustained weekly PCR > 1 → downtrend
- **Variant B — writer-side/contrarian (market convention):** heavy put OI = put writers defending levels → PCR in extremes reads contrarian: PCR > PCR_HIGH (default 1.3) → contrarian BULLISH; PCR < PCR_LOW (default 0.7) → contrarian BEARISH; between = neutral zone
- v1 computes and stores BOTH classifications daily. The dashboard displays Variant B as primary (convention), Variant A in the detail expander. After ≥ 6 months of stored history, a classification-vs-forward-Nifty-return study picks the operative variant. (Decision #2)

### 3.2 Per-indicator daily classification
Each indicator → one of {BULLISH, BEARISH, NEUTRAL, UNRELIABLE}:
- PCR (per active variant): as 3.1
- OI levels: spot within 0.5% of max-put-OI strike → AT SUPPORT (bullish bias if holding); within 0.5% of max-call-OI strike → AT RESISTANCE; else NEUTRAL with distance-to-levels recorded
- Max pain drift: 3-day drift direction up/down/flat → mild bullish/bearish/neutral
- VIX: not directional itself; VIX > 25 marks ALL other components UNRELIABLE for the day (badge, not suppression)

### 3.3 Composite Market Mood
- Simple majority vote of directional components (PCR active variant, OI-level position, max-pain drift) + FII matrix classification (consumed from the FII module when both exist)
- Output: `STRONG BULLISH / LEAN BULLISH / NEUTRAL-MIXED / LEAN BEARISH / STRONG BEARISH / UNRELIABLE(high-VIX)`
- NO weighted scoring in v1 — weights are unearned before the accuracy study exists. Majority vote is transparent and auditable. (Decision #3)

---

## 4. DATA SOURCES & PIPELINE

- NSE option chain (nseindia.com option-chain endpoint): same header/cookie handling module as the FII fetcher; raw JSON persisted per day before parsing
- India VIX: Kite quote (existing integration)
- Expiry calendar: shared config with the FII matrix module
- Schedule: post-market run ~18:30 IST (chain settles) on the same Windows Task Scheduler pattern; optional 09:30 IST morning run stored as a separate `session=open` row
- All FII-matrix pipeline rules inherited: explicit FAILED rows on fetch failure, idempotent re-runs, no silent staleness

---

## 5. STORAGE

SQLite table `market_mood_daily`:
`date, instrument, session (close|open), pcr_oi_weekly, pcr_oi_monthly, pcr_volume, pcr_class_literal, pcr_class_contrarian, max_put_oi_strike, max_call_oi_strike, top3_put_strikes_json, top3_call_strikes_json, max_pain, max_pain_drift_3d, vix, vix_class, atm_iv, iv_percentile_60d, composite_mood, unreliable_flag, expiry_affected, raw_payload_path, fetched_at`

Backfill: NSE historical option-chain archives are limited; backfill what is reliably available (target ≥ 1 year via archived bhavcopy F&O data), else accumulate forward. The accuracy study (3.1, and composite validation) is gated on ≥ 6 months of rows.

---

## 6. UI (Streamlit tab: "Market Mood")

- **Mood header:** composite classification chip + VIX badge + expiry-affected badge, per instrument (NIFTY primary, BANKNIFTY toggle)
- **Indicator strip:** one chip per component (PCR, OI-position, max-pain drift, FII matrix) with today's value and class — the vote made visible
- **Levels card:** max put/call OI strikes as horizontal S/R lines with distance from spot; top-3 strikes with OI change arrows
- **History strip:** last 20 sessions of composite mood, color-coded (streak visibility, same pattern as FII tab)
- **Detail expander:** all raw values, both PCR variants side by side, IV percentile
- **AI context integration:** one structured line appended to the market-context block, e.g.:
  `Market mood (unverified heuristics): LEAN BULLISH — PCR 1.24 (neutral zone), spot near max-put-OI support 24800, max pain drifting up, VIX 14.2 normal, FII matrix: BULLISH`
  The "unverified heuristics" framing is mandatory per knowledge-base META rules.

---

## 7. ACCEPTANCE CRITERIA

**Engine (KIRO):**
1. For 5 sample days, every stored value hand-verified against the NSE option-chain page and Kite VIX quote
2. Expiry-roll rule verified: within 2 days of weekly expiry, the chain in use rolls to next expiry
3. Both PCR variants produce documented classifications on the same input (unit test with fixture chains)
4. VIX > 25 fixture day marks components UNRELIABLE without suppressing data
5. Fetch-failure path produces explicit FAILED row + UI warning; idempotent re-run verified

**Product (Vivek):**
- Tab live within ~30 min of the 18:30 run; composite mood readable in one glance; AI context line present in scan calls

---

## 8. DECISION LOG

| # | Decision | Rationale |
|---|---|---|
| 1 | Data-as-context scope; no options trading, no intraday IV discipline | Different business; source's intraday routine stays PARKED |
| 2 | Both PCR readings computed; contrarian displayed primary; data picks the winner after ≥ 6 months | The two readings are opposite; adopting either on authority would encode a guess |
| 3 | Composite = transparent majority vote, no weights | Weights unearned before accuracy study; auditability first |
| 4 | Weekly chain primary with 2-day expiry-roll guard | Weekly OI dominates Indian index options; expiry mechanics pollute the final 2 days |
| 5 | VIX as reliability modifier, not directional vote | Volatility level says "how much to trust signals," not "which way" |
| 6 | Max pain drift (3-day), not level | Level is static structure; drift is repositioning intent |
| 7 | NIFTY primary, BANKNIFTY secondary | App's market context is Nifty-anchored today |
| 8 | Thresholds (0.7/1.3 PCR, VIX bands, 0.5% proximity) are starting values | Calibrate against backfilled/accumulated history; all in config |

---

## 9. OUT OF SCOPE (v1)

- Accuracy/backtest claims for any component (gated on stored history; the mood-vs-forward-return study is the designated v2)
- Stock-level option chains (market-level module only)
- Intraday updates beyond the optional 09:30 snapshot
- Any options trade recommendation, strike selection, or IV-based entry/exit logic
