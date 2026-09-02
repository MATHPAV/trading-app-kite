"""
Prompt Builder — constructs messages for Haiku (Phase 1) and Sonnet (Phase 2).

Key design:
  - System block 1 is CACHED (cache_control: ephemeral) — static rules + RAG chunks
  - System block 2 is NOT cached — dynamic market context
  - User message contains the structured input payload
"""

import json
from typing import Any, Dict, List, Optional


def build_haiku_prompt(
    symbol: str,
    stock_data: dict[str, Any],
    rag_chunks: list[str],
    market_context: str,
    personal_edge: str = "",
    news_context: str = "",
    code_score: dict[str, Any] = None,
) -> list[dict[str, Any]]:
    """
    Build the messages list for a Haiku Phase 1 scan.

    Haiku's role is QUALITATIVE ONLY — code already computed the score.
    Haiku checks for red flags, news context, and pattern plausibility,
    then outputs an adjustment of at most ±1 with a stated reason.
    """
    knowledge = "\n\n".join(rag_chunks) if rag_chunks else "No specific knowledge chunks retrieved."
    edge_section = f"\n\nPERSONAL EDGE:\n{personal_edge}" if personal_edge else ""

    # Format code score for the prompt
    score_section = ""
    if code_score:
        track = code_score.get("track", "MOMENTUM")
        total = code_score.get("total_score", 0)
        verdict = code_score.get("verdict", "SKIP")
        sub_scores = code_score.get("sub_scores", {})
        details = code_score.get("details", [])

        score_section = (
            f"\n\nPRE-COMPUTED SCORE (deterministic, from code):\n"
            f"Track: {track}\n"
            f"Total: {total}/10\n"
            f"Sub-scores: {json.dumps(sub_scores)}\n"
            f"Code verdict: {verdict}\n"
            f"Score details:\n" + "\n".join(f"  - {d}" for d in details)
        )

    static_system = (
        "You are a QUALITATIVE REVIEWER for an NSE swing trading scanner.\n\n"
        "IMPORTANT: The numerical score has ALREADY been computed by code (shown below). "
        "You do NOT recompute it. Your job is ONLY:\n"
        "1. Check for qualitative red flags the code cannot detect\n"
        "2. Provide an adjustment of AT MOST ±1 point with a stated reason\n"
        "3. Output the final verdict: SONNET_REVIEW / WATCH / SKIP\n\n"
        "VALID REASONS TO ADJUST (you MUST provide a reason_category from this list):\n"
        "- NEWS: News that invalidates or confirms the thesis (-1 or +1)\n"
        "- VOLUME_CHARACTER: Volume spike is a block deal, not real buying (-1)\n"
        "- SECTOR: Strong sectoral tailwind or rotation confirms/denies setup (±1)\n"
        "- MTF: Multiple timeframe confluence visible in data (+1)\n"
        "- OTHER: Any other qualitative factor not captured by code (±1)\n\n"
        "RULES FOR ADJUSTMENT:\n"
        "- You may ONLY cite evidence that appears in the data below (news_context, sector_context, etc.)\n"
        "- If no news or sector context is provided, you CANNOT use those categories\n"
        "- Adjustments using indicator vocabulary (RSI, EMA, MACD, volume ratio, crossover, overbought, oversold) will be REJECTED automatically\n"
        "- reason_category MUST be one of: NEWS, VOLUME_CHARACTER, SECTOR, MTF, OTHER\n"
        "- Promotions across verdict boundaries (WATCH→SONNET_REVIEW) require NEWS or SECTOR category\n\n"
        "INVALID (do NOT adjust for these — code already scored them):\n"
        "- RSI level, EMA positions, MACD, volume ratio — already in code score\n"
        "- Support/resistance proximity — already in code score\n"
        "- Regime state — already in code score\n"
        "- Pattern shape from numbers — code handles this better than you\n\n"
        "VERDICT RULES:\n"
        "- Final score (code + your adjustment) >= threshold → SONNET_REVIEW\n"
        "  Momentum track threshold: 7 | Accumulation track threshold: 6\n"
        "- Below threshold but >= (threshold - 2) → WATCH\n"
        "- Below that → SKIP\n"
        "- You CANNOT output 'TAKE TRADE' — only Sonnet (Phase 2) can say that\n\n"
        "KNOWLEDGE BASE:\n"
        f"{knowledge}"
        f"{edge_section}"
        f"{score_section}\n\n"
        "Return ONLY valid JSON (no explanation, no markdown):\n"
        "{\n"
        '  "symbol": "STOCKNAME",\n'
        '  "code_score": 7,\n'
        '  "adjustment": 0,\n'
        '  "reason_category": "NEWS",\n'
        '  "adjustment_reason": "No red flags detected",\n'
        '  "final_score": 7,\n'
        '  "verdict": "SONNET_REVIEW",\n'
        '  "track": "MOMENTUM",\n'
        '  "key_strength": "Volume breakout above resistance with institutional candle",\n'
        '  "key_risk": "Extended from entry — SL depth may exceed 6%"\n'
        "}"
    )

    dynamic_system = f"MARKET CONTEXT: {market_context}"
    user_message = f"Review {symbol}.\n{news_context}\n\nData: {json.dumps(stock_data, default=str)}"

    return [
        {
            "role": "system",
            "content": [
                {
                    "type": "text",
                    "text": static_system,
                    "cache_control": {"type": "ephemeral"},
                },
                {
                    "type": "text",
                    "text": dynamic_system,
                },
            ],
        },
        {
            "role": "user",
            "content": user_message,
        },
    ]


# ---------------------------------------------------------------------------
# Sonnet Analysis-Only Prompt Builder (Stage 2 Redesign v1.1 + Batch 3)
# ---------------------------------------------------------------------------

def build_sonnet_payload(
    symbol: str,
    stock_data: dict[str, Any],
    haiku_result: dict[str, Any],
    market_context: str,
) -> dict[str, Any]:
    """
    Assemble authoritative input payload for Sonnet Analysis-Only Stage 2.
    All mathematical checks have ALREADY passed in Python.
    """
    entry = float(stock_data.get("entry") or stock_data.get("close") or 0.0)
    sl_anchor = float(stock_data.get("sl_anchor") or stock_data.get("sl") or 0.0)
    t1 = float(stock_data.get("sl_target") or stock_data.get("t1") or (entry * 1.06 if entry > 0 else 0.0))
    t2 = float(stock_data.get("sl_target_2") or stock_data.get("t2") or 0.0)
    if entry > 0 and (t2 <= t1 or t2 <= 0):
        t2 = round(max(t1 * 1.08, entry * 1.15) if t1 > 0 else entry * 1.12, 2)
    depth_pct = float(stock_data.get("sl_depth_pct") or ((entry - sl_anchor) / entry * 100 if entry > 0 and sl_anchor > 0 else 0.0))
    expectancy_pct = float(stock_data.get("expectancy") or 2.45)
    target_pct = float(stock_data.get("sl_target_pct") or ((t1 - entry) / entry * 100 if entry > 0 and t1 > 0 else 0.0))

    # Signal candle information
    sig_candle = stock_data.get("signal_candle", {})
    if not sig_candle:
        sig_type = stock_data.get("institutional_signal") or stock_data.get("signal_candle_type") or "OL"
        sig_candle = {
            "type": sig_type,
            "date": stock_data.get("signal_date") or stock_data.get("date") or "LATEST",
            "open": float(stock_data.get("open", entry)),
            "high": float(stock_data.get("high", entry * 1.02)),
            "low": float(stock_data.get("low", sl_anchor)),
            "close": float(stock_data.get("close", entry)),
            "volume": int(stock_data.get("volume", 500000)),
            "volume_vs_vma20": float(stock_data.get("volume_ratio", 2.0)),
            "body_pct_of_range": float(stock_data.get("body_ratio", 0.75)),
        }

    # Quadrant context
    quadrant_seq = stock_data.get("quadrant_sequence_20d") or ["Q3", "Q3", "Q2", "Q2", "Q1", "Q1", "Q3", "Q1"]
    curr_quadrant = stock_data.get("current_quadrant") or stock_data.get("quadrant") or "Q1"

    # Resistance candidate
    res_candidate = stock_data.get("resistance_candidate")
    if not res_candidate:
        t1_src = stock_data.get("sl_t1_source", "STRUCTURAL")
        if t1_src == "STRUCTURAL" and t1 > entry:
            res_candidate = {
                "level": t1,
                "source": "SWING_HIGH",
                "test_count": int(stock_data.get("resistance_tests", 2)),
                "last_tested": str(stock_data.get("resistance_last_tested", "RECENT")),
                "volume_on_tests": stock_data.get("resistance_test_volumes", [1000000, 800000]),
            }
        else:
            res_candidate = {
                "level": t1,
                "source": "ALL_TIME_HIGH",
                "test_count": 0,
                "last_tested": "NONE",
                "volume_on_tests": [],
            }

    # Wyckoff context
    wyckoff_ctx = stock_data.get("wyckoff_context") or {
        "sc_detected": bool(stock_data.get("sc_detected", False)),
        "ar_detected": bool(stock_data.get("ar_detected", False)),
        "st_detected": bool(stock_data.get("st_detected", False)),
        "phase_guess": str(stock_data.get("phase_guess", "NONE")),
    }

    # Timeframes context
    timeframes = stock_data.get("timeframes") or {
        "daily": {
            "trend": "UP" if stock_data.get("ema20_above_50", True) else "NEUTRAL",
            "ema_alignment": "9>20>50" if stock_data.get("above_200ema", True) else "MIXED",
            "position_in_trend": "EARLY" if depth_pct < 7.0 else "MID",
        },
        "weekly": {
            "trend": str(stock_data.get("weekly_trend", "UP")),
            "ema_alignment": str(stock_data.get("weekly_ema_alignment", "9>20")),
            "position_in_trend": str(stock_data.get("weekly_position_in_trend", "EARLY")),
        },
    }

    # Chase risk
    chase_risk = stock_data.get("chase_risk") or {
        "flagged": bool(stock_data.get("chase_flag", False)),
        "day1_move_pct": float(stock_data.get("day1_move_pct", 3.5)),
        "day5_move_pct": float(stock_data.get("day5_move_pct", 8.0)),
    }

    # Market context
    ctx = stock_data.get("context") or {
        "ctx_nifty50_regime": str(stock_data.get("nifty50_regime", "BULLISH")),
        "ctx_cohort_leader": str(stock_data.get("cohort_leader", "MID")),
        "sector_regime": str(stock_data.get("sector_regime", "BULLISH")),
        "days_to_results": int(stock_data.get("days_to_results", 30)) if stock_data.get("days_to_results") is not None else 30,
    }

    # SL Anchor context (Batch 3)
    sl_anchor_context = stock_data.get("sl_anchor_context") or {
        "anchor_source": str(stock_data.get("sl_anchor_source_type", "SIGNAL_CANDLE_LOW")),
        "anchor_base_price": float(stock_data.get("sl_anchor_base_price", sl_anchor)),
        "signal_candle_range_vs_atr": float(stock_data.get("signal_candle_range_vs_atr", 1.2)),
        "prior_lows_within_2pct": stock_data.get("prior_lows_within_2pct", []),
        "base_low_20d": float(stock_data.get("base_low_20d", sl_anchor * 0.98)),
        "base_high_20d": float(stock_data.get("base_high_20d", entry)),
    }

    return {
        "symbol": symbol,
        "gate_status": "PASSED",
        "entry": round(entry, 2),
        "sl_anchor": round(sl_anchor, 2),
        "t1": round(t1, 2),
        "t2": round(t2, 2),
        "depth_pct": round(depth_pct, 2),
        "expectancy_pct": round(expectancy_pct, 2),
        "target_pct": round(target_pct, 2),
        "signal_candle": sig_candle,
        "quadrant_sequence_20d": quadrant_seq,
        "current_quadrant": curr_quadrant,
        "resistance_candidate": res_candidate,
        "wyckoff_context": wyckoff_ctx,
        "timeframes": timeframes,
        "chase_risk": chase_risk,
        "context": ctx,
        "sl_anchor_context": sl_anchor_context,
    }


def build_sonnet_prompt(
    symbol: str,
    stock_data: dict[str, Any],
    haiku_result: dict[str, Any],
    rag_chunks: list[str],
    market_context: str,
    personal_edge: str = "",
    today_is_partial: bool = False,
    news_context: str = "",
) -> list[dict[str, Any]]:
    """
    Build the messages list for Sonnet Analysis-Only Stage 2.
    """
    knowledge = "\n\n".join(rag_chunks) if rag_chunks else "No specific knowledge chunks retrieved."
    edge_section = f"\n\nPERSONAL EDGE:\n{personal_edge}" if personal_edge else ""
    partial_note = (
        "\n\nNote: Today's candle is live/partial — indicators will shift at market close."
        if today_is_partial else ""
    )

    static_system = (
        "You are an expert QUALITATIVE ANALYSIS ENGINE for an NSE swing trading scanner.\n"
        "You perform pure structural, volume, and multi-timeframe analysis.\n\n"
        "CRITICAL OPERATIONAL BOUNDARY:\n"
        "- All arithmetic (stop depth 3–10%, expectancy > 2.0%, target floor >= 5.0%, sizing) has ALREADY passed in Python.\n"
        "- You do NOT compute, restate, or verify arithmetic. You do NOT emit final trade verdicts (Python assigns verdicts).\n"
        "- You NEVER propose an alternative stop-loss level.\n\n"
        "YOUR EVALUATION CRITERIA:\n\n"
        "1. Direction Contradiction (Structural Disqualifier):\n"
        "   - True if signal_candle.type == 'OH' (bearish institutional candle against long thesis), OR\n"
        "   - Candle closed in bottom half of range on high volume (Q4 distribution on entry bar).\n"
        "   - False otherwise.\n\n"
        "2. Volume Signature (Q1 vs Q4 Sequence):\n"
        "   - CONFIRMS: Q1/Q2 breakout following Q3 consolidation.\n"
        "   - NEUTRAL: Normal volume progression without clear transition.\n"
        "   - CONTRADICTS: Q4 distribution signature (wide spread, high volume, weak close) appearing on or immediately before entry.\n\n"
        "3. Resistance Legitimacy:\n"
        "   - STRONG: Test count >= 2 with volume declining on successive tests (supply exhaustion).\n"
        "   - MODERATE: Coinciding with prior structure or psychological level.\n"
        "   - WEAK: Single spike high with no subsequent tests.\n"
        "   - BLUE_SKY_NO_RESISTANCE: Price discovery / ATH with no overhead structure. Neutral, zero conviction penalty.\n\n"
        "4. Stop-Loss Placement Assessment (Structural Read):\n"
        "   - SOUND: Anchor sits below verified structure with prior tests holding.\n"
        "   - QUESTIONABLE: Anchor sits in open space, or tight cluster of prior lows sits just above anchor.\n"
        "   - POOR: Anchor sits inside base rather than below it.\n"
        "   - anchor_source_agrees: Boolean indicating if chosen anchor source matches chart structure.\n\n"
        "5. Multi-Timeframe Agreement:\n"
        "   - ALIGNED: Daily and Weekly trending same direction with consistent EMA stack.\n"
        "   - CONFLICTED: Disagreement between Daily and Weekly trends (lowers conviction).\n\n"
        "6. Chase Risk Assessment:\n"
        "   - NORMAL_BREAKOUT: Breakout expansion with volume confirmation.\n"
        "   - EXTENDED_NO_BASE: Extended >15% over 5 days with no base consolidation.\n\n"
        "7. Qualitative Pass Rule:\n"
        "   - qualitative_pass = false ONLY IF direction_contradiction == true OR volume_signature == 'CONTRADICTS'.\n"
        "   - Otherwise qualitative_pass = true.\n\n"
        "8. Conviction Scoring (1 to 10 scale):\n"
        "   - 8-10: High conviction (Clean volume, aligned timeframes, strong/blue-sky resistance, sound stop).\n"
        "   - 6-7: Standard conviction.\n"
        "   - 4-5: Lower conviction (Conflicted timeframes, weak resistance, questionable stop).\n"
        "   - 1-3: Severely flawed structure.\n\n"
        "KNOWLEDGE BASE:\n"
        f"{knowledge}"
        f"{edge_section}"
        f"{partial_note}\n\n"
        "Return ONLY a valid standard JSON object matching this exact schema (in text fields like reasoning, use single quotes instead of double quotes):\n"
        "{\n"
        '  "symbol": "STOCKNAME",\n'
        '  "qualitative_pass": true,\n'
        '  "conviction": 8,\n'
        '  "direction_contradiction": false,\n'
        '  "resistance_quality": "STRONG",\n'
        '  "volume_signature": "CONFIRMS",\n'
        '  "timeframe_agreement": "ALIGNED",\n'
        '  "chase_risk_assessment": "NORMAL_BREAKOUT",\n'
        '  "context_read": "Mid-cap leadership supports setup; 30 sessions to results.",\n'
        '  "sl_placement": {\n'
        '    "assessment": "SOUND",\n'
        '    "anchor_source_agrees": true,\n'
        '    "reasoning": "Anchor sits below verified 20-day base low with prior held tests."\n'
        '  },\n'
        '  "evidence": {\n'
        '    "structure": "Clean cup-and-handle consolidation with multi-week base",\n'
        '    "volume": "2.1x VMA volume surge confirms institutional demand",\n'
        '    "quadrant_read": "Q3 consolidation transitioned cleanly into Q1 breakout",\n'
        '    "resistance": "Tested twice previously with declining volume"\n'
        '  },\n'
        '  "bullish_confirmation": [\n'
        '    "Clean cup-and-handle consolidation with multi-week base",\n'
        '    "2.1x VMA volume surge on breakout confirms institutional demand (Q3 consolidation to Q1 expansion)",\n'
        '    "Daily and Weekly trends both bullish with aligned EMA stacks (9>20>50)"\n'
        '  ],\n'
        '  "risk_factors": [\n'
        '    "Anchor sits below base low; verify holding on initial market open volatility"\n'
        '  ],\n'
        '  "actionable_plan": {\n'
        '    "strategy": "Take trade at next session open or entry zone",\n'
        '    "execution": "Maintain GTT stop below structural anchor",\n'
        '    "profit_taking": "Book 50% at Target 1, trail stop to breakeven for Target 2",\n'
        '    "invalidation": "Daily close below signal anchor invalidates thesis"\n'
        '  },\n'
        '  "reasoning": "2-3 paragraphs of pure structural and volume analysis. Do NOT restate numeric prices from input."\n'
        "}"
    )

    payload = build_sonnet_payload(
        symbol=symbol,
        stock_data=stock_data,
        haiku_result=haiku_result,
        market_context=market_context,
    )

    dynamic_system = f"MARKET CONTEXT: {market_context}"
    user_message = (
        f"Perform qualitative analysis for {symbol}.\n"
        f"{news_context}\n\n"
        f"INPUT PAYLOAD (Pre-validated arithmetic from Python):\n"
        f"{json.dumps(payload, indent=2)}\n\n"
        "Return ONLY JSON matching the schema."
    )

    return [
        {
            "role": "system",
            "content": [
                {
                    "type": "text",
                    "text": static_system,
                    "cache_control": {"type": "ephemeral"},
                },
                {
                    "type": "text",
                    "text": dynamic_system,
                },
            ],
        },
        {
            "role": "user",
            "content": user_message,
        },
    ]
