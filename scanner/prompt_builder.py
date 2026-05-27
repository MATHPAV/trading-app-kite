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
) -> list[dict[str, Any]]:
    """
    Build the messages list for a Haiku Phase 1 scan.

    Returns:
        List of message dicts ready for the Anthropic API.
        System blocks use cache_control for prompt caching.
    """
    knowledge = "\n\n".join(rag_chunks) if rag_chunks else "No specific knowledge chunks retrieved."
    edge_section = f"\n\nPERSONAL EDGE:\n{personal_edge}" if personal_edge else ""

    static_system = (
        "You are an expert NSE swing trader doing a quick stock screening. "
        "Score each stock 1-10 and give a verdict.\n\n"
        "SCORING CRITERIA:\n"
        "- Price above 200 EMA = bullish structure (+2 points)\n"
        "- EMA 20 above EMA 50 = momentum confirmed (+1 point)\n"
        "- RSI 45-70 = healthy momentum zone (+1 point)\n"
        "- MACD above signal = bullish crossover (+1 point)\n"
        "- Volume above 1.5x average = institutional interest (+2 points)\n"
        "- Clear chart pattern (triangle, flag, breakout) (+2 points)\n"
        "- Score 7+ = TAKE TRADE, 5-6 = WAIT, below 5 = SKIP\n\n"
        "TRADING RULES:\n"
        f"{knowledge}"
        f"{edge_section}\n\n"
        "Return ONLY valid JSON (no explanation, no markdown):\n"
        "{\n"
        '  "symbol": "STOCKNAME",\n'
        '  "cmp": 1234.5,\n'
        '  "score": 7.5,\n'
        '  "verdict": "TAKE TRADE",\n'
        '  "bias": "BULLISH",\n'
        '  "pattern": "Ascending Triangle",\n'
        '  "key_strength": "Volume breakout above resistance",\n'
        '  "key_risk": "Resistance at 52-week high"\n'
        "}"
    )

    dynamic_system = f"MARKET CONTEXT: {market_context}"

    user_message = f"Analyse {symbol}.\n{news_context}\n\nData: {json.dumps(stock_data, default=str)}"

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
        '    "sl_reasoning": "Below 19-May breakout low (structural)",\n'
        '    "t1": 2879,\n'
        '    "t1_pct": "4.7% from entry",\n'
        '    "t2": 3200,\n'
        '    "t2_pct": "16.4% from entry",\n'
        '    "rr_ratio": "1:3.8",\n'
        '    "position_size": "Standard 7%"\n'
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
        '  "thesis": "2-3 paragraph detailed thesis explaining the trade rationale, why now, what confirms the setup, and what would invalidate it.",\n'
        '  "entry": 2750,\n'
        '  "sl": 2400,\n'
        '  "t1": 2879,\n'
        '  "t2": 3200,\n'
        '  "rr_ratio": "1:3.8",\n'
        '  "risk_profile": "Medium",\n'
        '  "summary": "One-line summary of the trade"\n'
        "}\n\n"
        "IMPORTANT: Return ONLY the JSON object. No markdown, no explanation outside JSON."
    )

    dynamic_system = f"MARKET CONTEXT: {market_context}"

    score = haiku_result.get("score", "?")
    pattern = haiku_result.get("pattern", "unknown")
    key_strength = haiku_result.get("key_strength", "unknown")
    key_risk = haiku_result.get("key_risk", "unknown")

    user_message = (
        f"Deep dive. Haiku pre-scan: Score {score}/10 | {pattern} | "
        f"Strength: {key_strength} | Risk: {key_risk}\n"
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
