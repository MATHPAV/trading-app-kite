"""
Code Scorer — deterministic pre-Haiku scoring for the two-track scanner.

Track 1: MOMENTUM — stocks trending with confirmed volume breakout.
Track 2: ACCUMULATION — quiet stocks building a base at support.

Scores are computed from indicator data (free, deterministic, auditable).
Haiku only does qualitative ±1 adjustment AFTER these scores are set.

Each track scores 0-10 across 4 independent dimensions.
"""

import logging
from typing import Any

import pandas as pd
import numpy as np

logger = logging.getLogger(__name__)


# ===========================================================================
# TRACK 1: MOMENTUM SCORE
# ===========================================================================

def compute_momentum_score(indicator_data: dict[str, Any], df: pd.DataFrame = None) -> dict[str, Any]:
    """
    Compute momentum track score from indicator data.

    Dimensions:
        Trend (max 2): Above 200 EMA (+1), EMA20 > EMA50 (+1)
        Volume Quality (max 3): Vol>1.5x + close in top-third (+3), vol>1.5x but weak close (+0)
        Location (max 3): Within 2% of pivot S/R (+2), near 52-week high (+1)
        Setup (max 2): RSI 45-70 (+1), MACD bullish (+1)

    Args:
        indicator_data: Dict from scanner_tab indicator computation (has all fields).
        df: Optional OHLCV DataFrame for additional checks.

    Returns:
        Dict with: track, total_score, sub_scores (dict), verdict, details (list of strings)
    """
    details = []
    sub_scores = {
        "trend": 0,
        "volume_quality": 0,
        "location": 0,
        "setup": 0,
    }

    # ─── TREND (max 2) ───
    if indicator_data.get("above_200ema"):
        sub_scores["trend"] += 1
        details.append("Above 200 EMA (+1)")
    if indicator_data.get("ema20_above_50"):
        sub_scores["trend"] += 1
        details.append("EMA20 > EMA50 (+1)")

    # ─── VOLUME QUALITY (max 3) ───
    vol_ratio = indicator_data.get("volume_ratio", 1.0)
    if vol_ratio >= 1.5:
        # Check close position within the day's range
        close = indicator_data.get("close", 0)
        if df is not None and len(df) >= 1:
            last_row = df.iloc[-1]
            high = float(last_row["high"])
            low = float(last_row["low"])
            candle_range = high - low
            if candle_range > 0:
                close_position = (close - low) / candle_range  # 0 = bottom, 1 = top
                if close_position >= 0.66:
                    # Close in top third + high volume = strength
                    sub_scores["volume_quality"] = 3
                    details.append(f"Vol {vol_ratio:.1f}x + close in top-third (+3)")
                elif close_position >= 0.33:
                    # Middle — moderate
                    sub_scores["volume_quality"] = 1
                    details.append(f"Vol {vol_ratio:.1f}x + close mid-range (+1)")
                else:
                    # Close in bottom third + high volume = distribution/Q4
                    sub_scores["volume_quality"] = 0
                    details.append(f"Vol {vol_ratio:.1f}x but close in bottom-third (0) — possible distribution")
            else:
                # No range (doji) with volume
                sub_scores["volume_quality"] = 0
                details.append(f"Vol {vol_ratio:.1f}x but no range (0)")
        else:
            # No df available — give moderate credit
            sub_scores["volume_quality"] = 2
            details.append(f"Vol {vol_ratio:.1f}x (+2, no range data)")
    else:
        details.append(f"Vol {vol_ratio:.1f}x below 1.5x threshold (0)")

    # ─── LOCATION (max 3) ───
    # At pivot S/R level
    if indicator_data.get("at_support_level"):
        sub_scores["location"] += 2
        details.append("At pivot support level (+2)")
    elif indicator_data.get("nearest_support") and indicator_data.get("close"):
        # Check proximity to nearest support
        support = indicator_data["nearest_support"]
        close = indicator_data["close"]
        if support and close:
            dist = abs(close - support) / close * 100
            if dist < 3:
                sub_scores["location"] += 1
                details.append(f"Near support ({dist:.1f}% away) (+1)")

    # Near 52-week high (within 5%)
    if df is not None and len(df) >= 200:
        high_52w = float(df["high"].tail(252).max())
        close = indicator_data.get("close", 0)
        if close and high_52w:
            dist_to_high = (high_52w - close) / high_52w * 100
            if dist_to_high < 5:
                sub_scores["location"] += 1
                details.append(f"Within {dist_to_high:.1f}% of 52W high (+1)")

    # Cap at 3
    sub_scores["location"] = min(sub_scores["location"], 3)

    # ─── SETUP (max 2) ───
    rsi = indicator_data.get("rsi_14", 50)
    if 45 <= rsi <= 70:
        sub_scores["setup"] += 1
        details.append(f"RSI {rsi:.0f} in momentum zone 45-70 (+1)")

    if indicator_data.get("macd_bullish"):
        sub_scores["setup"] += 1
        details.append("MACD above signal (+1)")

    # ─── TOTAL ───
    total = sum(sub_scores.values())

    # Verdict (pre-Haiku — Haiku can adjust ±1)
    if total >= 7:
        verdict = "SONNET_REVIEW"
    elif total >= 4:
        verdict = "WATCH"
    else:
        verdict = "SKIP"

    return {
        "track": "MOMENTUM",
        "track_code": "M",
        "total_score": total,
        "max_score": 10,
        "sub_scores": sub_scores,
        "verdict": verdict,
        "details": details,
    }


# ===========================================================================
# TRACK 2: ACCUMULATION SCORE
# ===========================================================================

def compute_accumulation_score(indicator_data: dict[str, Any], df: pd.DataFrame = None) -> dict[str, Any]:
    """
    Compute accumulation track score from indicator data.

    Dimensions:
        Location (max 3): Within 2% of pivot support (+2), declining volume into level (+1)
        VSA/Institutional (max 3): OL signal candle in last 5 bars (+2), narrow-spread-low-vol Q2 (+1)
        Regime (max 2): RSI-SPNP bullish (+2), mixed (+1), bearish (0)
        Base Quality (max 2): Price within 5% of 50 EMA (+1), range narrowing (+1)

    Args:
        indicator_data: Dict from scanner_tab indicator computation.
        df: Optional OHLCV DataFrame for additional checks.

    Returns:
        Dict with: track, total_score, sub_scores, verdict, details
    """
    details = []
    sub_scores = {
        "location": 0,
        "vsa_institutional": 0,
        "regime": 0,
        "base_quality": 0,
    }

    # ─── LOCATION (max 3) ───
    if indicator_data.get("at_support_level"):
        sub_scores["location"] += 2
        details.append("At pivot support level (+2)")
    elif indicator_data.get("nearest_support") and indicator_data.get("close"):
        support = indicator_data["nearest_support"]
        close = indicator_data["close"]
        if support and close:
            dist = abs(close - support) / close * 100
            if dist < 3:
                sub_scores["location"] += 1
                details.append(f"Near support ({dist:.1f}% away) (+1)")

    # Declining volume into level (last 5 bars volume declining)
    if df is not None and len(df) >= 10:
        recent_vol = df["volume"].tail(5).values
        avg_vol_prior = float(df["volume"].iloc[-20:-5].mean()) if len(df) >= 20 else float(df["volume"].mean())
        recent_avg = float(np.mean(recent_vol))
        if recent_avg < avg_vol_prior * 0.8:  # Volume declining by 20%+
            sub_scores["location"] += 1
            details.append(f"Declining volume into level ({recent_avg/avg_vol_prior:.1%} of prior avg) (+1)")

    sub_scores["location"] = min(sub_scores["location"], 3)

    # ─── VSA / INSTITUTIONAL (max 3) ───
    # OL signal candle detected — must be correct direction for longs
    signal_type = indicator_data.get("institutional_signal", "")
    direction_contradiction = indicator_data.get("direction_contradiction", False)

    if direction_contradiction:
        # OH candle on a long track = distribution warning, 0 points
        sub_scores["vsa_institutional"] = 0
        details.append("⚠️ Direction contradiction: OH (bearish) signal on long track (0) — distribution warning")
    elif signal_type == "OL":
        sub_scores["vsa_institutional"] += 2
        details.append("OL (Open=Low) institutional signal in last 5 bars (+2)")
    elif signal_type == "OH":
        # OH is bearish — not helpful for accumulation longs
        details.append("OH (Open=High) detected — bearish signal, no accumulation points")

    # Q2 detection: narrow spread + low volume (last 3 bars)
    if df is not None and len(df) >= 20:
        last_3 = df.tail(3)
        avg_range = float((df["high"] - df["low"]).tail(20).mean())
        avg_vol_20 = float(df["volume"].tail(20).mean())

        q2_bars = 0
        for _, row in last_3.iterrows():
            bar_range = float(row["high"] - row["low"])
            bar_vol = float(row["volume"])
            # Q2: narrow spread (< 0.6x avg) + low volume (< 0.8x avg)
            if bar_range < avg_range * 0.6 and bar_vol < avg_vol_20 * 0.8:
                q2_bars += 1

        if q2_bars >= 2:
            sub_scores["vsa_institutional"] += 1
            details.append(f"Q2 consolidation bars detected ({q2_bars} of 3) (+1)")

    sub_scores["vsa_institutional"] = min(sub_scores["vsa_institutional"], 3)

    # ─── REGIME (max 2) ───
    regime = indicator_data.get("regime", "mixed")
    if regime == "bullish":
        sub_scores["regime"] = 2
        details.append("RSI-SPNP regime: bullish (+2)")
    elif regime == "mixed":
        sub_scores["regime"] = 1
        details.append("RSI-SPNP regime: mixed (+1)")
    else:
        details.append("RSI-SPNP regime: bearish (0)")

    # ─── BASE QUALITY (max 2) ───
    close = indicator_data.get("close", 0)
    ema_50 = indicator_data.get("ema_50", 0)

    # Price within 5% of 50 EMA (building a base around the MA)
    if close and ema_50:
        dist_to_ema50 = abs(close - ema_50) / ema_50 * 100
        if dist_to_ema50 <= 5:
            sub_scores["base_quality"] += 1
            details.append(f"Price within {dist_to_ema50:.1f}% of 50 EMA (+1)")

    # Range narrowing (5-day range < 10-day range — consolidation)
    if df is not None and len(df) >= 15:
        range_5d = float(df["high"].tail(5).max() - df["low"].tail(5).min())
        range_10d = float(df["high"].tail(10).max() - df["low"].tail(10).min())
        if range_10d > 0 and range_5d < range_10d * 0.6:
            sub_scores["base_quality"] += 1
            details.append(f"Range narrowing (5d/10d = {range_5d/range_10d:.0%}) (+1)")

    # ─── TOTAL ───
    total = sum(sub_scores.values())

    # Verdict (accumulation threshold — signals are rarer)
    if total >= 6:
        verdict = "SONNET_REVIEW"
    elif total >= 3:
        verdict = "WATCH"
    else:
        verdict = "SKIP"

    return {
        "track": "ACCUMULATION",
        "track_code": "A",
        "total_score": total,
        "max_score": 10,
        "sub_scores": sub_scores,
        "verdict": verdict,
        "details": details,
    }


# ===========================================================================
# DUAL-TRACK SCORER (entry point)
# ===========================================================================

def score_stock(indicator_data: dict[str, Any], df: pd.DataFrame = None) -> dict[str, Any]:
    """
    Score a stock on BOTH tracks and return the better one.

    The stock gets classified into whichever track scores higher.
    If both score equally, momentum wins (more liquid, easier to execute).

    Args:
        indicator_data: Full indicator dict from scanner_tab.
        df: OHLCV DataFrame (optional but recommended for full scoring).

    Returns:
        Dict with the winning track's result, plus both scores for audit.
    """
    momentum = compute_momentum_score(indicator_data, df)
    accumulation = compute_accumulation_score(indicator_data, df)

    # Pick the track with higher score
    if accumulation["total_score"] > momentum["total_score"]:
        winner = accumulation
    else:
        winner = momentum  # Tie goes to momentum

    return {
        # Winning track result
        **winner,
        # Audit: both scores recorded
        "momentum_score": momentum["total_score"],
        "accumulation_score": accumulation["total_score"],
        "momentum_sub_scores": momentum["sub_scores"],
        "accumulation_sub_scores": accumulation["sub_scores"],
        "momentum_verdict": momentum["verdict"],
        "accumulation_verdict": accumulation["verdict"],
        # Direction contradiction flag (from indicator_data)
        "direction_contradiction": indicator_data.get("direction_contradiction", False),
    }
