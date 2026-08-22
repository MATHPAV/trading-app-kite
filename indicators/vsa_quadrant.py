"""
VSA / Wyckoff Spread vs. Price Movement 4-Quadrant Classifier

Implements the exact framework from SPREAD_vs_PRICE_MOVEMENT_QUADRANTS.md:
- Axes: Spread (Wide/Narrow vs ATR) x Price Movement (Large/Small vs Avg Move).
- Q1: Wide Spread + Large Move  -> Trend Continuation (NOT accumulation)
- Q2: Narrow Spread + Large Move -> ACCUMULATION (The Buy Signal, 75-85% WR)
- Q3: Narrow Spread + Small Move -> Consolidation / Indecision (Wait)
- Q4: Wide Spread + Small Move  -> DISTRIBUTION (Churn / Trapped Volume)

Volume is evaluated as a confirmatory flag (Step 4 of doc), returned separately.
"""

import logging
from typing import Any, Dict, List, Optional, Tuple, Union
import pandas as pd
import numpy as np

logger = logging.getLogger(__name__)


def compute_bar_quadrant(
    bar: Union[pd.Series, Dict[str, Any]],
    prev_bars: pd.DataFrame,
    atr_period: int = 14,
    move_lookback: int = 20,
) -> Tuple[str, bool, float]:
    """
    Classify a single candle bar into Quadrants Q1, Q2, Q3, or Q4.

    Args:
        bar: Current bar containing 'high', 'low', 'open', 'close', 'volume'
        prev_bars: DataFrame of prior completed bars for ATR, Avg Move, and VMA
        atr_period: Period for ATR calculation (default 14)
        move_lookback: Period for average daily move calculation (default 20)

    Returns:
        Tuple of (quadrant: str, confirmed: bool, vol_ratio: float)
    """
    if prev_bars is None or len(prev_bars) < max(atr_period, move_lookback):
        return "Q3", False, 1.0

    # 1. Compute ATR from prev_bars
    high = prev_bars["high"].astype(float)
    low = prev_bars["low"].astype(float)
    close = prev_bars["close"].astype(float)
    prev_close = close.shift(1)
    
    tr = pd.concat([
        high - low,
        (high - prev_close).abs(),
        (low - prev_close).abs(),
    ], axis=1).max(axis=1)
    atr = float(tr.tail(atr_period).mean()) if len(tr) >= atr_period else float(tr.mean() or 1.0)
    atr = max(atr, 0.01)

    # 2. Compute Average Daily Move (Open to Close)
    moves = (prev_bars["close"].astype(float) - prev_bars["open"].astype(float)).abs()
    avg_move = float(moves.tail(move_lookback).mean()) if len(moves) >= move_lookback else float(moves.mean() or 1.0)
    avg_move = max(avg_move, 0.01)

    # 3. Bar Metrics
    bar_high = float(bar["high"])
    bar_low = float(bar["low"])
    bar_open = float(bar["open"])
    bar_close = float(bar["close"])
    bar_vol = float(bar["volume"])

    spread = max(bar_high - bar_low, 0.0)
    move = abs(bar_close - bar_open)

    # 4. Classification Axes
    wide = spread > (1.5 * atr)
    narrow = spread < (1.0 * atr)
    large = move > (0.5 * avg_move)

    if wide and large:
        q = "Q1"  # Trend continuation
    elif narrow and large:
        q = "Q2"  # ACCUMULATION (the buy signal)
    elif narrow and not large:
        q = "Q3"  # Consolidation
    elif wide and not large:
        q = "Q4"  # DISTRIBUTION (churn)
    else:
        # Intermediate spread (1.0 - 1.5 ATR)
        q = "Q1" if large else "Q4"

    # 5. Volume Confirmation (Step 4 in doc)
    vma_20 = float(prev_bars["volume"].tail(move_lookback).mean()) if len(prev_bars) >= move_lookback else float(bar_vol or 1.0)
    vma_20 = max(vma_20, 1.0)
    vol_ratio = round(bar_vol / vma_20, 2)

    # Q1 & Q4 expect high effort (vol >= 1.2x VMA); Q2 & Q3 expect low effort (vol < 1.0x VMA)
    if q in ("Q1", "Q4"):
        confirmed = vol_ratio >= 1.2
    else:
        confirmed = vol_ratio < 1.0

    return q, confirmed, vol_ratio


def compute_quadrant_sequence(
    df: pd.DataFrame,
    entry_date: Optional[Union[str, pd.Timestamp]] = None,
    max_bars: int = 15,
) -> Dict[str, Any]:
    """
    Compute chronological quadrant sequence for holding period or recent bars.

    Returns:
        Dict with:
        - quadrant_sequence: List[str] e.g. ["Q1", "Q1", "Q3", "Q4"]
        - q4_bars_since_entry: int
        - q2_bars_since_entry: int
        - quadrant_summary: str narrative
    """
    if df is None or len(df) < 25:
        return {
            "quadrant_sequence": ["Q3"],
            "q4_bars_since_entry": 0,
            "q2_bars_since_entry": 0,
            "quadrant_summary": "Insufficient data for quadrant sequence",
        }

    # Slice df to evaluation window
    df_sorted = df.sort_values("date" if "date" in df.columns else df.index.name or "timestamp").reset_index(drop=True)
    
    start_idx = 20
    if entry_date:
        entry_ts = str(entry_date)[:10]
        if "date" in df_sorted.columns:
            date_col = df_sorted["date"].astype(str).str[:10]
            matches = df_sorted[date_col >= entry_ts].index
            if len(matches) > 0:
                start_idx = max(20, matches[0])

    eval_df = df_sorted.iloc[start_idx:]
    if len(eval_df) == 0:
        eval_df = df_sorted.tail(max_bars)
        start_idx = len(df_sorted) - len(eval_df)

    quadrants = []
    q4_count = 0
    q2_count = 0

    for i in range(len(eval_df)):
        curr_idx = start_idx + i
        bar = df_sorted.iloc[curr_idx]
        prev_bars = df_sorted.iloc[max(0, curr_idx - 20):curr_idx]
        q, confirmed, _ = compute_bar_quadrant(bar, prev_bars)
        quadrants.append(q)
        if q == "Q4":
            q4_count += 1
        elif q == "Q2":
            q2_count += 1

    # Narrative Summary
    if len(quadrants) == 0:
        summary = "No bars in evaluation window"
    else:
        q_str = ",".join(quadrants[-8:])
        if q4_count > 0:
            summary = f"{q_str} — {q4_count} Q4 distribution bar(s) detected"
        elif q2_count > 0:
            summary = f"{q_str} — healthy accumulation structure"
        else:
            summary = f"{q_str} — steady trend progression"

    return {
        "quadrant_sequence": quadrants,
        "q4_bars_since_entry": q4_count,
        "q2_bars_since_entry": q2_count,
        "quadrant_summary": summary,
    }
