"""
Path Builder & Price Walk Simulator (Step 5 / Shared Service)

Walks price forward from a start date across OHLCV bars to compute:
- mfe_pct, mfe_R, mfe_date (Maximum Favourable Excursion)
- mae_pct, mae_R (Maximum Adverse Excursion)
- give_back_pct (mfe_pct - unrealised_pct)
- path_shape (SHAKEOUT_THEN_RUN, DIRECT_RUN, FAILED_BREAKOUT, CHOPPY)
"""

import logging
from datetime import date, datetime
from typing import Dict, Any, List, Optional, Tuple
import pandas as pd

logger = logging.getLogger(__name__)

def build_forward_path(
    df_ohlcv: pd.DataFrame,
    entry_date: str,
    entry_price: float,
    sl_anchor: float,
    t1_target: float,
) -> Dict[str, Any]:
    """
    Walk price forward from entry_date using pandas.

    Returns payload dict containing MFE, MAE, give_back, path_shape.
    """
    if df_ohlcv is None or len(df_ohlcv) == 0:
        return {
            "mfe_pct": 0.0, "mfe_R": 0.0, "mfe_date": entry_date,
            "mae_pct": 0.0, "mae_R": 0.0, "give_back_pct": 0.0,
            "unrealised_pct": 0.0, "unrealised_R": 0.0,
            "path_shape": "INSUFFICIENT_DATA", "days_held": 0
        }

    # Ensure date filtering
    df = df_ohlcv.copy()
    df["date_str"] = df["date"].astype(str)
    sub_df = df[df["date_str"] >= str(entry_date)]

    if len(sub_df) == 0:
        sub_df = df

    highs = sub_df["high"].astype(float)
    lows = sub_df["low"].astype(float)
    closes = sub_df["close"].astype(float)

    planned_risk = entry_price - sl_anchor if entry_price > sl_anchor else 1.0

    # MFE & MAE computation
    max_high = float(highs.max())
    mfe_idx = highs.idxmax()
    mfe_date = str(sub_df.loc[mfe_idx, "date_str"])
    mfe_pct = ((max_high - entry_price) / entry_price) * 100
    mfe_R = (max_high - entry_price) / planned_risk

    min_low = float(lows.min())
    mae_pct = ((min_low - entry_price) / entry_price) * 100
    mae_R = (min_low - entry_price) / planned_risk

    current_close = float(closes.iloc[-1])
    unrealised_pct = ((current_close - entry_price) / entry_price) * 100
    unrealised_R = (current_close - entry_price) / planned_risk
    give_back_pct = max(0.0, mfe_pct - unrealised_pct)

    # Path shape classification
    breached_anchor = (lows <= sl_anchor).any()
    final_above_entry = current_close > entry_price

    if breached_anchor and final_above_entry:
        path_shape = "SHAKEOUT_THEN_RUN"
    elif not breached_anchor and final_above_entry:
        path_shape = "DIRECT_RUN"
    elif breached_anchor and not final_above_entry:
        path_shape = "FAILED_BREAKOUT"
    else:
        path_shape = "CHOPPY"

    return {
        "mfe_pct": round(mfe_pct, 2),
        "mfe_R": round(mfe_R, 2),
        "mfe_date": mfe_date,
        "mae_pct": round(mae_pct, 2),
        "mae_R": round(mae_R, 2),
        "unrealised_pct": round(unrealised_pct, 2),
        "unrealised_R": round(unrealised_R, 2),
        "give_back_pct": round(give_back_pct, 2),
        "path_shape": path_shape,
        "days_held": len(sub_df),
    }
