"""
SL Calculator — deterministic stop-loss computation per Rule-Based SL Strategy v1.0.

Computes:
- SL anchor level
- SL depth percentage
- Depth pass/fail
- R:R ratio (if target provided)
- Position size

Rules applied:
1. ANCHOR: signal candle low − 0.5 × ATR(14). Fallback: nearest swing low − 0.5 × ATR(14).
2. DEPTH FILTER: (entry − anchor) / entry > 6% → depth_pass = False
3. R:R GATE: (target − entry) / (entry − anchor) ≥ 2.0
4. SIZE: ₹12,000 ÷ (entry − anchor), cap at ₹2,25,000

This module runs deterministically — no LLM involved.
"""

import logging
from typing import Any, Optional

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Configuration (from Rule-Based SL Strategy v1.0)
# ---------------------------------------------------------------------------

ATR_PERIOD: int = 14
ATR_BUFFER: float = 0.5           # SL = anchor − 0.5 × ATR
DEPTH_LIMIT: float = 0.06         # 6% max depth for pass
DEPTH_WARN: float = 0.10          # 10% = hard reject
RR_MIN: float = 2.0               # Minimum R:R for ideal
RR_ACCEPTABLE: float = 1.5        # Still tradeable
RISK_PER_TRADE: float = 12000.0   # ₹12,000 nominal risk
MAX_POSITION: float = 225000.0    # ₹2,25,000 max position


# ---------------------------------------------------------------------------
# ATR computation
# ---------------------------------------------------------------------------

def compute_atr(df: pd.DataFrame, period: int = ATR_PERIOD) -> float:
    """Compute current ATR(14) from OHLCV dataframe."""
    if df is None or len(df) < period + 1:
        return 0.0

    high = df["high"].astype(float)
    low = df["low"].astype(float)
    close = df["close"].astype(float)

    prev_close = close.shift(1)
    tr = pd.concat([
        high - low,
        (high - prev_close).abs(),
        (low - prev_close).abs(),
    ], axis=1).max(axis=1)

    atr = tr.ewm(span=period, adjust=False).mean()
    return float(atr.iloc[-1]) if not pd.isna(atr.iloc[-1]) else 0.0


# ---------------------------------------------------------------------------
# SL Anchor computation
# ---------------------------------------------------------------------------

def compute_sl_anchor(
    df: pd.DataFrame,
    signal_candle_low: Optional[float] = None,
    nearest_support: Optional[float] = None,
) -> dict[str, Any]:
    """
    Compute the SL anchor level per Rule 1.

    Priority:
    1. Signal candle low (OL institutional candle) − 0.5 × ATR
    2. Nearest pivot support − 0.5 × ATR
    3. Recent 5-bar swing low − 0.5 × ATR (last resort)

    Args:
        df: OHLCV DataFrame (for ATR and swing low computation)
        signal_candle_low: Low of detected OL signal candle (from institutional_candle.py)
        nearest_support: Nearest pivot support level (from pivot_levels.py)

    Returns:
        Dict with: anchor, anchor_source, atr, buffer
    """
    atr = compute_atr(df)

    if atr == 0:
        # Can't compute — return a basic fallback
        latest_low = float(df["low"].iloc[-1]) if df is not None and len(df) > 0 else 0
        return {
            "anchor": latest_low,
            "anchor_source": "latest_low (no ATR)",
            "atr": 0,
            "buffer": 0,
        }

    buffer = ATR_BUFFER * atr

    # Priority 1: Signal candle low (institutional OL candle)
    if signal_candle_low and signal_candle_low > 0:
        anchor = signal_candle_low - buffer
        return {
            "anchor": round(anchor, 2),
            "anchor_source": f"signal_candle_low ({signal_candle_low:.2f}) − 0.5×ATR({atr:.2f})",
            "atr": round(atr, 2),
            "buffer": round(buffer, 2),
        }

    # Priority 2: Nearest pivot support
    if nearest_support and nearest_support > 0:
        anchor = nearest_support - buffer
        return {
            "anchor": round(anchor, 2),
            "anchor_source": f"pivot_support ({nearest_support:.2f}) − 0.5×ATR({atr:.2f})",
            "atr": round(atr, 2),
            "buffer": round(buffer, 2),
        }

    # Priority 3: Recent swing low (last 5 bars)
    if df is not None and len(df) >= 5:
        recent_low = float(df["low"].tail(5).min())
        anchor = recent_low - buffer
        return {
            "anchor": round(anchor, 2),
            "anchor_source": f"5bar_swing_low ({recent_low:.2f}) − 0.5×ATR({atr:.2f})",
            "atr": round(atr, 2),
            "buffer": round(buffer, 2),
        }

    # Fallback
    latest_low = float(df["low"].iloc[-1]) if df is not None and len(df) > 0 else 0
    return {
        "anchor": round(latest_low - buffer, 2) if latest_low else 0,
        "anchor_source": "fallback",
        "atr": round(atr, 2),
        "buffer": round(buffer, 2),
    }


# ---------------------------------------------------------------------------
# Full SL computation (anchor + depth + R:R + sizing)
# ---------------------------------------------------------------------------

def compute_sl(
    entry: float,
    df: pd.DataFrame,
    signal_candle_low: Optional[float] = None,
    nearest_support: Optional[float] = None,
    nearest_resistance: Optional[float] = None,
    resistance_levels: list[float] = None,
) -> dict[str, Any]:
    """
    Full SL computation: anchor, depth, T1 selection, R:R, and position size.

    Args:
        entry: Proposed entry price (typically current close)
        df: OHLCV DataFrame
        signal_candle_low: From institutional candle detector
        nearest_support: From pivot level detector
        nearest_resistance: For target/R:R computation (legacy, may be too close)
        resistance_levels: All resistance levels from pivot detector

    Returns:
        Dict with all SL-related fields ready to pass to Sonnet.
    """
    # Compute anchor
    anchor_info = compute_sl_anchor(df, signal_candle_low, nearest_support)
    anchor = anchor_info["anchor"]
    atr = anchor_info["atr"]

    # Depth check (Rule 2)
    if entry > 0 and anchor > 0 and entry > anchor:
        depth_pct = (entry - anchor) / entry * 100
    else:
        depth_pct = 0  # SL above entry = invalid setup, depth 0

    depth_pass = depth_pct <= (DEPTH_LIMIT * 100)  # ≤ 6%
    depth_warn = depth_pct > (DEPTH_WARN * 100)    # > 10% = hard reject

    # ─── T1 SELECTION (Fix 2 rules) ───
    target, t1_basis = _select_t1(entry, anchor, atr, nearest_resistance, resistance_levels, df)

    # R:R (Rule 4) — using properly selected T1
    rr_ratio = 0.0
    rr_pass = False

    if target and anchor > 0 and entry > anchor:
        risk = entry - anchor
        reward = target - entry
        rr_ratio = round(reward / risk, 2) if risk > 0 else 0
        rr_pass = rr_ratio >= RR_ACCEPTABLE  # ≥ 1.5

    # Position sizing (Rule 5)
    risk_amount = entry - anchor if entry > anchor else 0
    if risk_amount > 0:
        quantity = int(RISK_PER_TRADE / risk_amount)
        position_value = quantity * entry
        if position_value > MAX_POSITION:
            quantity = int(MAX_POSITION / entry)
            position_value = quantity * entry
    else:
        quantity = 0
        position_value = 0

    target_pct = (target - entry) / entry * 100 if (target and entry > 0) else 0.0

    return {
        "sl_anchor": anchor,
        "sl_anchor_source": anchor_info["anchor_source"],
        "sl_atr": anchor_info["atr"],
        "sl_depth_pct": round(depth_pct, 2),
        "sl_depth_pass": depth_pass,
        "sl_depth_warn": depth_warn,
        "sl_target": target,
        "sl_target_pct": round(target_pct, 2),
        "sl_t1_basis": t1_basis,
        "sl_rr_ratio": rr_ratio,
        "sl_rr_pass": rr_pass,
        "sl_quantity": quantity,
        "sl_position_value": round(position_value, 0),
        "sl_risk_per_trade": round(risk_amount * quantity, 0) if quantity else 0,
    }


def _select_t1(
    entry: float,
    anchor: float,
    atr: float,
    nearest_resistance: Optional[float],
    resistance_levels: Optional[list[float]],
    df: pd.DataFrame,
) -> tuple[Optional[float], str]:
    """
    Select T1 per Fix 2 rules:
    - T1 must be at distance ≥ max(1×ATR, 2.5% of entry) from entry
    - A broken resistance (price closed above) is NOT a valid T1
    - At ATH with no structure above: T1 = entry + 2×risk (projected)

    Returns:
        Tuple of (target_price, t1_basis_description)
    """
    min_distance = max(atr, entry * 0.025)  # max(1×ATR, 2.5% of entry)

    # Collect all resistance levels above entry
    candidates = []
    if resistance_levels:
        candidates = [r for r in resistance_levels if r > entry]
    elif nearest_resistance and nearest_resistance > entry:
        candidates = [nearest_resistance]

    # Filter: must be at minimum distance from entry
    valid_targets = [r for r in candidates if (r - entry) >= min_distance]

    if valid_targets:
        # Pick the nearest valid target
        target = min(valid_targets)
        return target, f"structural_resistance ({target:.0f}, dist {(target-entry)/entry*100:.1f}%)"

    # No valid structural target — check if at 52-week high
    if df is not None and len(df) >= 200:
        high_52w = float(df["high"].tail(252).max())
        if entry >= high_52w * 0.97:  # Within 3% of 52W high = effectively at ATH
            # Project T1 = entry + 2×risk
            risk = entry - anchor if entry > anchor else 0
            if risk > 0:
                projected_t1 = entry + 2 * risk
                return projected_t1, "projected_2R_no_structure"

    # Last resort: project 2R if we have a valid risk
    risk = entry - anchor if entry > anchor else 0
    if risk > 0:
        projected_t1 = entry + 2 * risk
        return projected_t1, "projected_2R_no_structure"

    return None, "no_valid_target"
