"""
Daily 8:00 PM Post-Market Open Position Review Engine

Executes:
- 7:30 PM IST (Mon-Fri): Pre-review Zerodha Kite token health check. Sends Telegram alert if re-auth is needed.
- 8:00 PM IST (Mon-Thu): Multi-window 4-window position reviews for all active open positions in trading_journal.db.
  Detects target milestones (T1 Met — Hold for T2, T2 Met — Exit / Trail, SL Breached — Exit) and records reviews in SQLite.
"""

import sqlite3
import logging
from datetime import date, datetime
from typing import Dict, Any, List, Optional
import pandas as pd

from pathlib import Path
import config
from journal.journal_db import get_open_trades
from review.position_review import evaluate_position_review
from alerts.telegram_bot import send_message, is_configured as is_telegram_configured

logger = logging.getLogger(__name__)

DB_PATH = Path(__file__).parent.parent / "journal" / "trading_journal.db"

# Table initialization
def init_position_review_tables():
    """Ensure position_reviews table exists."""
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS position_reviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            review_date TEXT NOT NULL,
            trade_id INTEGER NOT NULL,
            symbol TEXT NOT NULL,
            target_status TEXT NOT NULL,
            verdict TEXT NOT NULL,
            verdict_reason TEXT NOT NULL,
            ltp REAL NOT NULL,
            entry_price REAL NOT NULL,
            sl_anchor REAL NOT NULL,
            t1 REAL NOT NULL,
            t2 REAL,
            unrealised_pct REAL NOT NULL,
            mfe_pct REAL,
            give_back_pct REAL,
            window_a_json TEXT,
            window_b_json TEXT,
            window_c_json TEXT,
            window_d_json TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(review_date, trade_id) ON CONFLICT REPLACE
        )
    """)
    conn.commit()
    conn.close()

try:
    init_position_review_tables()
except Exception as _e:
    logger.warning("Position review table initialization deferred: %s", _e)


def check_kite_token_health() -> bool:
    """
    7:30 PM IST Pre-Review Token Check.
    Checks if Zerodha Kite access token is valid.
    Sends a Telegram alert if expired or missing.
    """
    logger.info("Running 7:30 PM IST Kite access token health check...")
    if is_telegram_configured():
        send_message("🔍 *[7:30 PM IST] Pre-Review Token Check Started...*")

    try:
        from data.kite_handler import KiteHandler
        handler = KiteHandler()
        if not handler.is_authenticated():
            msg = (
                "⚠️ *Kite Session Expired / Invalid!*\n"
                "Please generate a new request_token via app before *8:00 PM IST* to ensure post-market reviews execute cleanly."
            )
            logger.warning("Kite session expired! Sending Telegram alert.")
            if is_telegram_configured():
                send_message(msg)
            return False

        logger.info("Kite access token is valid.")
        if is_telegram_configured():
            send_message("✅ *Kite Access Token is Active & Valid for 8:00 PM Run.*")
        return True
    except Exception as e:
        logger.error("Error during Kite token check: %s", e)
        msg = f"⚠️ *Kite Token Check Error:* {e}\nPlease check app connectivity before 8:00 PM IST."
        if is_telegram_configured():
            send_message(msg)
        return False


def run_daily_post_market_review(review_date_str: Optional[str] = None) -> List[Dict[str, Any]]:
    """
    8:00 PM IST Mon-Thu Post-Market Open Position Review.
    Evaluates 4-window metrics and target milestones.
    """
    today_str = review_date_str or date.today().isoformat()
    logger.info("Executing 8:00 PM Post-Market Position Review for %s...", today_str)

    if is_telegram_configured():
        send_message(f"🚀 *[8:00 PM IST] Starting Daily Post-Market Position Review ({today_str})...*")

    open_trades = get_open_trades()
    if not open_trades:
        logger.info("No open trades in journal to review.")
        if is_telegram_configured():
            send_message("ℹ️ *8:00 PM Review Finished:* No open trades in journal.")
        return []

    # Fetch live handler
    kite_handler = None
    try:
        from data.kite_handler import KiteHandler
        handler = KiteHandler()
        if handler.is_authenticated():
            kite_handler = handler
    except Exception:
        pass

    reviews_generated = []
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    cur = conn.cursor()

    for trade in open_trades:
        symbol = str(trade["symbol"]).strip().replace(" ", "")
        entry_price = float(trade["entry_price"])
        sl_anchor = float(trade.get("sl_current") or trade["sl"])
        t1 = float(trade["t1"])
        t2 = float(trade["t2"]) if trade.get("t2") else (t1 * 1.15)

        # Get CMP and daily OHLCV
        cmp = entry_price
        df_daily = None
        if kite_handler:
            try:
                q = kite_handler.get_quote(symbol)
                if q and "ltp" in q:
                    cmp = float(q["ltp"])
                from_dt = date.today() - pd.Timedelta(days=120)
                df_daily = kite_handler.get_historical(symbol, from_dt, date.today(), "day")
            except Exception as ex:
                logger.warning("Could not fetch Kite data for %s: %s", symbol, ex)

        # Evaluate 4-window metrics
        eval_res = evaluate_position_review(
            trade=trade,
            df_daily=df_daily,
            cmp=cmp,
            total_open_positions=len(open_trades)
        )

        # Target Milestone Determination
        if cmp >= t1 and cmp < t2:
            target_status = "🎯 T1 Met — Hold for T2"
        elif cmp >= t2:
            target_status = "🏁 T2 Met — Exit / Trail"
        elif cmp <= sl_anchor:
            target_status = "🛑 SL Breached — Exit"
        elif (cmp - sl_anchor) / cmp < 0.03:
            target_status = "⚠️ Near SL Anchor"
        else:
            target_status = "🟢 Hold — Structure Intact"

        window_a = eval_res.get("window_a", {})
        
        # Insert or replace review record
        cur.execute("""
            INSERT INTO position_reviews (
                review_date, trade_id, symbol, target_status, verdict, verdict_reason,
                ltp, entry_price, sl_anchor, t1, t2, unrealised_pct, mfe_pct, give_back_pct,
                conviction, thesis_status, window_a_json, window_b_json, window_c_json, window_d_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(review_date, trade_id) DO UPDATE SET
                target_status = excluded.target_status,
                verdict = excluded.verdict,
                verdict_reason = excluded.verdict_reason,
                ltp = excluded.ltp,
                conviction = excluded.conviction,
                thesis_status = excluded.thesis_status,
                unrealised_pct = excluded.unrealised_pct,
                mfe_pct = excluded.mfe_pct,
                give_back_pct = excluded.give_back_pct
        """, (
            today_str, trade["id"], symbol, target_status, eval_res["verdict"], eval_res["verdict_reason"],
            cmp, entry_price, sl_anchor, t1, t2,
            window_a.get("unrealised_pct", 0.0), window_a.get("mfe_pct", 0.0), window_a.get("give_back_pct", 0.0),
            eval_res.get("conviction", 10 if eval_res["verdict"] == "EXIT" else 7),
            eval_res.get("thesis_status", "BROKEN" if eval_res["verdict"] == "EXIT" else ("WEAKENING" if eval_res["verdict"] == "TRIM_50" else "INTACT")),
            pd.Series(eval_res.get("window_a", {})).to_json(),
            pd.Series(eval_res.get("window_b", {})).to_json(),
            pd.Series(eval_res.get("window_c", {})).to_json(),
            pd.Series(eval_res.get("window_d", {})).to_json(),
        ))

        rec = {
            "symbol": symbol,
            "target_status": target_status,
            "verdict": eval_res["verdict"],
            "reason": eval_res["verdict_reason"],
            "ltp": cmp,
            "entry_price": entry_price,
            "t1": t1,
        }
        reviews_generated.append(rec)

    conn.commit()
    conn.close()

    # If Friday 8 PM run, trigger Weekly Opportunity Loss & Closed-Loop Discovery Pipeline
    if date.today().weekday() == 4:
        try:
            from analytics.opportunity_audit import run_full_trade_audit, feed_missed_winners_to_discovery_lab
            logger.info("Friday 8:00 PM IST — Running Weekly Trade Audit & Closed-Loop Discovery Pipeline.")
            run_full_trade_audit()
            feed_missed_winners_to_discovery_lab()
        except Exception as _ex_wk:
            logger.error("Friday Weekly Trade Audit execution failed: %s", _ex_wk)

    # Dispatch Telegram summary
    if is_telegram_configured() and reviews_generated:
        summary_lines = [f"🌙 *8:00 PM Post-Market Position Review ({today_str})*\n"]
        for r in reviews_generated:
            summary_lines.append(f"• *{r['symbol']}*: `{r['target_status']}` | Verdict: *{r['verdict']}*\n  _Reason: {r['reason']}_")
        send_message("\n".join(summary_lines))

    return reviews_generated


def get_latest_position_reviews() -> Dict[str, Dict[str, Any]]:
    """Fetch most recent position review by symbol."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    rows = conn.execute("""
        SELECT symbol, target_status, verdict, verdict_reason, ltp, review_date
        FROM position_reviews
        ORDER BY id DESC
    """).fetchall()
    conn.close()

    latest = {}
    for r in rows:
        sym = r["symbol"]
        if sym not in latest:
            latest[sym] = dict(r)
    return latest
