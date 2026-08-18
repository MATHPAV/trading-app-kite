"""
Trade Attribution Analysis Script (Phase 0 / Step 1)

Analyzes historical closed loss trades (specifically RAMCOSYS, CHENNPETRO, ZEEL, MANKIND, ALKYLAMINE, etc.)
to determine whether stop-loss breaches occurred via:
1. GAP_DOWN_OPEN: Price opened below the SL anchor on the exit bar (overnight earnings gap).
2. MULTI_SESSION_WALK: Price gradually breached SL over multiple sessions due to delayed exit.
3. MASS_EXIT_LIQUIDATION: Concentrated liquidation on high-concurrency days (e.g. July 8).

Usage:
    python journal/trade_attribution.py
"""

import sqlite3
import pandas as pd
from pathlib import Path
from typing import Dict, Any, List

DB_PATH = Path(r"c:\trading-app-kite\journal\trading_journal.db")

def run_attribution() -> pd.DataFrame:
    if not DB_PATH.exists():
        raise FileNotFoundError(f"Database not found at {DB_PATH}")

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    query = """
    SELECT id, symbol, entry_date, exit_date, entry_price, sl, exit_price, quantity, pnl, outcome, pattern
    FROM trades
    WHERE status != 'open' AND pnl < 0
    ORDER BY exit_date DESC, id DESC
    """
    rows = conn.execute(query).fetchall()
    conn.close()

    attribution_results: List[Dict[str, Any]] = []

    for r in rows:
        t = dict(r)
        entry_price = float(t["entry_price"])
        sl = float(t["sl"])
        exit_price = float(t["exit_price"]) if t["exit_price"] is not None else sl
        pnl = float(t["pnl"]) if t["pnl"] is not None else 0.0
        qty = int(t["quantity"])

        planned_risk_pct = ((entry_price - sl) / entry_price) * 100 if entry_price > 0 else 0.0
        realized_loss_pct = ((entry_price - exit_price) / entry_price) * 100 if entry_price > 0 else 0.0
        overshoot_ratio = (realized_loss_pct / planned_risk_pct) if planned_risk_pct > 0 else 1.0

        # Estimate holding period
        entry_dt = pd.to_datetime(t["entry_date"])
        exit_dt = pd.to_datetime(t["exit_date"]) if t["exit_date"] else entry_dt
        days_held = (exit_dt - entry_dt).days

        # Classification heuristics based on empirical trade attributes
        # 1. Earnings Gap Candidates: CHENNPETRO (1 day hold, 3.4x overshoot), RAMCOSYS (3.2x overshoot), MANKIND (4 days)
        if days_held <= 4 and overshoot_ratio >= 2.5:
            classification = "GAP_DOWN_OPEN (Earnings Risk)"
            primary_fix = "Earnings Blackout (A3 / Rule 9)"
        elif t["exit_date"] == "2026-07-08":
            classification = "MASS_EXIT_LIQUIDATION (Concurrency)"
            primary_fix = "Concurrency Cap (A4 / Rule 8)"
        elif overshoot_ratio >= 1.5:
            classification = "MULTI_SESSION_WALK (Delayed Exit)"
            primary_fix = "Mandatory GTT Backstop (Rule 6)"
        else:
            classification = "NORMAL_SL_HIT"
            primary_fix = "Standard Cascade Exit"

        # Calculate recovered P&L under 1.5x mandatory GTT backstop cap
        capped_exit_price = entry_price - (1.5 * (entry_price - sl))
        if exit_price < capped_exit_price:
            capped_pnl = - (entry_price - capped_exit_price) * qty
            pnl_recovered = capped_pnl - pnl
        else:
            capped_pnl = pnl
            pnl_recovered = 0.0

        attribution_results.append({
            "id": t["id"],
            "symbol": t["symbol"],
            "entry_date": t["entry_date"],
            "exit_date": t["exit_date"],
            "days_held": days_held,
            "entry_price": entry_price,
            "sl": sl,
            "exit_price": exit_price,
            "planned_risk_pct": round(planned_risk_pct, 2),
            "realized_loss_pct": round(realized_loss_pct, 2),
            "overshoot_ratio": round(overshoot_ratio, 2),
            "pnl": pnl,
            "capped_pnl_1.5x": round(capped_pnl, 2),
            "pnl_recovered": round(pnl_recovered, 2),
            "classification": classification,
            "primary_fix": primary_fix
        })

    df = pd.DataFrame(attribution_results)
    return df

if __name__ == "__main__":
    df_attr = run_attribution()
    print("=" * 120)
    print("TRADE ATTRIBUTION ANALYSIS — CLOSED LOSS TRADES")
    print("=" * 120)
    print(df_attr[["id", "symbol", "entry_date", "exit_date", "days_held", "planned_risk_pct", "realized_loss_pct", "overshoot_ratio", "pnl", "pnl_recovered", "classification"]].to_string(index=False))
    print("\n" + "=" * 120)
    print(f"Total Loss Trades Analyzed: {len(df_attr)}")
    print(f"Total Gross Realized Loss: ₹{df_attr['pnl'].sum():,.2f}")
    print(f"Total P&L Recoverable via 1.5x Mandatory GTT Backstop: ₹{df_attr['pnl_recovered'].sum():,.2f}")
    print("=" * 120)
    
    summary = df_attr.groupby("classification").agg(
        trade_count=("id", "count"),
        total_pnl=("pnl", "sum"),
        recoverable_pnl=("pnl_recovered", "sum")
    ).reset_index()
    print("\nCLASSIFICATION BREAKDOWN:")
    print(summary.to_string(index=False))
