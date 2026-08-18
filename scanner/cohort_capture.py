"""
Cohort Signal Capture & Backfill Engine (Step 4 / M2)

Captures all scanner recommendations at scan time (taken AND rejected setups)
and runs nightly OHLCV backfills for 5, 10, and 20-session outcomes.

Decoupled from live position management soStatistics jobs never block execution.
"""

import sqlite3
import logging
from pathlib import Path
from typing import Dict, Any, List, Optional
import pandas as pd

logger = logging.getLogger(__name__)
DB_PATH = Path(r"c:\trading-app-kite\journal\trading_journal.db")

_CREATE_COHORT_TABLES_SQL = """
CREATE TABLE IF NOT EXISTS signal_cohort (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scan_date TEXT NOT NULL,
    symbol TEXT NOT NULL,
    scan_price REAL NOT NULL,
    sl_anchor REAL NOT NULL,
    t1 REAL NOT NULL,
    t2 REAL,
    sl_depth_pct REAL NOT NULL,
    rr_ratio REAL NOT NULL,
    was_taken INTEGER DEFAULT 0,
    haiku_score REAL,
    sonnet_score REAL,
    trig_volume_character INTEGER DEFAULT 0,
    trig_pattern_break INTEGER DEFAULT 0,
    trig_level_break INTEGER DEFAULT 0,
    trig_consolidation INTEGER DEFAULT 0,
    trig_news INTEGER DEFAULT 0,
    ctx_nifty50_regime TEXT,
    ctx_midcap_regime TEXT,
    ctx_smallcap_regime TEXT,
    ctx_cohort_leader TEXT,
    created_at TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS cohort_outcomes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    cohort_id INTEGER NOT NULL,
    symbol TEXT NOT NULL,
    scan_date TEXT NOT NULL,
    ret_5_pct REAL,
    ret_10_pct REAL,
    ret_20_pct REAL,
    mfe_pct REAL,
    mae_pct REAL,
    path_shape TEXT,
    shakeout_then_run INTEGER DEFAULT 0,
    last_updated TEXT DEFAULT (datetime('now')),
    FOREIGN KEY (cohort_id) REFERENCES signal_cohort(id)
);
"""

def init_cohort_tables(db_path: Optional[Path] = None) -> None:
    """Initialize cohort tables in database."""
    path = db_path or DB_PATH
    conn = sqlite3.connect(path)
    conn.executescript(_CREATE_COHORT_TABLES_SQL)
    conn.commit()
    conn.close()

def record_cohort_signal(signal: Dict[str, Any], db_path: Optional[Path] = None) -> int:
    """
    Record a scanner recommendation signal into the signal_cohort table.
    """
    path = db_path or DB_PATH
    init_cohort_tables(path)
    
    conn = sqlite3.connect(path)
    cursor = conn.cursor()
    
    scan_price = float(signal["scan_price"])
    sl_anchor = float(signal["sl_anchor"])
    sl_depth_pct = ((scan_price - sl_anchor) / scan_price) * 100 if scan_price > 0 else 0.0
    
    t1 = float(signal["t1"])
    rr_ratio = (t1 - scan_price) / (scan_price - sl_anchor) if (scan_price - sl_anchor) > 0 else 0.0

    cursor.execute(
        """
        INSERT INTO signal_cohort (
            scan_date, symbol, scan_price, sl_anchor, t1, t2,
            sl_depth_pct, rr_ratio, was_taken, haiku_score, sonnet_score,
            trig_volume_character, trig_pattern_break, trig_level_break,
            trig_consolidation, trig_news, ctx_nifty50_regime,
            ctx_midcap_regime, ctx_smallcap_regime, ctx_cohort_leader
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            signal["scan_date"],
            signal["symbol"],
            scan_price,
            sl_anchor,
            t1,
            signal.get("t2"),
            round(sl_depth_pct, 2),
            round(rr_ratio, 2),
            int(signal.get("was_taken", 0)),
            signal.get("haiku_score"),
            signal.get("sonnet_score"),
            int(signal.get("trig_volume_character", 0)),
            int(signal.get("trig_pattern_break", 0)),
            int(signal.get("trig_level_break", 0)),
            int(signal.get("trig_consolidation", 0)),
            int(signal.get("trig_news", 0)),
            signal.get("ctx_nifty50_regime"),
            signal.get("ctx_midcap_regime"),
            signal.get("ctx_smallcap_regime"),
            signal.get("ctx_cohort_leader"),
        )
    )
    conn.commit()
    cohort_id = cursor.lastrowid
    conn.close()
    logger.info("Cohort signal recorded: id=%d symbol=%s scan_date=%s", cohort_id, signal["symbol"], signal["scan_date"])
    return cohort_id

def evaluate_path_shape(df_ohlcv: pd.DataFrame, scan_price: float, sl_anchor: float) -> Tuple[str, bool]:
    """
    Evaluate forward path shape and shakeout_then_run classification.
    """
    if df_ohlcv is None or len(df_ohlcv) == 0:
        return "INSUFFICIENT_DATA", False

    lows = df_ohlcv["low"].astype(float)
    closes = df_ohlcv["close"].astype(float)

    breached_anchor = (lows <= sl_anchor).any()
    final_close_above = float(closes.iloc[-1]) > scan_price

    shakeout_then_run = bool(breached_anchor and final_close_above)

    if shakeout_then_run:
        path_shape = "SHAKEOUT_THEN_RUN"
    elif not breached_anchor and final_close_above:
        path_shape = "DIRECT_RUN"
    elif breached_anchor and not final_close_above:
        path_shape = "FAILED_BREAKOUT"
    else:
        path_shape = "CHOPPY"

    return path_shape, shakeout_then_run

def backfill_cohort_outcomes(fetch_ohlcv_fn, db_path: Optional[Path] = None) -> int:
    """
    Nightly backfill job for pending cohort signals.
    """
    path = db_path or DB_PATH
    init_cohort_tables(path)

    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    # Find cohort signals missing outcome records
    cursor.execute("""
    SELECT c.* FROM signal_cohort c
    LEFT JOIN cohort_outcomes o ON c.id = o.cohort_id
    WHERE o.id IS NULL
    """)
    pending_signals = cursor.fetchall()

    processed_count = 0
    for s in pending_signals:
        cohort_id = s["id"]
        symbol = s["symbol"]
        scan_date_str = s["scan_date"]
        scan_price = float(s["scan_price"])
        sl_anchor = float(s["sl_anchor"])

        try:
            df_ohlcv = fetch_ohlcv_fn(symbol, scan_date_str)
            if df_ohlcv is None or len(df_ohlcv) < 5:
                continue

            closes = df_ohlcv["close"].astype(float)
            highs = df_ohlcv["high"].astype(float)
            lows = df_ohlcv["low"].astype(float)

            ret_5 = ((closes.iloc[4] - scan_price) / scan_price * 100) if len(closes) >= 5 else None
            ret_10 = ((closes.iloc[9] - scan_price) / scan_price * 100) if len(closes) >= 10 else None
            ret_20 = ((closes.iloc[19] - scan_price) / scan_price * 100) if len(closes) >= 20 else None

            mfe_pct = ((highs.max() - scan_price) / scan_price * 100)
            mae_pct = ((lows.min() - scan_price) / scan_price * 100)

            path_shape, shakeout_flag = evaluate_path_shape(df_ohlcv, scan_price, sl_anchor)

            cursor.execute(
                """
                INSERT INTO cohort_outcomes (
                    cohort_id, symbol, scan_date, ret_5_pct, ret_10_pct, ret_20_pct,
                    mfe_pct, mae_pct, path_shape, shakeout_then_run
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    cohort_id, symbol, scan_date_str,
                    round(ret_5, 2) if ret_5 is not None else None,
                    round(ret_10, 2) if ret_10 is not None else None,
                    round(ret_20, 2) if ret_20 is not None else None,
                    round(mfe_pct, 2), round(mae_pct, 2),
                    path_shape, int(shakeout_flag)
                )
            )
            processed_count += 1
        except Exception as e:
            logger.error("Error backfilling cohort_id %d symbol %s: %s", cohort_id, symbol, e)

    conn.commit()
    conn.close()
    logger.info("Backfilled %d cohort outcomes.", processed_count)
    return processed_count
