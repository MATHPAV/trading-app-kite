# SESSION CHANGELOG — July 16, 2026

## ISSUES FACED & LEARNINGS

### 1. Zombie Streamlit Process (Critical — cost 45 min debugging)
**Issue:** Code changes weren't reflecting in the app. Killed "python" and "streamlit" processes, cleared `__pycache__`, restarted — still showed old code.
**Root cause:** A Streamlit worker process (PID 31380) was holding port 8501 but NOT appearing under process names "python" or "streamlit" in `Get-Process`.
**Fix:** Used `netstat -ano | findstr ":8501"` to find the actual PID, then `taskkill /PID /F`.
**Learning:** Always check port ownership with `netstat`, not process names. Streamlit spawns child processes that may register under different names.
**Prevention:** Kill by port: `netstat -ano | findstr :8501` → `taskkill /PID <pid> /F`

---

### 2. Sonnet Prompt Too Strict — ALL Stocks Returned SKIP (Critical — cost $5+ in wasted scan)
**Issue:** Evening scan sent 68 stocks to Sonnet, ALL returned `verdict: "SKIP"`. Zero usable results.
**Root cause:** Sonnet prompt said "If depth >6% OR R:R <2.0 → SKIP". Sonnet couldn't accurately compute signal-candle-based SL from summary data, so it defaulted to SKIP for safety.
**Fix:** Softened rules — depth 6-8% still TAKE TRADE (with note), R:R 1.5-2.0 still TAKE TRADE. SKIP only if thesis fundamentally broken. Added "Default to TAKE TRADE" instruction.
**Learning:** Never tell an LLM to SKIP by default when it receives incomplete data. The LLM will take the safe path. Default should be the action you want, with SKIP as the exception.
**Prevention:** Code computes SL deterministically now — Sonnet just uses the pre-computed value.

---

### 3. Verdict Naming Mismatch — Act Tab Empty
**Issue:** Act tab showed "No stocks" despite 55 TAKE TRADE in DB.
**Root cause:** Two-part bug:
1. `render_act_tab()` was overwriting Sonnet's verdict ("TAKE TRADE") with haiku_verdict ("SONNET_REVIEW") via `sonnet_data["verdict"] = r["haiku_verdict"]`
2. Session state caching — old empty `sonnet_results` dict persisted across tab switches
**Fix:** Use Sonnet's own verdict from JSON. Load directly from DB on every render (bypass session state).
**Learning:** When you rename verdicts (TAKE TRADE → SONNET_REVIEW for Phase 1), ensure downstream consumers still filter for the correct final verdict. The authoritative verdict should come from the last stage (Sonnet), not earlier stages.

---

### 4. Kite Rate Limiting — "Too many requests"
**Issue:** Scanner failed silently. `get_historical()` and `get_quote()` called `is_authenticated()` (which hits `/profile` API) on EVERY call. 100+ stocks = 100+ profile calls = rate limit.
**Root cause:** Auth check was designed for safety but became a bottleneck at scale.
**Fix:** Replaced live `is_authenticated()` check with simple token-presence check (`if not self._access_token`). The actual API call will fail with auth error if token is bad.
**Learning:** Never make a network call for authentication on every data request. Check once at startup, then trust the token until it fails.

---

### 5. NSE API Endpoints Blocked (404/403)
**Issue:** Option chain and participant OI APIs returned 404. FII/DII API worked.
**Root cause:** NSE changed/blocked their JSON API endpoints for option-chain and participant-wise OI. Cloudflare protection active.
**Fix:** 
- Found that NSE **archive CSVs** work without auth: `https://archives.nseindia.com/content/nsccl/fao_participant_oi_DDMMYYYY.csv`
- Built option chain from Kite Connect (instruments + quotes)
- FII/DII API still works with session cookies from `/option-chain` page
**Learning:** NSE actively fights programmatic access to their APIs. Use archive CSVs (always work) and broker APIs (Kite) as primary sources. NSE JSON APIs are unreliable.

---

### 6. Haiku Cost Explosion — 64 Stocks Sent to LLM
**Issue:** 64 stocks hit Groq/Haiku, burning tokens unnecessarily.
**Root cause:** Code scorer threshold was too low (6/10 for momentum), AND both SONNET_REVIEW + WATCH were sent to Haiku.
**Fix:** 
1. Only SONNET_REVIEW goes to Haiku (WATCH bypasses entirely)
2. Raised thresholds: Momentum 6→7, Accumulation 5→6
3. Wired the UI slider to actually control the threshold
**Learning:** Every stock that touches an LLM costs money. The code scorer should be the aggressive filter — only the cream reaches the LLM.

---

### 7. SL Computed by LLM — Inconsistent and Often Wrong
**Issue:** Sonnet was guessing SL placement from summary data. Couldn't identify signal candles or swing lows from a JSON summary.
**Root cause:** The prompt told Sonnet to "compute SL from signal candle low − 0.5×ATR" but never gave it the actual candle data.
**Fix:** Built `scanner/sl_calculator.py` — computes SL deterministically in code using: signal_candle_low (from OL detector) → pivot_support → swing_low, with ATR buffer. Passes pre-computed `sl_anchor`, `sl_depth_pct`, `sl_rr_ratio` to Sonnet.
**Learning:** If a calculation has a deterministic formula, compute it in code. LLMs should judge, not calculate.

---

### 8. Color Theme Unreadable — SUPER BEARISH Invisible
**Issue:** FII classification colors used dark reds (#4a0000) on dark background (#1b1b1b). Effectively invisible.
**Fix:** Switched entire theme to Slate Terminal palette (colorthemepicker.com). Key colors: bg #0a0f14, text #eaf7ef, positive #7ee081, negative #f87171, accent #ffb703. 17:1 contrast ratio.
**Learning:** Dark-on-dark is invisible. Always test colors against the actual background. Use a proper theme system with verified contrast ratios.

---

### 9. CSS Font Override Breaking Streamlit Widgets
**Issue:** File uploader button text overlapping, indicator names garbled.
**Root cause:** Global CSS `* { font-family: ... !important }` overrode Streamlit's internal widget fonts (icon fonts, button padding calculations).
**Fix:** Removed `*` wildcard font override. Only force font on headings and let the body font cascade naturally.
**Learning:** Never use `* { ... !important }` in Streamlit. It breaks internal widget rendering.

---

### 10. News API Rate Limited
**Issue:** IndianAPI returning 429 (rate limit exceeded). RSS feeds returning stale data.
**Root cause:** Free tier quota exhausted. ET RSS URL changed. Google News RSS had 2-hour staleness threshold.
**Fix:** Updated RSS URLs, relaxed staleness to 24h, added MoneyControl as third source.
**Learning:** News APIs have tight free-tier limits. Cache aggressively, diversify sources.

---

## ALL CHANGES MADE TODAY (Old → New)

### New Files Created
| File | Purpose |
|------|---------|
| `scanner/code_scorer.py` | Two-track deterministic scoring (Momentum + Accumulation) |
| `scanner/sl_calculator.py` | Rule-based SL computation (anchor + depth + R:R + sizing) |
| `indicators/institutional_candle.py` | OL/OH candle detector (Killer Web) |
| `indicators/pivot_levels.py` | 2-bar fractal pivot S/R finder |
| `indicators/rsi_spnp.py` | RSI-SPNP regime classifier (bullish/bearish/mixed) |
| `indicators/rsi_fast_ma.py` | Fast MA of RSI (period 2.618) |
| `data/nse_fetcher.py` | NSE data fetcher (FII/DII, participant OI via archive CSV) |
| `data/nse_browser_fetcher.py` | Selenium-based NSE scraper (fallback) |
| `data/kite_option_chain.py` | Option chain built from Kite instruments + quotes |
| `data/market_data_pipeline.py` | FII matrix + market mood pipeline |
| `ui/market_tab.py` | Market Direction tab (FII + Mood + VIX) |
| `ui/sector_tab.py` | Sector Rotation tab (quadrant view, heatmap) |
| `ui/charts_tab.py` | Charts tab (lightweight-charts, RSI + Fast MA) |
| `sector_map.py` | Stock → sector mapping + NSE sectoral indices |
| `scheduler/fii_mood_scheduler.py` | Daily 7:30 PM auto-fetch via Windows Task Scheduler |
| `tests/test_haiku_enforcement.py` | 13 fixture tests for adjustment enforcement |

### Architecture Changes (Old → New)

| Component | Old | New |
|-----------|-----|-----|
| **Scanner pipeline** | Haiku scores everything (LLM math) | Code scores first → Groq reviews top stocks → Sonnet deep-dives |
| **Phase 1 model** | Claude Haiku ($0.25/1M input) | Groq Llama 3.3 70B (free tier) |
| **Phase 1 role** | Compute score 1-10 + verdict | Qualitative ±1 adjustment only (code computed the score) |
| **Phase 1 verdict** | TAKE TRADE / WAIT / SKIP | SONNET_REVIEW / WATCH / SKIP |
| **Who says TAKE TRADE** | Haiku (Phase 1) | Only Sonnet (Phase 2) |
| **SL computation** | LLM guesses from prompt | Code: signal_candle_low − 0.5×ATR (deterministic) |
| **Scoring** | Single track (momentum only) | Two tracks: Momentum (7/10) + Accumulation (6/10) |
| **Cost per scan** | ~$5-8 (all stocks hit Haiku) | ~$0.80-1.50 (code filters 80%, Groq free, only top hit Sonnet) |
| **Tabs** | 10 tabs | 7 tabs (Watchlist/Scanner/Act/Market/Charts/Journal/Reports) |
| **Watchlist layout** | 3 big KPI cards + bloated rows | Terminal-density: stat chips + dense table sorted by Dist-to-SL |
| **Theme** | Zerodha Kite Dark (#1b1b1b) | Slate Terminal (#0a0f14, 17:1 contrast) |
| **Auth check** | `is_authenticated()` on every API call | Token-presence check only (no network call) |
| **Threshold control** | Slider existed but was ignored | Slider directly controls code scorer verdict |
| **FII data source** | NSE JSON API (blocked) | NSE archive CSV (works) + Kite option chain |
| **Scan history logging** | Only logged Haiku results | Logs all scan_summary (full picture) |

### Prompt Changes (Old → New)

| Prompt | Old | New |
|--------|-----|-----|
| **Haiku** | 200-line scoring rubric, LLM computes 1-10 | "Code scored it. You adjust ±1 max with reason_category." |
| **Sonnet** | "SKIP if depth >6% or R:R <2.0" | "Default TAKE TRADE. Use pre-computed sl_anchor. WAIT if >10% depth. SKIP only if broken." |
| **SL instruction** | "Compute SL from signal candle low" (LLM can't) | "sl_anchor is pre-computed in the data. Use it." |

### Key Files Modified

| File | Changes |
|------|---------|
| `ui/app.py` | 7 tabs, Slate Terminal CSS, top bar with MARKET CLOSED/LIVE |
| `ui/watchlist_tab.py` | Terminal-density rewrite, Act tab with direct DB load |
| `ui/scanner_tab.py` | Code scorer + SL calc wired, threshold slider connected, only SONNET_REVIEW to Groq |
| `scanner/prompt_builder.py` | Both prompts rewritten for new architecture |
| `scanner/haiku_scanner.py` | Groq primary + Anthropic fallback, enforcement logic |
| `data/kite_handler.py` | Removed `is_authenticated()` from every call |
| `config.py` | Added GROQ_MODEL |
| `alerts/scheduled_alerts.py` | Sector tags in alerts |
| `alerts/event_alerts.py` | Sector tags in all alert types |
| `news/macro_news.py` | Fixed RSS URLs, 24h staleness, added MoneyControl |

### RAG Knowledge Base Additions
| File added to `knowledge/converted/` | Source |
|--------------------------------------|--------|
| `swing/RULE_BASED_SL_STRATEGY.md` | SL strategy v1.0 |
| `swing/NAGA_PRASAD_KNOWLEDGE_BASE_RAG.md` | Full Naga Prasad methodology |
| `swing/KILLER_WEB_INSTITUTIONAL_CANDLE_SPECIFICATION.md` | Killer Web strategy |
| `sectors/SECTOR_ROTATION_MODULE_SPECIFICATION.md` | Sector rotation spec |
| `sectors/FII_POSITIONING_MATRIX_SPECIFICATION.md` | FII matrix spec |
| `sectors/MARKET_MOOD_MODULE_SPECIFICATION.md` | Market mood spec |

---

## PRINCIPLES ESTABLISHED TODAY

1. **Code computes, AI judges.** Every deterministic calculation (score, SL, depth, R:R) lives in Python. The LLM only does what code can't — qualitative assessment.

2. **Every LLM judgment leaves an auditable trail.** `reason_category`, `adjustment_reason`, `boundary_cross` — all logged, all reviewable.

3. **Default to action, not rejection.** An LLM with strict rejection rules will reject everything when uncertain. Default to the desired outcome; reject only on clear evidence.

4. **Kill by port, not by name.** `netstat -ano` is the truth. Process names lie.

5. **Test enforcement before opening the tap.** The fixture tests verify the safety logic works BEFORE real data flows through it.

6. **Archive CSVs > JSON APIs.** NSE's JSON endpoints are unreliable. Their archive CSVs always work.

7. **Session state is the enemy.** For data that must be fresh, read from DB directly. Session state caches stale data across tab switches and reruns.
