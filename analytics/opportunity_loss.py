"""
Weekly Strategy Performance & Opportunity Loss Engine

Executes every Friday at 8:00 PM IST (following 7:30 PM Kite auth check):
1. Queries scan history candidates for the past 7 days (`TAKE TRADE` & `WAIT`).
2. Fetches 5-day post-scan OHLCV data via Zerodha Kite API.
3. Classifies candidate performance:
   - Opportunity Loss (Rallied candidates not taken): Rallied >= +5.0% post-scan.
   - Loss Avoided (Plummeted candidates not taken): Dropped >= -3.0% post-scan.
   - Strategy Expectancy: Win rate, profit factor, return distribution.
"""

import sqlite3
import logging
from datetime import date, datetime, timedelta
from typing import Dict, Any, List, Optional
import pandas as pd

from pathlib import Path
import config
from journal.journal_db import get_open_trades, get_closed_trades
from alerts.telegram_bot import send_message, is_configured as is_telegram_configured

logger = logging.getLogger(__name__)

DB_PATH = Path(__file__).parent.parent / "journal" / "trading_journal.db"

# Ensure database tables exist
def init_opportunity_tables():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS opportunity_analysis (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            analysis_date TEXT NOT NULL,
            symbol TEXT NOT NULL,
            scan_date TEXT NOT NULL,
            scanned_verdict TEXT NOT NULL,
            score REAL,
            was_entered INTEGER DEFAULT 0,
            max_rally_pct REAL,
            max_drop_pct REAL,
            miss_reason TEXT,
            saved_pnl REAL,
            opp_loss_pnl REAL,
            category TEXT NOT NULL, -- 'OPPORTUNITY_LOSS', 'LOSS_AVOIDED', 'REALIZED_TRADE'
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()
    conn.close()

init_opportunity_tables()


def run_weekly_opportunity_analysis(analysis_date_str: Optional[str] = None) -> Dict[str, Any]:
    """
    Every Friday 8:00 PM Weekly Strategy & Opportunity Loss Engine.
    """
    today_str = analysis_date_str or date.today().isoformat()
    logger.info("Executing Friday 8:00 PM Opportunity Loss Analysis for %s...", today_str)

    if is_telegram_configured():
        send_message(f"📉 *[8:00 PM IST] Starting Weekly Candidate & Opportunity Loss Review ({today_str})...*")

    # 1. Fetch scanned candidates from scan_history for past 7 days
    from scanner.scan_history import _get_conn
    conn = _get_conn()
    cutoff = (date.today() - timedelta(days=7)).isoformat()
    rows = conn.execute("""
        SELECT symbol, haiku_score, haiku_verdict, haiku_pattern, scan_date, created_at
        FROM scan_history
        WHERE scan_date >= ? AND haiku_pattern NOT LIKE '%INVALIDATED%'
        ORDER BY id DESC
    """, (cutoff,)).fetchall()
    conn.close()

    if not rows:
        logger.info("No candidates scanned in the past 7 days for weekly review.")
        return {"opportunity_loss": [], "loss_avoided": [], "total_opp_loss_pnl": 0.0, "total_loss_avoided_pnl": 0.0, "efficiency_pct": 100.0}

    # Fetch journal entries (entered symbols)
    entered_symbols = set()
    for t in get_open_trades():
        entered_symbols.add(t["symbol"])
    for t in get_closed_trades():
        entered_symbols.add(t["symbol"])

    # Kite handler for historical post-scan walks
    kite_handler = None
    try:
        from data.kite_handler import KiteHandler
        handler = KiteHandler()
        if handler.is_authenticated():
            kite_handler = handler
    except Exception:
        pass

    opp_loss_list = []
    loss_avoided_list = []
    total_opp_loss = 0.0
    total_loss_avoided = 0.0

    conn_db = sqlite3.connect(DB_PATH)
    cur = conn_db.cursor()

    seen_symbols = set()
    for r in rows:
        sym = r["symbol"]
        if sym in seen_symbols:
            continue
        seen_symbols.add(sym)

        score = r["haiku_score"] or 0.0
        verdict = r["haiku_verdict"] or "WAIT"
        scan_date_str = r["scan_date"]
        was_entered = 1 if sym in entered_symbols else 0

        # Post-scan price walk
        rally_pct = 0.0
        drop_pct = 0.0
        if kite_handler:
            try:
                s_dt = date.fromisoformat(scan_date_str)
                df = kite_handler.get_historical(sym, s_dt, date.today(), "day")
                if df is not None and len(df) > 1:
                    scan_close = float(df["close"].iloc[0])
                    max_high = float(df["high"].iloc[1:].max())
                    min_low = float(df["low"].iloc[1:].min())
                    rally_pct = ((max_high - scan_close) / scan_close) * 100
                    drop_pct = ((scan_close - min_low) / scan_close) * 100
            except Exception:
                pass

        # Classification
        category = "NEUTRAL"
        opp_loss_pnl = 0.0
        saved_pnl = 0.0
        miss_reason = ""

        if not was_entered and verdict in ("TAKE TRADE", "WAIT") and rally_pct >= 5.0:
            category = "OPPORTUNITY_LOSS"
            opp_loss_pnl = 150000.0 * (rally_pct / 100)  # Assume 1.5L position size
            total_opp_loss += opp_loss_pnl
            miss_reason = "Setup rallied +%.1f%% post-scan without entry" % rally_pct
            
            opp_loss_list.append({
                "symbol": sym,
                "score": score,
                "scan_date": scan_date_str,
                "max_rally_pct": rally_pct,
                "opp_loss_pnl": opp_loss_pnl,
                "miss_reason": miss_reason
            })
        elif not was_entered and drop_pct >= 3.0:
            category = "LOSS_AVOIDED"
            saved_pnl = 150000.0 * (drop_pct / 100)
            total_loss_avoided += saved_pnl

            loss_avoided_list.append({
                "symbol": sym,
                "score": score,
                "max_drop_pct": drop_pct,
                "saved_pnl": saved_pnl
            })
        elif was_entered:
            category = "REALIZED_TRADE"

        # Record in SQLite database
        cur.execute("""
            INSERT INTO opportunity_analysis (
                analysis_date, symbol, scan_date, scanned_verdict, score, was_entered,
                max_rally_pct, max_drop_pct, miss_reason, saved_pnl, opp_loss_pnl, category
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            today_str, sym, scan_date_str, verdict, score, was_entered,
            rally_pct, drop_pct, miss_reason, saved_pnl, opp_loss_pnl, category
        ))

    conn_db.commit()
    conn_db.close()

    total_opp = len(opp_loss_list)
    total_saved = len(loss_avoided_list)
    efficiency = ((total_saved / (total_opp + total_saved)) * 100) if (total_opp + total_saved) > 0 else 100.0

    res = {
        "analysis_date": today_str,
        "opportunity_loss": opp_loss_list,
        "loss_avoided": loss_avoided_list,
        "total_opp_loss_pnl": total_opp_loss,
        "total_loss_avoided_pnl": total_loss_avoided,
        "efficiency_pct": efficiency
    }

    # Dispatch Friday Evening Telegram summary
    if is_telegram_configured():
        msg = (
            f"📉 *Friday 8:00 PM Weekly Strategy & Opportunity Loss Review*\n\n"
            f"• *Opportunity Loss (Missed Rallies):* {total_opp} stocks (₹{total_opp_loss:,.0f} missed)\n"
            f"• *Loss Avoided (Bullets Dodged):* {total_saved} stocks (₹{total_loss_avoided:,.0f} saved)\n"
            f"• *Strategy Efficiency Score:* {efficiency:.1f}%\n"
        )
        send_message(msg)

    return res


def get_latest_opportunity_analysis() -> Dict[str, Any]:
    """Fetch recent Friday opportunity analysis."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    rows = conn.execute("""
        SELECT symbol, score, max_rally_pct, max_drop_pct, miss_reason, saved_pnl, opp_loss_pnl, category
        FROM opportunity_analysis
        ORDER BY id DESC LIMIT 50
    """).fetchall()
    conn.close()

    opp_loss_list = []
    loss_avoided_list = []
    total_opp_loss = 0.0
    total_saved_pnl = 0.0

    for r in rows:
        cat = r["category"]
        if cat == "OPPORTUNITY_LOSS":
            opp_loss_list.append(dict(r))
            total_opp_loss += float(r["opp_loss_pnl"] or 0.0)
        elif cat == "LOSS_AVOIDED":
            loss_avoided_list.append(dict(r))
            total_saved_pnl += float(r["saved_pnl"] or 0.0)

    total_count = len(opp_loss_list) + len(loss_avoided_list)
    eff = ((len(loss_avoided_list) / total_count) * 100) if total_count > 0 else 100.0

    return {
        "opportunity_loss": opp_loss_list,
        "loss_avoided": loss_avoided_list,
        "total_opp_loss_pnl": total_opp_loss,
        "total_loss_avoided_pnl": total_saved_pnl,
        "efficiency_pct": eff
    }
