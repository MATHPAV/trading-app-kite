# FII POSITIONING MATRIX — DAILY PIPELINE BUILD SPECIFICATION v1.0

**For:** KIRO implementation
**Nature:** daily post-market data pipeline + classification + dashboard tab. This is POSITIONING/FLOW data — a different signal family from all price-action modules. It shares no code with the candle/RSI engines.
**Source methodology:** Naga Prasad FII combination table (Market Notes visual doc, image 1) + call-long/put-short stance definitions (image 2). Derivation rules and thresholds are OURS — the source gives the table, not the pipeline. All such decisions logged in Section 8.

---

## 1. PURPOSE

Every trading day, after NSE publishes post-market participant data:
1. Fetch FII activity across three segments: cash equity, index futures, index options
2. Derive a BUY / SELL / NEUTRAL stance per segment
3. Classify the three-stance combination into a market prediction (per the source table)
4. Append to history (SQLite) and display: today's classification + configurable trailing history
5. Feed the daily classification string into the app's market-context block (the same context that carries Nifty direction into AI calls)

This is a MARKET-LEVEL (index) signal — one row per day for the market, not per stock.

---

## 2. DATA SOURCES (all published by NSE post-market)

| Segment | Source | Field used | Timing |
|---|---|---|---|
| Cash equity | NSE "FII/DII trading activity" (provisional) | FII net value (buy − sell, ₹ Cr) | ~18:00 IST |
| Index futures | NSE F&O participant-wise open interest (FII row) | Change in net OI: (long − short) today vs yesterday, index futures | post-market |
| Index options | Same participant-wise OI file (FII row) | Net directional stance from call/put OI changes (Section 3.3) | post-market |

Implementation notes for KIRO:
- NSE endpoints require browser-like headers and session cookies; they change periodically. Isolate all fetching in one module (`fii_data_fetcher.py`) with explicit failure surfacing — a fetch failure must show "DATA UNAVAILABLE" in the UI, never a stale row silently presented as today's.
- Provisional vs SEBI-confirmed cash numbers differ slightly (T+1). v1 uses provisional (same-evening availability wins); store a `provisional` flag; optionally reconcile next day.
- Persist raw fetched payloads (JSON/CSV) to disk per day before any parsing — reprocessing must be possible without refetching.

---

## 3. STANCE DERIVATION RULES (per segment, per day)

### 3.1 Equity stance
- Input: FII net cash value `E` (₹ Cr)
- `BUY` if E > +NEUTRAL_BAND_EQ; `SELL` if E < −NEUTRAL_BAND_EQ; else `NEUTRAL`
- Config: `NEUTRAL_BAND_EQ = 500` (₹ Cr). Rationale: ±₹200 Cr days are noise, not intent; 500 Cr is a starting value to be calibrated against history. (Decision #2)

### 3.2 Futures stance
- Input: change in FII index-futures net OI vs previous session: `F = Δ(long OI − short OI)` in contracts
- `BUY` if F > +NEUTRAL_BAND_FUT; `SELL` if F < −NEUTRAL_BAND_FUT; else `NEUTRAL`
- Config: `NEUTRAL_BAND_FUT = 5000` contracts (starting value, calibrate). (Decision #2)
- Note: change-in-OI, not absolute OI — the table describes daily action, not standing position. (Decision #3)

### 3.3 Options stance (the derivation the source table presupposes)
Per the source's own definitions: call-buying + put-selling = bullish; put-buying + call-selling = bearish.
- Compute daily changes in FII index-option OI: ΔCallLong, ΔCallShort, ΔPutLong, ΔPutShort
- Bullish pressure `OB = ΔCallLong + ΔPutShort`; bearish pressure `OS = ΔPutLong + ΔCallShort`
- `O = OB − OS`; `BUY` if O > +NEUTRAL_BAND_OPT; `SELL` if O < −NEUTRAL_BAND_OPT; else `NEUTRAL`
- Config: `NEUTRAL_BAND_OPT = 10000` contracts (starting value; options OI runs much larger than futures). (Decision #2)
- IMPORTANT: in the source table, options "SELL" therefore means NET BEARISH OPTIONS POSITIONING — not "FII sold option contracts." The UI must label the column "Options stance (directional)" to prevent misreading. (Decision #4)

### 3.4 Expiry distortion guard
On weekly/monthly index expiry days and the session after, OI changes are dominated by contract rollover/expiry mechanics, not directional intent.
- Mark such days `expiry_affected = TRUE` (NSE expiry calendar in config)
- Classification still computed but displayed with an expiry warning badge; excluded from any future accuracy statistics by default. (Decision #5)

---

## 4. CLASSIFICATION LOGIC

Combination → prediction, per the source table, extended to cover ALL combinations (the source showed 7 of the 8 BUY/SELL combinations; NEUTRAL adds more — every input must map to an output, no unhandled state):

| Equity | Futures | Options | Prediction |
|---|---|---|---|
| BUY | BUY | BUY | SUPER BULLISH |
| BUY | BUY | SELL | BULLISH |
| BUY | SELL | SELL | SIDEWAYS |
| SELL | SELL | BUY | BEARISH |
| SELL | SELL | SELL | SUPER BEARISH |
| SELL | BUY | BUY | BOTTOM OUT |
| SELL | BUY | SELL | PROFIT BOOKING |
| BUY | SELL | BUY | **UNMAPPED-8** → display "MIXED (unmapped)" |
| any NEUTRAL in any segment | | | "NO CLEAR SIGNAL (segment neutral)" with the two non-neutral stances shown |

- The 8th combination (BUY/SELL/BUY) is absent from the source — deliberately or lost in transcription is unknown. v1 does NOT invent a prediction for it; it displays as unmapped and logs occurrences. If it occurs frequently in history, that's a question to take back to the source material. (Decision #6)
- Predictions are DESCRIPTIVE LABELS from the source, not verified forecasts. The UI must not present them as probabilistic claims. (Decision #7)

---

## 5. STORAGE & HISTORY

- SQLite table `fii_matrix_daily` (extends the app's existing journal DB):
  `date (PK), equity_net_cr, futures_net_oi_change, opt_bull_pressure, opt_bear_pressure, equity_stance, futures_stance, options_stance, classification, expiry_affected, provisional, fetched_at, raw_payload_path`
- Backfill: NSE participant-wise OI archives permit historical backfill; fetch as far back as reliably available (target ≥ 2 years) so the trend view and any future accuracy study have data from day one.
- Never overwrite a confirmed row; provisional→confirmed updates via the flag.

---

## 6. UI (Streamlit tab: "FII Matrix")

- **Today card:** three stance chips (Equity/Futures/Options, green/red/grey) + classification label + expiry badge if applicable + data-freshness timestamp + provisional flag
- **The reference table:** the source's combination table rendered statically with today's row highlighted — this is where the "matrix" visual lives
- **History strip:** last N days (default 20) as a color-coded row of classifications — reveals streaks (e.g., 5 consecutive bearish days) that a single-day read hides
- **Detail expander:** raw numbers per segment for today, so the classification is auditable at a glance
- **Market-context integration:** classification string appended to the existing market-context block passed into AI scan calls, formatted as: `FII positioning (unverified heuristic): BULLISH (equity buy / futures buy / options net-bearish)` — the "unverified heuristic" framing is mandatory, consistent with the RAG knowledge base META rules

---

## 7. SCHEDULING

- Windows Task Scheduler job ~19:30 IST trading days: run fetch→derive→classify→store
- Idempotent: re-running the same day updates that day's row only
- On fetch failure: retry ×3 with backoff, then write an explicit FAILED row surfaced in UI — silent absence is not acceptable
- Manual "refresh now" button in the tab for ad-hoc reruns

---

## 8. DECISION LOG

| # | Decision | Rationale |
|---|---|---|
| 1 | Segments = cash equity, INDEX futures, INDEX options (stock derivatives excluded) | Source table is a market-direction tool; index instruments carry the directional intent |
| 2 | NEUTRAL bands per segment (500 Cr / 5000 / 10000) | Source has no thresholds; sign-only classification flips on noise around zero. Starting values, calibrate against backfilled history |
| 3 | Futures/options stance from DAILY CHANGE in OI, not absolute OI | Table describes daily action; absolute OI reflects accumulated position |
| 4 | Options stance = net directional (call-long+put-short vs put-long+call-short) | The source's own image-2 definitions; must be labeled clearly in UI |
| 5 | Expiry-day rows flagged and excluded from future stats | Rollover mechanics ≠ directional intent |
| 6 | 8th combination left unmapped | Inventing a prediction would contaminate the source table with our guess |
| 7 | Predictions framed as unverified heuristic labels everywhere (UI + AI context) | No accuracy data exists; consistent with knowledge-base META rules |
| 8 | Provisional data used same-evening, flagged, optionally reconciled T+1 | Timeliness beats precision for a context signal |

---

## 9. ACCEPTANCE CRITERIA

**Engine (KIRO):**
1. For 5 sample historical days, derived stances hand-verified against NSE published files — numbers must match the raw payloads exactly
2. Classification covers every possible stance combination (8 B/S + all NEUTRAL variants) — property test: no input reaches an unhandled state
3. Expiry-day flagging matches the NSE expiry calendar for the backfilled period
4. Fetch-failure path produces the explicit FAILED row and UI warning (test by pointing at an invalid URL)
5. Re-run idempotency verified

**Product (Vivek):**
- Tab shows today's classification within ~30 min of NSE publication
- 20-day history strip readable at a glance
- AI market-context block contains the classification with the mandatory heuristic framing

---

## 10. EXPLICITLY OUT OF SCOPE (v1)

- Any accuracy/backtest claim for the predictions (requires the backfilled history first; a "classification vs next-day Nifty move" study is a natural v2 once ≥ 1 year of stored rows exists)
- DII, proprietary, and client category data (the table is FII-only; other categories are a v2 enrichment)
- Stock-level FII flows (bulk/block deals) — different data, different purpose
- Intraday updates — this is strictly a post-market daily signal
