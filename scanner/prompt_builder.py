"""
Prompt Builder — constructs messages for Haiku (Phase 1) and Sonnet (Phase 2).

Key design:
  - System block 1 is CACHED (cache_control: ephemeral) — static rules + RAG chunks
  - System block 2 is NOT cached — dynamic market context
  - User message contains the stock-specific data
"""

import json
from typing import Any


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

    Returns:
        List of message dicts ready for the Anthropic API.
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
    Build the messages list for a Sonnet Phase 2 deep dive.

    Returns:
        List of message dicts ready for the Anthropic API.
    """
    knowledge = "\n\n".join(rag_chunks) if rag_chunks else "No specific knowledge chunks retrieved."
    edge_section = f"\n\nPERSONAL EDGE:\n{personal_edge}" if personal_edge else ""
    partial_note = (
        "\n\nNote: Today's candle is live/partial — indicators will shift at market close."
        if today_is_partial else ""
    )

    static_system = (
        "You are an expert NSE swing/positional trader performing a deep-dive analysis.\n"
        "Provide a comprehensive trade setup with structured sections.\n\n"
        "YOUR ROLE: You are the ONLY stage that can issue a TAKE TRADE verdict.\n"
        "The stock passed Phase 1 (code scoring + Haiku qualitative review) as SONNET_REVIEW.\n"
        "You must now verify the trade is executable.\n\n"
        "PRE-COMPUTED SL (from code — use these values, do NOT recalculate):\n"
        "The data field 'sl_anchor' contains the computed stop-loss level.\n"
        "The data field 'sl_anchor_source' explains how it was derived.\n"
        "The data field 'sl_depth_pct' is the distance from entry to SL as a percentage.\n"
        "The data field 'sl_rr_ratio' is the risk:reward ratio using nearest resistance as target.\n"
        "The data field 'sl_quantity' is the position size per ₹12,000 risk.\n\n"
        "USE THE PRE-COMPUTED SL:\n"
        "- Set your 'sl' field = the 'sl_anchor' value from the data\n"
        "- Set your 'entry' = current close or a nearby pullback level\n"
        "- Set 't1' = nearest resistance at distance ≥ 2.5% from entry\n"
        "- Set 't2' = next resistance beyond t1\n"
        "- Report the sl_depth_pct and rr_ratio from the data in your trade_setup\n"
        "- POST-GATE RISK FACTORS (grade only setups that passed the gates):\n"
        "  CRITICAL (any one → HIGH, direction_contradiction → SKIP per gate):\n"
        "    - direction_contradiction = true (bearish institutional candle against long thesis)\n"
        "    - Day move > 5% (chase risk — stock already ran)\n"
        "    - Known event (results/board meeting) within 3 sessions\n"
        "  STANDARD (+1 each):\n"
        "    - Volume surge with weak close (close in bottom 2/3 of range) or occurring AT resistance\n"
        "    - Depth in the upper band (5–6%)\n"
        "    - t1_basis = projected (no structural target — only 2R projection)\n"
        "  HEURISTIC (max +1 combined, regardless of how many fire):\n"
        "    - Sector context negative (Lagging/Weakening quadrant)\n"
        "    - Higher-timeframe regime disagreement\n"
        "  CLASSIFICATION: LOW = 0 standard | MEDIUM = 1–2 standard | HIGH = ≥3 standard or any critical\n"
        "  NOTE: Volume surge WITH strong close at/near support is risk-NEUTRAL — already in code score.\n\n"
        "VERDICT RULES:\n"
        "- TAKE TRADE: R:R ≥ 2.0 AND depth ≤ 6.0% AND target gain (T1 % above entry) ≥ 2.5%.\n"
        "- WAIT: ONLY if R:R < 2.0 at current entry (suggest pullback entry where R:R improves). Must include entry_zone: [low, high].\n"
        "- SKIP: direction_contradiction = true (bearish signal candle on long thesis), OR target gain < 2.5%, OR no valid pattern.\n"
        "- CRITICAL: If data field 'direction_contradiction' = true → a bearish institutional candle (OH) exists against your long thesis. "
        "This is a distribution warning. Verdict MUST be SKIP unless a NEWER bullish signal candle exists.\n\n"
        "TRADING RULES:\n"
        f"{knowledge}"
        f"{edge_section}"
        f"{partial_note}\n\n"
        "Return ONLY valid JSON with these fields:\n"
        "{\n"
        '  "symbol": "STOCKNAME",\n'
        '  "cmp": 1234.5,\n'
        '  "score": 8.5,\n'
        '  "verdict": "TAKE TRADE",\n'
        '  "bias": "BULLISH",\n'
        '  "pattern_setup": {\n'
        '    "pattern": "52-Week High Breakout with Volume Surge",\n'
        '    "description": "Price broke decisively above prior 52W high...",\n'
        '    "timeframe": "Daily",\n'
        '    "quality": "Good breakout, but wick reduces conviction"\n'
        '  },\n'
        '  "volume_market": {\n'
        '    "volume_analysis": "5.62x average volume surge confirms institutional participation",\n'
        '    "support_levels": [2525, 2410, 2270],\n'
        '    "resistance_levels": [2879, 3000, 3200]\n'
        '  },\n'
        '  "trade_setup": {\n'
        '    "entry": 2750,\n'
        '    "entry_reasoning": "Next session open if holds above 2700",\n'
        '    "sl": 2400,\n'
        '    "sl_anchor": "From code: signal_candle_low (2420) − 0.5×ATR(40) = 2400",\n'
        '    "sl_depth_pct": 4.5,\n'
        '    "sl_depth_pass": true,\n'
        '    "sl_reasoning": "Code-computed from signal candle low minus ATR buffer",\n'
        '    "t1": 2879,\n'
        '    "t1_pct": "4.7% from entry",\n'
        '    "t2": 3200,\n'
        '    "t2_pct": "16.4% from entry",\n'
        '    "rr_ratio": "1:3.8",\n'
        '    "rr_pass": true,\n'
        '    "position_size": "266 shares (₹12,000 ÷ 45 risk, capped at ₹2,25,000)"\n'
        '  },\n'
        '  "indicators": {\n'
        '    "ema": "Above all 4 EMAs - strong bullish stack",\n'
        '    "rsi": "66.1 - momentum zone, not overbought",\n'
        '    "macd": "Bullish crossover, histogram expanding",\n'
        '    "obv": "Rising, no divergence"\n'
        '  },\n'
        '  "risk_assessment": {\n'
        '    "false_breakout_risk": "MEDIUM",\n'
        '    "false_breakout_reason": "Long wick signals caution",\n'
        '    "profit_taking_risk": "Likely after large single-day move",\n'
        '    "conviction": "8/10",\n'
        '    "risk_profile": "Medium"\n'
        '  },\n'
        '  "thesis": "2-3 paragraph detailed thesis.",\n'
        '  "entry": 2750,\n'
        '  "sl": 2400,\n'
        '  "t1": 2879,\n'
        '  "t2": 3200,\n'
        '  "rr_ratio": "1:3.8",\n'
        '  "risk_profile": "Medium",\n'
        '  "summary": "One-line summary of the trade"\n'
        "}\n\n"
        "IMPORTANT: Return ONLY the JSON object. No markdown, no explanation outside JSON.\n"
        "VERDICT MUST BE TAKE TRADE if depth ≤ 10%, R:R ≥ 1.5, and no direction_contradiction. WAIT must include entry_zone."
    )

    dynamic_system = f"MARKET CONTEXT: {market_context}"

    score = haiku_result.get("score", "?")
    pattern = haiku_result.get("pattern", "unknown")
    key_strength = haiku_result.get("key_strength", "unknown")
    key_risk = haiku_result.get("key_risk", "unknown")

    user_message = (
        f"Deep dive on {symbol}. Pre-scan score: {score}/10 | {pattern} | "
        f"Strength: {key_strength} | Risk: {key_risk}\n"
        f"YOUR VERDICT MUST BE ONE OF: TAKE TRADE / WAIT / SKIP. Do NOT output 'SONNET_REVIEW'.\n"
        f"{news_context}\n\n"
        f"Full data: {json.dumps(stock_data, default=str)}\n"
        "Return ONLY JSON."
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
