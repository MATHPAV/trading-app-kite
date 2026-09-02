"""
SL Calculator — deterministic stop-loss computation per SL_ENTRY_FRAMEWORK v2.4 + Batch 3.

Computes:
- SL anchor level with Wilder RMA-14 (excluding signal bar)
- Anchor selection: BROKEN_RESISTANCE vs SIGNAL_CANDLE_LOW vs PIVOT
- Provenance metadata (SLResult)
- SL depth percentage
- Depth pass/fail & preferred bands
- Target T1 selection & mathematical expectancy bar
- Position sizing & risk budget

This module runs deterministically — no LLM involved.
"""

from dataclasses import dataclass, field
import logging
from typing import Any, Optional, Union

import numpy as np
import pandas as pd

import config

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Configuration (Resolved centrally from config.py)
# ---------------------------------------------------------------------------

ATR_PERIOD: int = 14
ATR_BUFFER: float = config.ANCHOR_ATR_BUFFER                           # 0.5x ATR
DEPTH_HARD_MIN: float = config.SL_DEPTH_HARD_MIN_PCT / 100.0          # 0.03 (3.0%)
DEPTH_PREFERRED_MIN: float = config.SL_DEPTH_PREFERRED_MIN_PCT / 100.0 # 0.06 (6.0%)
DEPTH_PREFERRED_MAX: float = config.SL_DEPTH_PREFERRED_MAX_PCT / 100.0 # 0.10 (10.0%)
DEPTH_HARD_MAX: float = config.SL_DEPTH_HARD_MAX_PCT / 100.0          # 0.10 (10.0%)
TARGET_MIN_GAIN_PCT: float = config.TARGET_ZONE_MIN_PCT               # 5.0%
RISK_PER_TRADE: float = config.RISK_BUDGET_INR                         # Rs. 6,000 Stage 1
MAX_POSITION: float = config.MAX_POSITION_VALUE_INR                   # Rs. 2,25,000


# ---------------------------------------------------------------------------
# Exceptions & Data Structures (Batch 3 Part 1)
# ---------------------------------------------------------------------------

class InsufficientHistory(ValueError):
    """Raised when fewer than ATR_MIN_WARMUP_BARS (100) precede the signal candle."""
    pass


class StaleAnchor(ValueError):
    """Raised when a corporate action occurs between the signal candle and today."""
    pass


@dataclass
class SLResult:
    """Structured SL anchor result with full provenance (Batch 3)."""
    anchor: float
    anchor_source: str
    anchor_base_price: float
    atr_used: float
    atr_excluded_signal_bar: bool
    signal_candle_range_vs_atr: float
    prior_lows_within_2pct: list[float]
    base_low_20d: float
    base_high_20d: float
    bars_used: int


# ---------------------------------------------------------------------------
# Wilder's RMA-14 ATR Computation (Rule 1 Revision)
# ---------------------------------------------------------------------------

def atr_wilder(df: pd.DataFrame, period: int = ATR_PERIOD) -> float:
    """
    Compute Wilder's smoothed ATR (RMA-14) from OHLCV dataframe.
    Wilder smoothing uses alpha = 1 / period (RMA smoothing).
    """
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

    # Wilder's smoothing: alpha = 1.0 / period
    atr_series = tr.ewm(alpha=1.0 / period, adjust=False).mean()
    val = float(atr_series.iloc[-1])
    return val if not pd.isna(val) else 0.0


def compute_atr(df: pd.DataFrame, period: int = ATR_PERIOD) -> float:
    """
    Legacy wrapper for ATR computation — uses Wilder's RMA-14.
    """
    return atr_wilder(df, period=period)


def compute_anchor_atr(df: pd.DataFrame, signal_index: Optional[int] = None) -> float:
    """
    ATR as of the bar BEFORE the signal candle (Rule 1 Revision).
    Excludes the breakout / signal bar so the buffer reflects normal noise.
    
    Raises:
        InsufficientHistory: If fewer than ATR_MIN_WARMUP_BARS (100) precede the signal.
    """
    if df is None:
        raise InsufficientHistory("DataFrame is None")

    if signal_index is None:
        signal_index = len(df) - 1

    if signal_index < 0:
        signal_index = len(df) + signal_index

    if signal_index < config.ATR_MIN_WARMUP_BARS:
        raise InsufficientHistory(
            f"need >= {config.ATR_MIN_WARMUP_BARS} bars before signal, got {signal_index}"
        )

    # Slicing strictly before signal_index excludes the signal candle
    df_pre = df.iloc[:signal_index]
    return atr_wilder(df_pre, period=ATR_PERIOD)


# ---------------------------------------------------------------------------
# Signal Candle & Anchor Selection (Batch 3 Part 1)
# ---------------------------------------------------------------------------

def is_open_equals_low(bar_open: float, bar_low: float, tolerance_pct: float = config.OL_OH_TOLERANCE_PCT) -> bool:
    """Check if Open == Low within tolerance (0.1% of low)."""
    if bar_low <= 0:
        return False
    return abs(bar_open - bar_low) <= tolerance_pct * bar_low


def is_open_equals_high(bar_open: float, bar_high: float, tolerance_pct: float = config.OL_OH_TOLERANCE_PCT) -> bool:
    """Check if Open == High within tolerance (0.1% of high)."""
    if bar_high <= 0:
        return False
    return abs(bar_open - bar_high) <= tolerance_pct * bar_high


def is_bullish_institutional_candle(bar_open: float, bar_high: float, bar_low: float, bar_close: float) -> bool:
    """Check if candle is a bullish institutional OL candle with >= 70% body."""
    rng = bar_high - bar_low
    if rng <= 0 or bar_close <= bar_open:
        return False
    body = bar_close - bar_open
    return is_open_equals_low(bar_open, bar_low) and (body / rng >= config.INSTITUTIONAL_BODY_MIN_PCT)


def find_prior_lows_near(df_pre: pd.DataFrame, target_price: float, tolerance: float = 0.02) -> list[float]:
    """Find prior swing lows within tolerance (default 2%) of target level."""
    if df_pre is None or len(df_pre) == 0 or target_price <= 0:
        return []
    lows = df_pre["low"].astype(float).values
    near_lows = [round(float(l), 2) for l in lows if abs(l - target_price) / target_price <= tolerance]
    return near_lows[-5:]


def select_anchor(
    df: pd.DataFrame,
    signal_index: int,
    atr_pre: float,
    signal_candle_low: Optional[float] = None,
    nearest_support: Optional[float] = None,
    entry: Optional[float] = None,
) -> tuple[float, str, float, float]:
    """
    Select anchor base price and source (Batch 3 Part 1.2).
    
    Priority:
    1. If signal bar range > 2.0 x ATR_pre AND base_high < entry -> BROKEN_RESISTANCE (20-bar base high prior to signal)
    2. SIGNAL_CANDLE_LOW (if < entry)
    3. PIVOT_SUPPORT (if < entry)
    4. SWING_LOW_5BAR (if < entry)
    
    Returns:
        (base_px, source, base_low_20d, base_high_20d)
    """
    df_pre = df.iloc[:signal_index]
    lookback = min(len(df_pre), config.BASE_LOOKBACK_BARS)
    base_slice = df_pre.iloc[-lookback:] if lookback > 0 else df_pre

    base_low = float(base_slice["low"].min()) if len(base_slice) > 0 else 0.0
    base_high = float(base_slice["high"].max()) if len(base_slice) > 0 else 0.0

    sig_bar = df.iloc[signal_index]
    sig_high = float(sig_bar["high"])
    sig_low = float(sig_bar["low"]) if signal_candle_low is None else float(signal_candle_low)
    sig_close = float(sig_bar["close"])
    ref_entry = entry if (entry is not None and entry > 0) else sig_close
    sig_rng = sig_high - sig_low

    # 1. Large breakout bar -> broken base resistance is the structural support (ONLY if below entry)
    if atr_pre > 0 and sig_rng > config.LARGE_BAR_ATR_MULT * atr_pre and 0 < base_high < ref_entry:
        return base_high, "BROKEN_RESISTANCE", base_low, base_high

    # 2. Signal candle low (if below entry)
    if 0 < sig_low < ref_entry:
        return sig_low, "SIGNAL_CANDLE_LOW", base_low, base_high
    elif sig_low > 0 and ref_entry <= 0:
        return sig_low, "SIGNAL_CANDLE_LOW", base_low, base_high

    # 3. Fallback: Nearest pivot support (must be below entry)
    if nearest_support and 0 < nearest_support < ref_entry:
        return float(nearest_support), "PIVOT_SUPPORT", base_low, base_high

    # 4. Fallback: Recent 5-bar swing low (must be below entry)
    if len(df_pre) >= 5:
        swing_low = float(df_pre["low"].tail(5).min())
        if 0 < swing_low < ref_entry:
            return swing_low, "SWING_LOW_5BAR", base_low, base_high

    # Fallback to lowest bar or ATR-based distance below entry
    fallback_low = float(df["low"].iloc[0]) if len(df) > 0 else 0.0
    if (fallback_low >= ref_entry or fallback_low <= 0) and ref_entry > 0:
        fallback_low = round(ref_entry - max(atr_pre * 1.5, ref_entry * 0.06), 2)
    return fallback_low, "FALLBACK", base_low, base_high


# ---------------------------------------------------------------------------
# SL Anchor computation (Enriched with SLResult & backward compatibility)
# ---------------------------------------------------------------------------

def compute_sl_anchor(
    df: pd.DataFrame,
    signal_candle_low: Optional[float] = None,
    nearest_support: Optional[float] = None,
    signal_index: Optional[int] = None,
    corporate_action_detected: bool = False,
    entry: Optional[float] = None,
) -> dict[str, Any]:
    """
    Compute SL anchor level per Rule 1 + Batch 3 revision.
    """
    if corporate_action_detected:
        raise StaleAnchor("Corporate action detected between signal candle and evaluation date")

    if df is None or len(df) == 0:
        return {
            "anchor": 0.0,
            "anchor_source": "no_data",
            "atr": 0.0,
            "buffer": 0.0,
            "sl_result": None,
        }

    sig_idx = signal_index if signal_index is not None else len(df) - 1
    if sig_idx < 0:
        sig_idx = len(df) + sig_idx

    # Try compute pre-signal ATR with 100-bar warmup constraint
    try:
        atr_pre = compute_anchor_atr(df, sig_idx)
        atr_excluded = True
    except InsufficientHistory:
        # Fallback for short history (e.g. tests or young IPOs) using available bars
        atr_pre = atr_wilder(df.iloc[:sig_idx] if sig_idx > 0 else df, period=ATR_PERIOD)
        atr_excluded = sig_idx > 0

    if atr_pre == 0:
        latest_low = float(df["low"].iloc[sig_idx]) if sig_idx < len(df) else 0.0
        return {
            "anchor": round(latest_low, 2),
            "anchor_source": "latest_low (no ATR)",
            "atr": 0.0,
            "buffer": 0.0,
            "sl_result": None,
        }

    buffer = config.ANCHOR_ATR_BUFFER * atr_pre
    base_px, source, base_low_20d, base_high_20d = select_anchor(
        df=df,
        signal_index=sig_idx,
        atr_pre=atr_pre,
        signal_candle_low=signal_candle_low,
        nearest_support=nearest_support,
        entry=entry,
    )

    anchor = base_px - buffer
    ref_entry = entry if (entry is not None and entry > 0) else (float(df["close"].iloc[sig_idx]) if len(df) > sig_idx else 0.0)

    # Hard guard: Stop-Loss for Long setups must ALWAYS be strictly less than entry price
    if ref_entry > 0 and anchor >= ref_entry:
        sig_low = float(df["low"].iloc[sig_idx]) if signal_candle_low is None and len(df) > sig_idx else float(signal_candle_low or 0)
        if 0 < sig_low < ref_entry:
            base_px = sig_low
            source = "SIGNAL_CANDLE_LOW"
            anchor = base_px - buffer
        else:
            base_px = ref_entry - max(atr_pre * 1.5, ref_entry * 0.06)
            source = "FALLBACK"
            anchor = base_px - buffer
        if anchor >= ref_entry:
            anchor = round(ref_entry * 0.94, 2)

    sig_bar = df.iloc[sig_idx]
    sig_rng = float(sig_bar["high"]) - float(sig_bar["low"])
    rng_vs_atr = round(sig_rng / atr_pre, 2) if atr_pre > 0 else 0.0

    df_pre = df.iloc[:sig_idx]
    prior_lows = find_prior_lows_near(df_pre, anchor, tolerance=0.02)

    sl_result = SLResult(
        anchor=round(anchor, 2),
        anchor_source=source,
        anchor_base_price=round(base_px, 2),
        atr_used=round(atr_pre, 4),
        atr_excluded_signal_bar=atr_excluded,
        signal_candle_range_vs_atr=rng_vs_atr,
        prior_lows_within_2pct=prior_lows,
        base_low_20d=round(base_low_20d, 2),
        base_high_20d=round(base_high_20d, 2),
        bars_used=sig_idx,
    )

    # Detailed source description for logs and prompt builder
    if source == "BROKEN_RESISTANCE":
        src_desc = f"broken_resistance ({base_px:.2f}) − 0.5×ATR({atr_pre:.2f})"
    elif source == "SIGNAL_CANDLE_LOW":
        src_desc = f"signal_candle_low ({base_px:.2f}) − 0.5×ATR({atr_pre:.2f})"
    elif source == "PIVOT_SUPPORT":
        src_desc = f"pivot_support ({base_px:.2f}) − 0.5×ATR({atr_pre:.2f})"
    elif source == "SWING_LOW_5BAR":
        src_desc = f"5bar_swing_low ({base_px:.2f}) − 0.5×ATR({atr_pre:.2f})"
    else:
        src_desc = f"fallback ({base_px:.2f}) − 0.5×ATR({atr_pre:.2f})"

    return {
        "anchor": round(anchor, 2),
        "anchor_source": src_desc,
        "anchor_source_type": source,
        "anchor_base_price": round(base_px, 2),
        "atr": round(atr_pre, 4),
        "buffer": round(buffer, 4),
        "atr_excluded_signal_bar": atr_excluded,
        "signal_candle_range_vs_atr": rng_vs_atr,
        "prior_lows_within_2pct": prior_lows,
        "base_low_20d": round(base_low_20d, 2),
        "base_high_20d": round(base_high_20d, 2),
        "bars_used": sig_idx,
        "sl_result": sl_result,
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
    signal_index: Optional[int] = None,
) -> dict[str, Any]:
    """
    Full SL computation: anchor, depth, T1 selection, R:R, and position size.
    Fully backward compatible with all existing callers.
    """
    anchor_info = compute_sl_anchor(
        df=df,
        signal_candle_low=signal_candle_low,
        nearest_support=nearest_support,
        signal_index=signal_index,
        entry=entry,
    )
    anchor = anchor_info["anchor"]
    atr = anchor_info["atr"]

    # Depth check (SL_ENTRY_FRAMEWORK v2.4 Rule 2)
    if entry > 0 and anchor > 0 and entry > anchor:
        depth_pct = (entry - anchor) / entry * 100.0
    else:
        depth_pct = 0.0

    depth_pass = (config.SL_DEPTH_HARD_MIN_PCT <= depth_pct <= config.SL_DEPTH_HARD_MAX_PCT)
    depth_preferred = (config.SL_DEPTH_PREFERRED_MIN_PCT <= depth_pct <= config.SL_DEPTH_PREFERRED_MAX_PCT)
    depth_warn = depth_pct > config.SL_DEPTH_HARD_MAX_PCT

    # ─── T1 & T2 SELECTION (Structural vs Measured Move / ATR Channel) ───
    target, t1_source, t1_basis = _select_t1(entry, anchor, atr, nearest_resistance, resistance_levels, df)
    target_2, t2_source, t2_basis = _select_t2(entry, target, anchor, atr, nearest_resistance, resistance_levels, df)

    # Mathematical Expectancy Bar (Rule 4)
    expectancy_bar = config.EXPECTANCY_MIN_PCT if depth_preferred and t1_source == "STRUCTURAL" else config.EXPECTANCY_MIN_PCT_RAISED

    # R:R (Diagnostic)
    rr_ratio = 0.0
    rr_pass = False

    if target and anchor > 0 and entry > anchor:
        risk = entry - anchor
        reward = target - entry
        rr_ratio = round(reward / risk, 2) if risk > 0 else 0.0
        rr_pass = rr_ratio >= 1.5

    # Position sizing (Rule 5 & Rounding Deviation Guard)
    risk_amount = entry - anchor if entry > anchor else 0.0
    if risk_amount > 0:
        quantity = int(RISK_PER_TRADE / risk_amount)
        position_value = quantity * entry
        if position_value > MAX_POSITION:
            quantity = int(MAX_POSITION / entry)
            position_value = quantity * entry
    else:
        quantity = 0
        position_value = 0.0

    target_pct = (target - entry) / entry * 100.0 if (target and entry > 0) else 0.0
    target_2_pct = (target_2 - entry) / entry * 100.0 if (target_2 and entry > 0) else 0.0

    return {
        "sl": anchor,
        "sl_anchor": anchor,
        "sl_anchor_source": anchor_info["anchor_source"],
        "sl_anchor_source_type": anchor_info.get("anchor_source_type", "SIGNAL_CANDLE_LOW"),
        "sl_anchor_base_price": anchor_info.get("anchor_base_price", anchor),
        "sl_atr": anchor_info["atr"],
        "sl_depth_pct": round(depth_pct, 2),
        "depth_pct": round(depth_pct, 2),
        "sl_depth_pass": depth_pass,
        "sl_depth_preferred": depth_preferred,
        "sl_depth_warn": depth_warn,
        "sl_target": target,
        "sl_target_pct": round(target_pct, 2),
        "sl_t1_source": t1_source,
        "sl_t1_basis": t1_basis,
        "t1": target,
        "sl_target_2": target_2,
        "sl_target_2_pct": round(target_2_pct, 2),
        "sl_t2_source": t2_source,
        "sl_t2_basis": t2_basis,
        "t2": target_2,
        "sl_expectancy_bar": expectancy_bar,
        "sl_rr_ratio": rr_ratio,
        "sl_rr_pass": rr_pass,
        "sl_quantity": quantity,
        "sl_position_value": round(position_value, 0),
        "sl_risk_per_trade": round(risk_amount * quantity, 0) if quantity else 0.0,
        "sl_result": anchor_info.get("sl_result"),
    }


def _select_t1(
    entry: float,
    anchor: float,
    atr: float,
    nearest_resistance: Optional[float],
    resistance_levels: Optional[list[float]],
    df: pd.DataFrame,
) -> tuple[Optional[float], str, str]:
    """
    Select T1 per Batch 1 rules:
    - Floor: Target must be >= TARGET_ZONE_MIN_PCT (5.0%) from entry
    - Source Priority:
      1. STRUCTURAL: Prior overhead resistance >= 5.0%
      2. MEASURED_MOVE: Base consolidation height projected from breakout
      3. ATR_CHANNEL: Entry + 1.5 x ATR(14) discovery mode fallback
    """
    min_distance = max(atr, entry * (config.TARGET_ZONE_MIN_PCT / 100.0))

    # 1. Structural resistance candidates
    candidates = []
    if resistance_levels:
        candidates = [r for r in resistance_levels if r > entry]
    elif nearest_resistance and nearest_resistance > entry:
        candidates = [nearest_resistance]

    valid_structural = [r for r in candidates if (r - entry) >= min_distance]

    if valid_structural:
        target = min(valid_structural)
        return target, "STRUCTURAL", f"structural_resistance ({target:.2f}, +{(target-entry)/entry*100:.1f}%)"

    # 2. Measured Move (Consolidation base height projected from breakout)
    if df is not None and len(df) >= 20:
        recent_20 = df.tail(20)
        base_low = float(recent_20["low"].min())
        base_high = float(recent_20["high"].max())
        base_height = base_high - base_low
        if base_height >= min_distance:
            measured_t1 = round(entry + base_height, 2)
            return measured_t1, "MEASURED_MOVE", f"measured_move (+{base_height:.2f} base height, target {measured_t1:.2f})"

    # 3. ATR Channel Fallback (Entry + 1.5 x ATR)
    if atr > 0:
        atr_target = round(entry + 1.5 * atr, 2)
        if (atr_target - entry) >= min_distance:
            return atr_target, "ATR_CHANNEL", f"atr_channel (+1.5xATR({atr:.2f}), target {atr_target:.2f})"
        else:
            atr_target_5pct = round(entry * (1.0 + config.TARGET_ZONE_MIN_PCT / 100.0), 2)
            return atr_target_5pct, "ATR_CHANNEL", f"atr_channel_floor_5pct (target {atr_target_5pct:.2f})"

    # Last resort
    target_5pct = round(entry * 1.05, 2) if entry > 0 else None
    return target_5pct, "ATR_CHANNEL", "fallback_5pct_target"


def _select_t2(
    entry: float,
    t1: Optional[float],
    anchor: float,
    atr: float,
    nearest_resistance: Optional[float],
    resistance_levels: Optional[list[float]],
    df: pd.DataFrame,
) -> tuple[Optional[float], str, str]:
    """
    Select T2 ensuring T2 > T1 > entry:
    1. STRUCTURAL: Prior overhead resistance strictly above T1
    2. MEASURED_MOVE: 2.0x base consolidation height projected from breakout
    3. ATR_CHANNEL: Entry + 3.0 x ATR(14) or T1 + 1.5 x ATR(14)
    4. FALLBACK: max(T1 * 1.08, entry * 1.15)
    """
    if entry <= 0:
        return None, "NONE", "no_entry"

    base_t1 = t1 if (t1 and t1 > entry) else round(entry * 1.06, 2)
    min_step_from_t1 = max(atr * 0.5, entry * 0.03)

    # 1. Structural resistance candidates strictly above T1
    if resistance_levels:
        higher_structural = [r for r in resistance_levels if r >= (base_t1 + min_step_from_t1)]
        if higher_structural:
            target_2 = min(higher_structural)
            return target_2, "STRUCTURAL", f"structural_resistance_t2 ({target_2:.2f}, +{(target_2-entry)/entry*100:.1f}%)"

    # 2. Measured Move (2x consolidation base height projected from breakout)
    if df is not None and len(df) >= 20:
        recent_20 = df.tail(20)
        base_low = float(recent_20["low"].min())
        base_high = float(recent_20["high"].max())
        base_height = base_high - base_low
        measured_t2 = round(entry + 2.0 * base_height, 2)
        if measured_t2 >= (base_t1 + min_step_from_t1):
            return measured_t2, "MEASURED_MOVE", f"measured_move_2x (+{2.0*base_height:.2f} 2x base height, target {measured_t2:.2f})"

    # 3. ATR Channel Extension (Entry + 3.0 x ATR or base_t1 + 1.5 x ATR)
    if atr > 0:
        atr_target_2 = round(max(entry + 3.0 * atr, base_t1 + 1.5 * atr), 2)
        if atr_target_2 >= (base_t1 + min_step_from_t1):
            return atr_target_2, "ATR_CHANNEL", f"atr_channel_t2 (+3.0xATR({atr:.2f}), target {atr_target_2:.2f})"

    # 4. Fallback ensuring T2 > T1
    fallback_t2 = round(max(base_t1 * 1.08, entry * 1.15), 2)
    return fallback_t2, "ATR_CHANNEL", f"fallback_t2_target ({fallback_t2:.2f})"
