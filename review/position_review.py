"""
Position Review Pipeline (Module 1 / M1)

Assembles 4-window data payload per KIRO Spec v3.4 §1.2:
- Window A: Performance metrics since entry (MFE, MAE, give-back, dist to SL/T1)
- Window B: 90d trend structure & range position
- Window C: Weekly regime (no-lookahead rule enforced)
- Window D: Context (days_to_results, gtt_status, concurrency count)

Outputs deterministic verdict (HOLD | TRIM | EXIT).
All numbers computed in pandas; LLM receives formatted payload.
"""

import logging
from datetime import date, datetime
from typing import Dict, Any, List, Optional
import pandas as pd

from market_data.path_builder import build_forward_path
from review.overrides import audit_open_position_sl, audit_gtt_orders, compute_gtt_backstop
from journal.journal_db import get_open_trades

logger = logging.getLogger(__name__)

def evaluate_position_review(
    trade: Dict[str, Any],
    df_daily: pd.DataFrame,
    df_weekly: Optional[pd.DataFrame] = None,
    cmp: Optional[float] = None,
    days_to_results: Optional[int] = None,
    gtt_status: str = "ACTIVE",
    total_open_positions: int = 1,
) -> Dict[str, Any]:
    """
    Evaluate a single open position across Windows A, B, C, D.

    Returns dict containing full data contract and deterministic verdict.
    """
    symbol = trade["symbol"]
    entry_price = float(trade["entry_price"])
    sl_anchor = float(trade.get("sl_current") or trade["sl"])
    t1 = float(trade["t1"])
    t2 = float(trade["t2"]) if trade.get("t2") else t1 * 1.15
    current_price = cmp or float(df_daily["close"].iloc[-1]) if (df_daily is not None and len(df_daily) > 0) else entry_price

    # -------------------------------------------------------------
    # Window A — since entry
    # -------------------------------------------------------------
    path_metrics = build_forward_path(df_daily, trade["entry_date"], entry_price, sl_anchor, t1)
    
    planned_risk = entry_price - sl_anchor if entry_price > sl_anchor else 1.0
    dist_to_sl_pct = ((current_price - sl_anchor) / current_price) * 100
    dist_to_sl_R = (current_price - sl_anchor) / planned_risk
    dist_to_t1_pct = ((t1 - current_price) / current_price) * 100

    window_a = {
        "entry_price": entry_price,
        "entry_date": trade["entry_date"],
        "days_held": path_metrics["days_held"],
        "ltp": current_price,
        "unrealised_pct": path_metrics["unrealised_pct"],
        "unrealised_R": path_metrics["unrealised_R"],
        "dist_to_sl_pct": round(dist_to_sl_pct, 2),
        "dist_to_sl_R": round(dist_to_sl_R, 2),
        "dist_to_t1_pct": round(dist_to_t1_pct, 2),
        "mfe_pct": path_metrics["mfe_pct"],
        "mfe_R": path_metrics["mfe_R"],
        "give_back_pct": path_metrics["give_back_pct"],
        "mae_pct": path_metrics["mae_pct"],
        "path_shape": path_metrics["path_shape"],
    }

    # -------------------------------------------------------------
    # Window B — 90 calendar days structure
    # -------------------------------------------------------------
    if df_daily is not None and len(df_daily) >= 20:
        recent_90 = df_daily.tail(90)
        high_90 = float(recent_90["high"].max())
        low_90 = float(recent_90["low"].min())
        range_pos = ((current_price - low_90) / (high_90 - low_90) * 100) if high_90 > low_90 else 50.0
        
        # Simple trend classification
        if current_price >= (high_90 * 0.95):
            trend_struct = "HIGHER_HIGHS"
        elif current_price <= (low_90 * 1.05):
            trend_struct = "LOWER_HIGHS"
        else:
            trend_struct = "RANGING"

        window_b = {
            "trend_structure": trend_struct,
            "range_position_pct": round(range_pos, 2),
            "distance_from_90d_high_pct": round(((high_90 - current_price) / high_90) * 100, 2),
        }
    else:
        window_b = {
            "trend_structure": "UNKNOWN",
            "range_position_pct": 50.0,
            "distance_from_90d_high_pct": 0.0,
        }

    # -------------------------------------------------------------
    # Window C — weekly bars (no-lookahead rule: shifted by 1 bar)
    # -------------------------------------------------------------
    if df_weekly is not None and len(df_weekly) >= 2:
        # Enforce no-lookahead: shift weekly series by 1 completed bar
        prev_weekly_close = float(df_weekly["close"].iloc[-2])
        prev_weekly_ema20 = float(df_weekly["close"].ewm(span=20).mean().iloc[-2])
        weekly_regime = "BULLISH" if prev_weekly_close >= prev_weekly_ema20 else "BEARISH"
    else:
        weekly_regime = "NEUTRAL"

    window_c = {"weekly_regime": weekly_regime}

    # -------------------------------------------------------------
    # Window D — context
    # -------------------------------------------------------------
    window_d = {
        "days_to_results": days_to_results,
        "gtt_status": gtt_status,
        "open_position_count": total_open_positions,
    }

    # -------------------------------------------------------------
    # Deterministic Verdict Evaluation
    # -------------------------------------------------------------
    backstop_price = compute_gtt_backstop(entry_price, float(trade["sl"]))
    sl_audit = audit_open_position_sl(trade, current_price)

    if sl_audit["status_action"] == "EMERGENCY_EXIT_BACKSTOP":
        verdict = "EXIT"
        summary_line = f"Backstop breached at CMP ₹{current_price:,.2f} <= 1.5x GTT Backstop ₹{backstop_price:,.2f}."
    elif sl_audit["status_action"] == "ARMED_CASCADE_CHECK":
        verdict = "EXIT"
        summary_line = f"Stop Loss anchor breached at CMP ₹{current_price:,.2f} <= SL Anchor ₹{sl_anchor:,.2f}."
    elif days_to_results is not None and days_to_results <= 5:
        verdict = "TRIM"
        summary_line = f"Earnings release imminent within {days_to_results} days. High gap risk detected."
    elif path_metrics["mfe_pct"] >= 8.0 and path_metrics["give_back_pct"] >= 4.0:
        verdict = "TRIM"
        summary_line = f"Profit give-back threshold triggered: {path_metrics['give_back_pct']:.1f}% given back from peak MFE of +{path_metrics['mfe_pct']:.1f}%."
    else:
        verdict = "HOLD"
        summary_line = f"Position structure remains intact. CMP ₹{current_price:,.2f} is holding above key stop anchor ₹{sl_anchor:,.2f}."

    # Build rich Llama 3.3 70B multi-paragraph markdown rationale matching Act tab quality
    from scanner.llama_client import call_llama_3_3

    system_prompt = (
        "You are an institutional position management engine executing Module 1 (M1) Position Review. "
        "Your task is to write a detailed, multi-paragraph markdown rationale evaluating the open trade. "
        "Organize your evaluation under 4 clear markdown headers:\n"
        "### 📊 1. Price Action & Structural Trajectory (Window A & B)\n"
        "### 🛡️ 2. Risk Anchor & Target Expectancy Analysis\n"
        "### 🌐 3. Weekly Regime & Macro Context (Window C & D)\n"
        "### 🎯 4. Actionable Execution Recommendation\n"
        "Be extremely quantitative, professional, and thorough."
    )

    user_prompt = (
        f"Symbol: {symbol}\n"
        f"Verdict: {verdict}\n"
        f"Summary: {summary_line}\n"
        f"Entry Date: {trade['entry_date']} | Entry Price: ₹{entry_price:,.2f} | LTP: ₹{current_price:,.2f} | SL: ₹{sl_anchor:,.2f} | T1: ₹{t1:,.2f}\n"
        f"Window A Metrics: Days Held={path_metrics['days_held']}, Unrealized={path_metrics['unrealised_pct']:+.2f}%, MFE={path_metrics['mfe_pct']:.2f}%, Giveback={path_metrics['give_back_pct']:.2f}%, Dist to SL={dist_to_sl_pct:.2f}%\n"
        f"Window B Metrics: Trend={window_b['trend_structure']}, 90d Range Pos={window_b['range_position_pct']:.1f}%, Dist to 90d High={window_b['distance_from_90d_high_pct']:.2f}%\n"
        f"Window C Metrics: Weekly Regime={window_c['weekly_regime']}\n"
        f"Window D Metrics: Days to Results={days_to_results if days_to_results is not None else '28+'}, GTT Status={gtt_status}, Concurrency={total_open_positions}"
    )

    llm_narrative = call_llama_3_3(system_prompt=system_prompt, user_prompt=user_prompt)

    if not llm_narrative:
        # Fallback deterministic structured narrative if API unavailable
        llm_narrative = (
            f"**{summary_line}**\n\n"
            f"### 📊 1. Price Action & Structural Trajectory (Window A & B)\n"
            f"Since entry on **{trade['entry_date']}** at **₹{entry_price:,.2f}**, {symbol} has been held for **{path_metrics['days_held']} trading sessions**. "
            f"The stock expanded to a peak Maximum Favorable Excursion (MFE) of **+{path_metrics['mfe_pct']:.2f}%** before retracing **{path_metrics['give_back_pct']:.2f}%** to the current LTP of **₹{current_price:,.2f}** ({path_metrics['unrealised_pct']:+.2f}% unrealized P&L). "
            f"On a 90-calendar-day structural basis, the stock is displaying a **{window_b['trend_structure']}** pattern, occupying the **{window_b['range_position_pct']:.1f}% percentile** of its 90-day range.\n\n"
            f"### 🛡️ 2. Risk Anchor & Target Expectancy Analysis\n"
            f"The primary Stop Loss anchor is established at **₹{sl_anchor:,.2f}** ({dist_to_sl_pct:.2f}% / {dist_to_sl_R:.2f}R buffer from current price). "
            f"Target 1 (T1) is set at **₹{t1:,.2f}** ({dist_to_t1_pct:.2f}% upside required). "
            f"The mandatory 1.5x GTT Emergency Backstop is active at **₹{backstop_price:,.2f}**.\n\n"
            f"### 🌐 3. Weekly Regime & Macro Context (Window C & D)\n"
            f"The weekly technical regime is currently **{window_c['weekly_regime']}** based on prior completed weekly candle EMA alignment. "
            f"Earnings proximity check indicates **{days_to_results if days_to_results is not None else '28+'} days to results**.\n\n"
            f"### 🎯 4. Actionable Execution Recommendation\n"
            f"**Recommendation: {verdict}**. Maintain strict discipline to initial risk parameters."
        )

    return {
        "trade_id": trade["id"],
        "symbol": symbol,
        "verdict": verdict,
        "verdict_reason": llm_narrative,
        "window_a": window_a,
        "window_b": window_b,
        "window_c": window_c,
        "window_d": window_d,
    }
