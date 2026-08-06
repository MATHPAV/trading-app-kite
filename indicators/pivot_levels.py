"""
Pivot Support/Resistance Levels — 2-bar fractal pivot detection.

Based on Killer Web specification:
- Support: a bar whose low is strictly lower than the lows of the 2 bars on each side
- Resistance: a bar whose high is strictly higher than the highs of the 2 bars on each side
- Lookback: 120 trading days
- Proximity: 2% to qualify as "at a level"

Used to check if a signal candle is at a prior support/resistance level.
"""

import logging

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

LEVEL_LOOKBACK: int = 120        # Trading days to look back for pivots
LEVEL_PROXIMITY: float = 0.02   # 2% proximity to qualify


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def find_pivot_lows(low: pd.Series, left: int = 2, right: int = 2) -> pd.Series:
    """
    Find pivot low points (support levels) using fractal definition.

    A pivot low is a bar whose low is strictly lower than the lows of
    `left` bars to the left and `right` bars to the right.

    Args:
        low: Low price Series, sorted ascending.
        left: Number of bars to check on the left.
        right: Number of bars to check on the right.

    Returns:
        Boolean Series — True at pivot low bars.
    """
    is_pivot = pd.Series(False, index=low.index)

    for i in range(left, len(low) - right):
        current = low.iloc[i]
        left_bars = low.iloc[i - left:i]
        right_bars = low.iloc[i + 1:i + 1 + right]

        if (current < left_bars).all() and (current < right_bars).all():
            is_pivot.iloc[i] = True

    return is_pivot


def find_pivot_highs(high: pd.Series, left: int = 2, right: int = 2) -> pd.Series:
    """
    Find pivot high points (resistance levels) using fractal definition.

    A pivot high is a bar whose high is strictly higher than the highs of
    `left` bars to the left and `right` bars to the right.

    Args:
        high: High price Series, sorted ascending.
        left: Number of bars to check on the left.
        right: Number of bars to check on the right.

    Returns:
        Boolean Series — True at pivot high bars.
    """
    is_pivot = pd.Series(False, index=high.index)

    for i in range(left, len(high) - right):
        current = high.iloc[i]
        left_bars = high.iloc[i - left:i]
        right_bars = high.iloc[i + 1:i + 1 + right]

        if (current > left_bars).all() and (current > right_bars).all():
            is_pivot.iloc[i] = True

    return is_pivot


def get_support_levels(
    df: pd.DataFrame,
    lookback: int = LEVEL_LOOKBACK,
    up_to_bar: int = None,
) -> list[float]:
    """
    Get support levels (pivot lows) from the last `lookback` bars.

    Args:
        df: OHLCV DataFrame sorted ascending.
        lookback: Number of bars to look back.
        up_to_bar: Index position up to which to consider (exclusive).
                   Defaults to len(df) - ensures no lookahead.

    Returns:
        List of support price levels (unique, sorted ascending).
    """
    if up_to_bar is None:
        up_to_bar = len(df)

    start = max(0, up_to_bar - lookback)
    subset = df.iloc[start:up_to_bar]

    if len(subset) < 5:
        return []

    pivots = find_pivot_lows(subset["low"])
    levels = subset["low"][pivots].tolist()

    # Deduplicate close levels (within 0.5%)
    if not levels:
        return []

    levels.sort()
    deduped = [levels[0]]
    for lvl in levels[1:]:
        if (lvl - deduped[-1]) / deduped[-1] > 0.005:
            deduped.append(lvl)

    return deduped


def get_resistance_levels(
    df: pd.DataFrame,
    lookback: int = LEVEL_LOOKBACK,
    up_to_bar: int = None,
) -> list[float]:
    """
    Get resistance levels (pivot highs) from the last `lookback` bars.

    Args:
        df: OHLCV DataFrame sorted ascending.
        lookback: Number of bars to look back.
        up_to_bar: Index position up to which to consider (exclusive).
                   Defaults to len(df) - ensures no lookahead.

    Returns:
        List of resistance price levels (unique, sorted ascending).
    """
    if up_to_bar is None:
        up_to_bar = len(df)

    start = max(0, up_to_bar - lookback)
    subset = df.iloc[start:up_to_bar]

    if len(subset) < 5:
        return []

    pivots = find_pivot_highs(subset["high"])
    levels = subset["high"][pivots].tolist()

    if not levels:
        return []

    levels.sort()
    deduped = [levels[0]]
    for lvl in levels[1:]:
        if (lvl - deduped[-1]) / deduped[-1] > 0.005:
            deduped.append(lvl)

    return deduped


def is_at_support(
    price: float,
    df: pd.DataFrame,
    proximity: float = LEVEL_PROXIMITY,
    lookback: int = LEVEL_LOOKBACK,
    up_to_bar: int = None,
) -> tuple[bool, float | None]:
    """
    Check if a price is within proximity of a support level.

    Args:
        price: The price to check (e.g., signal candle's low).
        df: OHLCV DataFrame.
        proximity: Proximity threshold (default 2%).
        lookback: Bars to look back for pivots.
        up_to_bar: Bar index limit (no lookahead).

    Returns:
        Tuple of (is_at_level: bool, matched_level: float or None)
    """
    levels = get_support_levels(df, lookback, up_to_bar)

    for lvl in levels:
        if abs(price - lvl) / lvl <= proximity:
            return True, lvl

    return False, None


def is_at_resistance(
    price: float,
    df: pd.DataFrame,
    proximity: float = LEVEL_PROXIMITY,
    lookback: int = LEVEL_LOOKBACK,
    up_to_bar: int = None,
) -> tuple[bool, float | None]:
    """
    Check if a price is within proximity of a resistance level.

    Args:
        price: The price to check (e.g., signal candle's high).
        df: OHLCV DataFrame.
        proximity: Proximity threshold (default 2%).
        lookback: Bars to look back for pivots.
        up_to_bar: Bar index limit (no lookahead).

    Returns:
        Tuple of (is_at_level: bool, matched_level: float or None)
    """
    levels = get_resistance_levels(df, lookback, up_to_bar)

    for lvl in levels:
        if abs(price - lvl) / lvl <= proximity:
            return True, lvl

    return False, None


def get_nearest_levels(
    price: float,
    df: pd.DataFrame,
    lookback: int = LEVEL_LOOKBACK,
) -> dict:
    """
    Get the nearest support and resistance levels relative to current price.

    Returns:
        Dict with keys: nearest_support, nearest_resistance, support_count, resistance_count
    """
    supports = get_support_levels(df, lookback)
    resistances = get_resistance_levels(df, lookback)

    nearest_support = None
    nearest_resistance = None

    # Nearest support below price
    below = [s for s in supports if s < price]
    if below:
        nearest_support = max(below)

    # Nearest resistance above price
    above = [r for r in resistances if r > price]
    if above:
        nearest_resistance = min(above)

    return {
        "nearest_support": nearest_support,
        "nearest_resistance": nearest_resistance,
        "support_levels": supports[-3:] if supports else [],  # Last 3
        "resistance_levels": resistances[:3] if resistances else [],  # First 3 above
        "support_count": len(supports),
        "resistance_count": len(resistances),
    }
