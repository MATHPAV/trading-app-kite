# Implementation Plan — 5-Year Backtested AI Strategy Discovery & Multi-Factor Weekly Post-Mortem Engine

An institutional **AI Strategy Discovery & 5-Year Backtest Engine** running on **Groq API** (`openai/gpt-oss-120b` / `meta-llama/llama-3.3-70b-instruct`). 

The engine analyzes all candidate stocks recommended during the week (`TAKE TRADE` and `WAIT/WATCH`) across multi-factor dimensions (VSA/RSI/EMA indicators, news events, sector rotation, external market shocks), detects common patterns shared across multiple stocks, backtests identified patterns against **5 years of historical NSE data (2021–2026)**, and embeds statistically validated rules into the Knowledge Base (`personal_edge.md`).

---

## 1. System Architectural Diagram

```mermaid
flowchart TD
    subgraph Data Collection Layer
        A1["scan_history Table\n(All TAKE TRADE & WAIT stocks for the week)"]
        A2["Kite API / Historical Cache\n(5-day post-scan OHLCV candles)"]
        A3["News & Sector Engine\n(Finnhub + NSE Announcements + Sector RS)"]
    end

    subgraph Feature Synthesis
        B["1. Multi-Factor Feature Collector\n(analytics/weekly_feature_collector.py)"]
        A1 --> B
        A2 --> B
        A3 --> B
    end

    subgraph Groq LLM Discovery Layer
        C1["Prompt 1: Candidate Post-Mortem\n(Indicators + News + Shock Tagging)"]
        C2["Prompt 2: Cross-Stock Pattern Mining\n(Hypothesis & Rule Generator)"]
        B --> C1
        C1 --> C2
        C2 -->|"Groq API (gpt-oss-120b / llama-3.3-70b)"| D["Structured Pattern Hypotheses (JSON)"]
    end

    subgraph 5-Year Historical Validation Layer
        E["3. 5-Year Path-Dependent Backtester\n(backtest/five_year_backtester.py)"]
        F["market_data/historical_5yr.db\n(2021–2026 Daily Candle History)"]
        D --> E
        F --> E
        E --> G{"4. 6-Gate Statistical Firewall\n• N >= 30 trades\n• Win Rate >= 60%\n• Net Expectancy >= +1.5R\n• Multi-Regime Pass"}
    end

    subgraph Knowledge Base & UI Output
        H["5. Knowledge Synthesizer\n(synthesis/knowledge_synthesizer.py)"]
        I["Streamlit Intelligence Tab\n(Multi-Factor Table & 5-Yr Backtest Lab)"]
        J["Knowledge Base\n(personal_edge.md & kb_proposals Table)"]
        G -->|PASSED| H
        H --> I
        H --> J
        G -->|FAILED| K["Flagged Unreliable / Low Sample"]
    end
```

---

## 2. Model & Execution Infrastructure

- **Provider**: **Groq API** (`groq_scanner.py` integration)
- **Primary Model**: `openai/gpt-oss-120b` (or `meta-llama/llama-3.3-70b-instruct`)
- **API Cost**: **$0.00 (Free Tier on Groq)**
- **Execution Speed**: **>300 tokens/sec** (~1–2 seconds total per weekly analysis)

---

## 3. System Prompts Specification

### Prompt 1: Multi-Factor Candidate Post-Mortem Prompt
**Purpose**: Analyzes individual candidate setups against actual 5-day outcomes, technical indicators, sector relative strength, and news headlines. Evaluates whether moves were driven by technical structure, sector rotation, or external shocks.

```text
You are an expert INSTITUTIONAL POST-MORTEM ANALYST for an NSE swing trading engine.

INPUT DATA:
Symbol: {symbol} | Original Verdict: {original_verdict} | Setup Pattern: {pattern}
Original Plan: Entry ₹{entry} | SL ₹{sl} | T1 ₹{t1} | Expected Depth: {depth_pct}%
Indicators at Scan: VSA Quadrant: {vsa_quadrant} | RSI: {rsi} | Volume/VMA20: {volume_ratio} | EMA Stack: {ema_stack}
Sector Context: {sector_name} (5-Day Relative Strength vs Nifty 50: {sector_rs_5d}%)
News Headlines During Week: {news_headlines}
Actual 5-Day Trajectory:
- Day 1 Open: ₹{d1_open} | High: ₹{d1_high} | Low: ₹{d1_low} | Close: ₹{d1_close} | Vol: {d1_vol}
- Day 5 Close: ₹{d5_close} | Max High: ₹{max_high} | Min Low: ₹{min_low}
- Event Outcome: {actual_outcome} (e.g. BREAKOUT_SUCCESS / SL_HIT_GAP_DOWN / FAKEOUT / STAGNANT)

YOUR TASK:
Perform multi-factor post-mortem evaluation answering:
1. Primary Driver: Was the 5-day price action driven by TECHNICAL_STRUCTURE, SECTOR_ROTATION, COMPANY_NEWS, or MACRO_SHOCK?
2. Indicator Read: How did RSI, VSA quadrant sequence, and volume ratio behave preceding the move?
3. Failure/Success Reason: Why did the setup hit target or fail? (e.g. "Low-volume VCP breakout failed because sector rotated into PSU banks; RSI divergence preceded gap-down").

Return ONLY valid JSON matching this schema:
{
  "symbol": "STOCKNAME",
  "primary_driver": "TECHNICAL_STRUCTURE | SECTOR_ROTATION | COMPANY_NEWS | MACRO_SHOCK",
  "external_shock_flag": false,
  "shock_description": "None or description of rate hike/earnings surprise",
  "indicator_behavior_summary": "Q3 consolidation transitioned to Q1 breakout with RSI expanding above 60.",
  "outcome_verdict": "BREAKOUT_SUCCESS",
  "key_learnings": "Breakout confirmed by strong sector tailwind (+3.2% vs Nifty)."
}
```

---

### Prompt 2: Cross-Stock Pattern Discovery & Hypothesis Generator Prompt
**Purpose**: Evaluates candidate post-mortems as a **weekly cohort** to detect shared patterns across multiple stocks and formulate quantitative parameter hypotheses for 5-year backtesting.

```text
You are a QUANTITATIVE PATTERN DISCOVERY & STRATEGY HYPOTHESIS ENGINE.

INPUT DATA:
Weekly Cohort Post-Mortem Summaries for {candidate_count} scanned stocks:
{cohort_post_mortems_json}

YOUR TASK:
1. Analyze the cohort to discover COMMON PATTERNS shared across MULTIPLE stocks during the week.
2. Distinguish robust structural patterns from random noise or single-stock news shocks.
3. Formulate 2-3 PRECISE, EXECUTABLE STRATEGY HYPOTHESES for backtesting against 5 years of historical data.

REQUIREMENTS FOR HYPOTHESES:
- Each hypothesis MUST contain exact numeric filters for:
  • stop_depth_pct_min / stop_depth_pct_max
  • min_vma_volume_ratio
  • required_vsa_quadrant
  • min_sector_rs_5d_pct
  • max_chase_5d_pct

Return ONLY valid JSON matching this schema:
{
  "weekly_summary": "Overview of cohort performance across sectors...",
  "cross_stock_patterns": [
    {
      "pattern_id": "PATTERN_1",
      "name": "High Volume VCP Breakout with Sector Tailwind",
      "affected_symbols": ["MEDANTA", "LAURUSLABS", "WABAG"],
      "observed_win_rate_pct": 85.0,
      "core_observation": "Stocks in top-performing sectors with volume >2.2x VMA20 and stop depth between 4-8% had 85% breakout success."
    }
  ],
  "backtest_hypotheses": [
    {
      "hypothesis_id": "HYP_01",
      "rule_name": "Sector RS + VMA Breakout Gate",
      "parameters": {
        "stop_depth_min_pct": 4.0,
        "stop_depth_max_pct": 9.0,
        "min_volume_vma_ratio": 2.0,
        "required_vsa_quadrant": ["Q1", "Q2"],
        "min_sector_rs_5d_pct": 1.5,
        "max_chase_5d_pct": 10.0
      },
      "hypothesis_rationale": "Filtering for strong sector momentum eliminates fakeouts in sluggish industries."
    }
  ]
}
```

---

### Prompt 3: Knowledge Base Proposal & Rule Synthesizer Prompt
**Purpose**: Formats a 5-year backtest result that passed the 6-gate statistical firewall into a clean rule proposal for your `personal_edge.md` Knowledge Base.

```text
You are a KNOWLEDGE BASE SYNTHESIZER for an institutional swing trading edge repository.

INPUT DATA:
Strategy Name: {rule_name}
5-Year Backtest Results (2021–2026):
- Total Trades (N): {sample_n} (Gate Pass: >= 30)
- Decisive Win Rate: {win_rate_pct}% (Gate Pass: >= 60%)
- Net Realized Expectancy: {expectancy_r}R (Gate Pass: >= +1.5R)
- Total 5-Year P&L: ₹{total_pnl} | Max Drawdown: {max_drawdown_pct}%
- Multi-Regime Breakdown: Bullish (n={n_bull}, WR={wr_bull}%), Flat/Bearish (n={n_bear}, WR={wr_bear}%)

YOUR TASK:
Synthesize this validated 5-year backtested strategy into a concise, institutional Knowledge Base rule entry formatted for `personal_edge.md`.

Return ONLY valid JSON matching this schema:
{
  "proposal_title": "A7 · Sector Momentum & High-VMA Breakout Preference",
  "target_section": "SECTION A — HARD RULES",
  "rule_text": "PREFER setups where Sector 5d RS > +1.5% and Volume > 2.0x VMA20 (5-Yr Backtest: n=48, WR=68.5%, Exp=+1.75R, MaxDD=7.8%).",
  "backtest_summary": "5-Year historical backtest across 2021-2026 confirms strong edge in outperforming sectors across both Bullish and Flat market regimes.",
  "status": "PROPOSED_FOR_APPROVAL"
}
```

---

## 4. Proposed Code Modules

### 1. Multi-Factor Feature Collector (`analytics/weekly_feature_collector.py`)
- **[NEW]** Gathers VSA bar quadrants, RSI, EMA alignment, volume ratios, news headlines (Finnhub + NSE), and 5-day sector relative strength for all candidate stocks scanned during the week.

### 2. Groq LLM Pattern Discovery Engine (`analytics/weekly_llm_insights.py`)
- **[NEW]** Connects to Groq API using `openai/gpt-oss-120b` to execute Prompt 1 & Prompt 2, outputting multi-factor post-mortems and backtest parameter hypotheses.

### 3. 5-Year Historical Backtester (`backtest/five_year_backtester.py`)
- **[NEW]** Executes path-dependent historical backtests across 5 years of daily candles (2021–2026) stored in `market_data/historical_5yr.db` with 0.24% fees + slippage.

### 4. Knowledge Base Integration (`synthesis/knowledge_synthesizer.py`)
- **[MODIFY]** Evaluates backtest results against the 4 statistical gates ($N \ge 30$, $\text{WR} \ge 60\%$, $\text{Exp} \ge +1.5R$, Multi-Regime) and creates rule proposals in `kb_proposals` table.

### 5. Streamlit Intelligence UI (`ui/intelligence_tab.py`)
- **[MODIFY]** Renders Multi-Factor Post-Mortem Table, Cross-Stock Patterns, 5-Year Equity Curves, and Knowledge Base Approval Buttons.

---

## 5. Verification & Testing Plan

### Automated Unit Tests
- `tests/test_weekly_feature_collector.py`: Verifies indicator, news, and sector relative strength parsing.
- `tests/test_weekly_llm_insights.py`: Tests Groq payload construction and JSON response parsing.
- `tests/test_5yr_backtester.py`: Tests 5-year path-dependent simulation on historical candles.

### Manual Verification Command
```bash
python analytics/weekly_llm_insights.py --test-run
```
- Validates end-to-end execution: Candidate loading $\rightarrow$ Groq pattern discovery $\rightarrow$ 5-Year backtesting $\rightarrow$ KB Proposal generation.
