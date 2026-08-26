"""
Trade Journal Database — SQLite storage for all trades.

Database file: journal/trading_journal.db (created on first use).
Schema auto-created if not exists.
"""

import logging
import os
import sqlite3
from collections import defaultdict
from datetime import date
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger(__name__)

_DB_PATH = Path(__file__).parent / "trading_journal.db"

_REQUIRED_FIELDS = {"symbol", "entry_date", "entry_price", "sl", "t1", "quantity"}

_CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS trades (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    symbol TEXT NOT NULL,
    entry_date TEXT NOT NULL,
    entry_price REAL NOT NULL,
    sl REAL NOT NULL,
    sl_initial REAL,
    sl_current REAL,
    sl_backstop REAL,
    data_quality TEXT DEFAULT 'CLEAN',
    t1 REAL NOT NULL,
    t2 REAL,
    quantity INTEGER NOT NULL,
    pattern TEXT,
    sector TEXT,
    market_condition TEXT,
    timeframe TEXT,
    status TEXT DEFAULT 'open',
    outcome TEXT,
    exit_price REAL,
    exit_date TEXT,
    pnl REAL,
    notes TEXT,
    haiku_score REAL,
    sonnet_score REAL,
    created_at TEXT DEFAULT (datetime('now'))
)
"""

_CREATE_SL_UPDATES_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS sl_updates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    trade_id INTEGER NOT NULL,
    update_ts TIMESTAMP DEFAULT (datetime('now')),
    old_sl REAL NOT NULL,
    new_sl REAL NOT NULL,
    reason TEXT NOT NULL,
    source TEXT NOT NULL,
    FOREIGN KEY (trade_id) REFERENCES trades(id)
);
"""

_CREATE_FILTER_REJECTIONS_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS filter_rejections (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scan_run_id TEXT NOT NULL,
    scan_date TEXT NOT NULL,
    symbol TEXT NOT NULL,
    rule TEXT NOT NULL,
    trigger_value REAL,
    threshold REAL,
    stage TEXT DEFAULT 'PRE_LLM_GATE',
    created_at TEXT DEFAULT (datetime('now')),
    UNIQUE(scan_run_id, symbol, rule)
);
"""


_CREATE_KB_PROPOSALS_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS kb_proposals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    proposal_hash TEXT NOT NULL UNIQUE,
    target_section TEXT NOT NULL,
    dimension TEXT NOT NULL,
    weighted_n REAL NOT NULL,
    raw_t1_count INTEGER NOT NULL,
    persistence_weeks INTEGER NOT NULL,
    regimes TEXT NOT NULL,
    contamination_pct REAL NOT NULL,
    effect_pts REAL NOT NULL,
    classification TEXT NOT NULL,
    proposal_text TEXT NOT NULL,
    status TEXT DEFAULT 'PENDING',
    action_ts TEXT
);
"""

_CREATE_WEEKLY_POST_MORTEMS_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS weekly_post_mortems (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    analysis_date TEXT NOT NULL,
    symbol TEXT NOT NULL,
    original_verdict TEXT,
    pattern TEXT,
    primary_driver TEXT,
    external_shock_flag INTEGER DEFAULT 0,
    shock_description TEXT,
    indicator_behavior_summary TEXT,
    outcome_verdict TEXT,
    key_learnings TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
"""

_CREATE_TRADE_AUDIT_RECORDS_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS trade_audit_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    audit_date TEXT NOT NULL,
    symbol TEXT NOT NULL,
    audit_type TEXT NOT NULL,
    setup_date TEXT NOT NULL,
    setup_pattern TEXT,
    tool_recommendation TEXT NOT NULL,
    user_action TEXT NOT NULL,
    divergence_type TEXT,
    target_met_date TEXT,
    return_pct REAL DEFAULT 0.0,
    pnl_impact_inr REAL DEFAULT 0.0,
    r_impact REAL DEFAULT 0.0,
    root_cause_analysis TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
"""

_CREATE_POSITION_REVIEWS_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS position_reviews (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    review_date TEXT NOT NULL,
    symbol TEXT NOT NULL,
    entry_price REAL NOT NULL,
    sl_anchor REAL NOT NULL,
    t1 REAL NOT NULL,
    verdict TEXT NOT NULL,
    verdict_reason TEXT NOT NULL,
    conviction INTEGER,
    thesis_status TEXT,
    revised_sl_current REAL,
    risk_flags TEXT,
    payload_hash TEXT,
    model_id TEXT,
    window_a TEXT,
    window_b TEXT,
    window_c TEXT,
    window_d TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
"""

_CREATE_BACKTEST_RESULTS_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS backtest_results (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    rule_name TEXT NOT NULL,
    sample_n INTEGER,
    win_rate_pct REAL,
    expectancy_r REAL,
    profit_factor REAL,
    total_pnl_inr REAL,
    firewall_passed INTEGER,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
"""

_CREATE_WEEKLY_INSIGHTS_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS weekly_insights (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    week_date TEXT NOT NULL,
    insight_type TEXT,
    insight_text TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
"""


def _get_db_path() -> Path:
    """Return the database path (allows override for testing)."""
    return _DB_PATH


def _migrate_db(conn: sqlite3.Connection) -> None:
    """Ensure all required columns and constraints exist in DB."""
    cur = conn.cursor()

    # 1. Migrate trades table columns
    trade_cols = [c[1] for c in cur.execute("PRAGMA table_info(trades)").fetchall()]
    migration_needed = False
    
    if "sl_initial" not in trade_cols:
        cur.execute("ALTER TABLE trades ADD COLUMN sl_initial REAL")
        migration_needed = True
    if "sl_current" not in trade_cols:
        cur.execute("ALTER TABLE trades ADD COLUMN sl_current REAL")
        migration_needed = True
    if "sl_backstop" not in trade_cols:
        cur.execute("ALTER TABLE trades ADD COLUMN sl_backstop REAL")
        migration_needed = True
    if "data_quality" not in trade_cols:
        cur.execute("ALTER TABLE trades ADD COLUMN data_quality TEXT DEFAULT 'CLEAN'")
        migration_needed = True
    if "force_time_stop" not in trade_cols:
        cur.execute("ALTER TABLE trades ADD COLUMN force_time_stop TEXT")
        migration_needed = True
    if "sl_gtt_actual" not in trade_cols:
        cur.execute("ALTER TABLE trades ADD COLUMN sl_gtt_actual REAL")
        migration_needed = True
    if "sl_gtt_synced_at" not in trade_cols:
        cur.execute("ALTER TABLE trades ADD COLUMN sl_gtt_synced_at TEXT")
        migration_needed = True

    # Backfill default values only if migration was performed or safely try
    if migration_needed:
        try:
            cur.execute("UPDATE trades SET sl_current = sl WHERE sl_current IS NULL")
            cur.execute("UPDATE trades SET sl_gtt_actual = sl_current WHERE sl_gtt_actual IS NULL")
            cur.execute("""
                UPDATE trades
                SET sl_initial = sl,
                    sl_backstop = entry_price - 1.5 * (entry_price - sl),
                    data_quality = 'CLEAN'
                WHERE sl_initial IS NULL AND (sl != entry_price OR entry_price IS NULL)
            """)
            cur.execute("""
                UPDATE trades
                SET sl_initial = NULL,
                    data_quality = 'DEGRADED'
                WHERE sl = entry_price AND status = 'closed'
            """)
            cur.execute("UPDATE trades SET data_quality = 'CLEAN' WHERE data_quality IS NULL")
        except sqlite3.OperationalError:
            pass

    # 2. Migrate filter_rejections table
    rej_cols = [c[1] for c in cur.execute("PRAGMA table_info(filter_rejections)").fetchall()]
    if rej_cols and "scan_run_id" not in rej_cols:
        cur.execute("ALTER TABLE filter_rejections ADD COLUMN scan_run_id TEXT DEFAULT 'LEGACY'")
    if rej_cols and "stage" not in rej_cols:
        cur.execute("ALTER TABLE filter_rejections ADD COLUMN stage TEXT DEFAULT 'PRE_LLM_GATE'")

    # Ensure scan_run_id is populated for legacy rows
    cur.execute("UPDATE filter_rejections SET scan_run_id = scan_date || 'T00:00' WHERE scan_run_id IS NULL OR scan_run_id = 'LEGACY'")
    cur.execute("""
        DELETE FROM filter_rejections
        WHERE rowid NOT IN (
            SELECT MAX(rowid)
            FROM filter_rejections
            GROUP BY scan_run_id, symbol, rule
        )
    """)
    cur.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_filter_rejections_run_sym_rule ON filter_rejections(scan_run_id, symbol, rule)")

    # 3. Migrate position_reviews table (if exists)
    try:
        rev_cols = [c[1] for c in cur.execute("PRAGMA table_info(position_reviews)").fetchall()]
        if rev_cols:
            if "conviction" not in rev_cols:
                cur.execute("ALTER TABLE position_reviews ADD COLUMN conviction INTEGER")
            if "thesis_status" not in rev_cols:
                cur.execute("ALTER TABLE position_reviews ADD COLUMN thesis_status TEXT")
            if "revised_sl_current" not in rev_cols:
                cur.execute("ALTER TABLE position_reviews ADD COLUMN revised_sl_current REAL")
            if "risk_flags" not in rev_cols:
                cur.execute("ALTER TABLE position_reviews ADD COLUMN risk_flags TEXT")
            if "payload_hash" not in rev_cols:
                cur.execute("ALTER TABLE position_reviews ADD COLUMN payload_hash TEXT")
            if "model_id" not in rev_cols:
                cur.execute("ALTER TABLE position_reviews ADD COLUMN model_id TEXT")
    except Exception:
        pass

    conn.commit()


def _connect(db_path: Optional[Path] = None) -> sqlite3.Connection:
    """Get a connection to the SQLite database. Auto-seeds from seed_trading_journal.db if main DB is empty."""
    path = db_path or _get_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)

    seed_path = path.parent / "seed_trading_journal.db"
    if not path.exists() and seed_path.exists():
        import shutil
        try:
            shutil.copyfile(seed_path, path)
        except Exception:
            pass

    conn = sqlite3.connect(str(path), timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute(_CREATE_TABLE_SQL)
    conn.execute(_CREATE_SL_UPDATES_TABLE_SQL)
    conn.execute(_CREATE_FILTER_REJECTIONS_TABLE_SQL)
    conn.execute(_CREATE_KB_PROPOSALS_TABLE_SQL)
    conn.execute(_CREATE_WEEKLY_POST_MORTEMS_TABLE_SQL)
    conn.execute(_CREATE_TRADE_AUDIT_RECORDS_TABLE_SQL)
    conn.execute(_CREATE_POSITION_REVIEWS_TABLE_SQL)
    conn.execute(_CREATE_BACKTEST_RESULTS_TABLE_SQL)
    conn.execute(_CREATE_WEEKLY_INSIGHTS_TABLE_SQL)
    conn.commit()

    # Auto-seed if database tables are empty
    try:
        trade_cnt = conn.execute("SELECT COUNT(*) FROM trades").fetchone()[0]
        if trade_cnt == 0 and seed_path.exists() and path != seed_path:
            conn.close()
            import shutil
            shutil.copyfile(seed_path, path)
            conn = sqlite3.connect(str(path), timeout=30.0)
            conn.row_factory = sqlite3.Row
    except Exception:
        pass

    _migrate_db(conn)
    return conn


def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    """Convert a sqlite3.Row to a plain dict."""
    return dict(row)


# Module-level db_path override for testing
_db_path_override: Optional[Path] = None


def set_db_path(path: Path) -> None:
    """Override the database path (for testing)."""
    global _db_path_override
    _db_path_override = path


def _get_conn() -> sqlite3.Connection:
    """Get connection using override path if set."""
    return _connect(_db_path_override)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def log_trade(trade: dict[str, Any]) -> int:
    """
    Insert a new trade into the journal with 3-stop storage architecture.

    Required fields: symbol, entry_date, entry_price, sl, t1, quantity
    Optional: t2, pattern, sector, market_condition, timeframe,
              haiku_score, sonnet_score, notes, sl_initial, sl_current, sl_backstop, data_quality

    Returns:
        The inserted trade ID.

    Raises:
        ValueError: If required fields are missing.
    """
    missing = _REQUIRED_FIELDS - set(trade.keys())
    if missing:
        raise ValueError(f"Missing required fields: {missing}")

    from data.kite_handler import normalize_symbol
    sym = normalize_symbol(trade["symbol"])
    entry_price = float(trade["entry_price"])
    sl = float(trade["sl"])
    sl_initial = float(trade.get("sl_initial", sl))
    sl_current = float(trade.get("sl_current", sl))
    sl_backstop = float(trade.get("sl_backstop", entry_price - 1.5 * (entry_price - sl_initial)))
    data_quality = str(trade.get("data_quality", "CLEAN"))

    conn = _get_conn()
    try:
        cursor = conn.execute(
            """
            INSERT INTO trades (
                symbol, entry_date, entry_price, sl, sl_initial, sl_current, sl_backstop, data_quality,
                t1, t2, quantity, pattern, sector, market_condition, timeframe,
                haiku_score, sonnet_score, notes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                sym,
                trade["entry_date"],
                entry_price,
                sl,
                sl_initial,
                sl_current,
                sl_backstop,
                data_quality,
                trade["t1"],
                trade.get("t2"),
                trade["quantity"],
                trade.get("pattern"),
                trade.get("sector"),
                trade.get("market_condition"),
                trade.get("timeframe"),
                trade.get("haiku_score"),
                trade.get("sonnet_score"),
                trade.get("notes"),
            ),
        )
        conn.commit()
        trade_id = cursor.lastrowid
        logger.info("Trade logged: id=%d symbol=%s (SL Initial=%.2f, Backstop=%.2f)", trade_id, trade["symbol"], sl_initial, sl_backstop)
        return trade_id
    finally:
        conn.close()


def get_open_trades() -> list[dict[str, Any]]:
    """Return all trades with status = 'open'."""
    conn = _get_conn()
    try:
        rows = conn.execute(
            "SELECT * FROM trades WHERE status = 'open' ORDER BY entry_date DESC"
        ).fetchall()
        return [_row_to_dict(r) for r in rows]
    finally:
        conn.close()


def get_closed_trades() -> list[dict[str, Any]]:
    """Return all trades with status != 'open'."""
    conn = _get_conn()
    try:
        rows = conn.execute(
            "SELECT * FROM trades WHERE status != 'open' ORDER BY exit_date DESC"
        ).fetchall()
        return [_row_to_dict(r) for r in rows]
    finally:
        conn.close()


def get_trade(trade_id: int) -> Optional[dict[str, Any]]:
    """Return a single trade by ID, or None if not found."""
    conn = _get_conn()
    try:
        row = conn.execute(
            "SELECT * FROM trades WHERE id = ?", (trade_id,)
        ).fetchone()
        return _row_to_dict(row) if row else None
    finally:
        conn.close()


def get_all_trades() -> list[dict[str, Any]]:
    """Return all trades regardless of status."""
    conn = _get_conn()
    try:
        rows = conn.execute(
            "SELECT * FROM trades ORDER BY entry_date DESC"
        ).fetchall()
        return [_row_to_dict(r) for r in rows]
    finally:
        conn.close()


def get_open_positions_with_live_data(kite_handler=None) -> list[dict[str, Any]]:
    """
    Return open trades enriched with live market data.

    For each open trade, adds:
        - live_current_price: current LTP from Kite
        - live_pnl: (current - entry) * quantity
        - live_pnl_pct: % change from entry
        - status: 'SL_HIT' if CMP <= SL, else 'OPEN'

    Args:
        kite_handler: Optional KiteHandler instance. If None, returns
                      open trades without live data.

    Returns:
        List of trade dicts with live fields added.
    """
    open_trades = get_open_trades()

    if not open_trades:
        return []

    for trade in open_trades:
        symbol = trade["symbol"]
        entry = trade["entry_price"]
        sl = trade["sl"]
        qty = trade["quantity"]

        # Default live values (no connection)
        trade["live_current_price"] = entry
        trade["live_pnl"] = 0.0
        trade["live_pnl_pct"] = 0.0

        if kite_handler:
            try:
                quote = kite_handler.get_quote(symbol)
                cmp = quote["ltp"]
                trade["live_current_price"] = cmp
                trade["live_pnl"] = (cmp - entry) * qty
                trade["live_pnl_pct"] = ((cmp - entry) / entry) * 100 if entry else 0.0

                # Check if SL hit
                if cmp <= sl:
                    trade["status"] = "SL_HIT"
            except Exception:
                pass  # Keep defaults on failure

    return open_trades


def update_outcome(
    trade_id: int,
    outcome: str,
    exit_price: float,
    exit_date: str,
) -> bool:
    """
    Close a trade with the given outcome.

    Args:
        trade_id:   Trade ID to update
        outcome:    'SL_HIT', 'T1_HIT', 'T2_HIT', or 'MANUAL_EXIT'
        exit_price: Price at which the trade was exited
        exit_date:  Date of exit (ISO format string)

    Returns:
        True on success, False if trade not found.
    """
    conn = _get_conn()
    try:
        trade = conn.execute(
            "SELECT * FROM trades WHERE id = ?", (trade_id,)
        ).fetchone()

        if not trade:
            return False

        entry_price = trade["entry_price"]
        quantity = trade["quantity"]
        pnl = (exit_price - entry_price) * quantity

        conn.execute(
            """
            UPDATE trades
            SET status = 'closed', outcome = ?, exit_price = ?,
                exit_date = ?, pnl = ?
            WHERE id = ?
            """,
            (outcome, exit_price, exit_date, pnl, trade_id),
        )
        conn.commit()

        logger.info(
            "Trade %d closed: outcome=%s pnl=%.2f", trade_id, outcome, pnl
        )
        return True
    finally:
        conn.close()


def partial_close(
    trade_id: int,
    exit_qty: int,
    exit_price: float,
    outcome: str,
    exit_date: str,
    new_sl: float = None,
) -> bool:
    """
    Partially close a trade — splits into closed portion + remaining open position.

    Args:
        trade_id:    Trade ID to partially close
        exit_qty:    Quantity to exit
        exit_price:  Price at which partial qty is exited
        outcome:     'T1_HIT', 'T2_HIT', 'PARTIAL_EXIT'
        exit_date:   Date of partial exit (ISO format)
        new_sl:      New stop loss for remaining position (optional)

    Returns:
        True on success.
    """
    conn = _get_conn()
    try:
        trade = conn.execute(
            "SELECT * FROM trades WHERE id = ?", (trade_id,)
        ).fetchone()

        if not trade:
            return False

        current_qty = trade["quantity"]
        if exit_qty >= current_qty:
            # Full close — use regular close
            conn.close()
            return update_outcome(trade_id, outcome, exit_price, exit_date)

        entry_price = trade["entry_price"]
        remaining_qty = current_qty - exit_qty
        partial_pnl = (exit_price - entry_price) * exit_qty

        # 1. Create a closed trade for the exited portion
        conn.execute(
            """
            INSERT INTO trades (
                symbol, entry_date, entry_price, sl, t1, t2, quantity,
                pattern, sector, status, outcome, exit_price, exit_date, pnl
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'closed', ?, ?, ?, ?)
            """,
            (
                trade["symbol"],
                trade["entry_date"],
                entry_price,
                trade["sl"],
                trade["t1"],
                trade["t2"],
                exit_qty,
                trade["pattern"],
                trade["sector"],
                outcome,
                exit_price,
                exit_date,
                partial_pnl,
            ),
        )

        # 2. Update the original trade with remaining qty and new SL
        update_sl = new_sl if new_sl else trade["sl"]
        conn.execute(
            "UPDATE trades SET quantity = ?, sl = ? WHERE id = ?",
            (remaining_qty, update_sl, trade_id),
        )

        conn.commit()
        logger.info(
            "Trade %d partial close: %d/%d qty @ %.2f, pnl=%.2f, remaining=%d, new_sl=%.2f",
            trade_id, exit_qty, current_qty, exit_price, partial_pnl, remaining_qty, update_sl,
        )
        return True
    finally:
        conn.close()


def update_trade(trade_id: int, updates: dict[str, Any]) -> bool:
    """
    Update fields on an open trade.

    Args:
        trade_id: Trade ID to update
        updates:  Dict of field_name → new_value. Allowed fields:
                  entry_price, sl, t1, t2, quantity, pattern, sector, notes

    Returns:
        True if updated successfully.
    """
    allowed_fields = {"entry_price", "sl", "t1", "t2", "quantity", "pattern", "sector", "notes"}
    filtered = {k: v for k, v in updates.items() if k in allowed_fields and v is not None}

    if not filtered:
        return False

    conn = _get_conn()
    try:
        set_clause = ", ".join(f"{k} = ?" for k in filtered)
        values = list(filtered.values()) + [trade_id]
        conn.execute(
            f"UPDATE trades SET {set_clause} WHERE id = ?",
            values,
        )
        conn.commit()
        logger.info("Trade %d updated: %s", trade_id, filtered)
        return True
    finally:
        conn.close()


def get_win_rates() -> dict[str, Any]:
    """
    Calculate win rates from closed trades.

    Returns {} if fewer than 20 closed trades.
    A "win" = outcome is T1_HIT or T2_HIT.

    Returns:
        Dict with keys: overall_win_rate, by_pattern, by_sector, by_market_condition
    """
    closed = get_closed_trades()

    if len(closed) < 20:
        return {}

    total = len(closed)
    wins = sum(1 for t in closed if t.get("outcome") in ("T1_HIT", "T2_HIT"))
    overall_win_rate = round((wins / total) * 100, 1) if total > 0 else 0.0

    def _breakdown(field: str) -> dict[str, dict[str, Any]]:
        groups: dict[str, list] = {}
        for t in closed:
            key = t.get(field) or "Unknown"
            groups.setdefault(key, []).append(t)

        result = {}
        for key, trades in groups.items():
            t_total = len(trades)
            t_wins = sum(1 for t in trades if t.get("outcome") in ("T1_HIT", "T2_HIT"))
            result[key] = {
                "wins": t_wins,
                "total": t_total,
                "win_rate": round((t_wins / t_total) * 100, 1) if t_total > 0 else 0.0,
            }
        return result

    return {
        "overall_win_rate": overall_win_rate,
        "total_trades": total,
        "total_wins": wins,
        "by_pattern": _breakdown("pattern"),
        "by_sector": _breakdown("sector"),
        "by_market_condition": _breakdown("market_condition"),
    }


def delete_trade(trade_id: int) -> bool:
    """
    Delete a trade from the journal.

    Args:
        trade_id: Trade ID to delete.

    Returns:
        True on success, False if trade not found.
    """
    conn = _get_conn()
    try:
        cursor = conn.execute("DELETE FROM trades WHERE id = ?", (trade_id,))
        conn.commit()
        return cursor.rowcount > 0
    finally:
        conn.close()


def update_trade_sl(
    trade_id: int,
    new_sl: float,
    reason: str,
    source: str = "MANUAL",
) -> bool:
    """
    Update the active stop-loss (sl_current & sl) and log trail audit history.
    """
    conn = _get_conn()
    try:
        trade = conn.execute("SELECT * FROM trades WHERE id = ?", (trade_id,)).fetchone()
        if not trade:
            return False
        old_sl = float(trade["sl_current"] if trade["sl_current"] is not None else trade["sl"])
        conn.execute(
            "UPDATE trades SET sl = ?, sl_current = ? WHERE id = ?",
            (new_sl, new_sl, trade_id),
        )
        conn.execute(
            """
            INSERT INTO sl_updates (trade_id, old_sl, new_sl, reason, source)
            VALUES (?, ?, ?, ?, ?)
            """,
            (trade_id, old_sl, new_sl, reason, source),
        )
        conn.commit()
        logger.info("Trade %d SL updated: %.2f -> %.2f (%s)", trade_id, old_sl, new_sl, reason)
        return True
    finally:
        conn.close()


def get_sl_updates(trade_id: Optional[int] = None) -> list[dict[str, Any]]:
    """Return SL trail history for a trade (or all trades)."""
    conn = _get_conn()
    try:
        if trade_id:
            rows = conn.execute(
                "SELECT * FROM sl_updates WHERE trade_id = ? ORDER BY id ASC",
                (trade_id,),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM sl_updates ORDER BY id DESC").fetchall()
        return [_row_to_dict(r) for r in rows]
    finally:
        conn.close()


def log_filter_rejection(
    scan_date: str,
    symbol: str,
    rule: str,
    trigger_value: Optional[float] = None,
    threshold: Optional[float] = None,
    scan_run_id: Optional[str] = None,
    stage: str = "PRE_LLM_GATE",
) -> int:
    """
    Log a pre-AI or Sonnet filter rejection with scan_run_id tracking.

    Returns:
        Inserted rejection ID.
    """
    run_id = scan_run_id or f"{scan_date}T00:00"
    conn = _get_conn()
    try:
        cursor = conn.execute(
            """
            INSERT INTO filter_rejections (scan_run_id, scan_date, symbol, rule, trigger_value, threshold, stage)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(scan_run_id, symbol, rule) DO UPDATE SET
                trigger_value = excluded.trigger_value,
                threshold = excluded.threshold,
                stage = excluded.stage,
                created_at = datetime('now')
            """,
            (run_id, scan_date, symbol, rule, trigger_value, threshold, stage),
        )
        conn.commit()
        return cursor.lastrowid
    finally:
        conn.close()


def get_filter_rejections(scan_date: Optional[str] = None, scan_run_id: Optional[str] = None) -> list[dict[str, Any]]:
    """
    Return logged filter rejections (optionally filtered by scan_date or scan_run_id).
    """
    conn = _get_conn()
    try:
        if scan_run_id:
            rows = conn.execute(
                "SELECT * FROM filter_rejections WHERE scan_run_id = ? ORDER BY id DESC",
                (scan_run_id,),
            ).fetchall()
        elif scan_date:
            rows = conn.execute(
                "SELECT * FROM filter_rejections WHERE scan_date = ? ORDER BY id DESC",
                (scan_date,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM filter_rejections ORDER BY id DESC"
            ).fetchall()
        return [_row_to_dict(r) for r in rows]
    finally:
        conn.close()



def get_roi_metrics(target_date: Optional[date] = None) -> dict[str, Any]:
    """
    Calculate Monthly ROI, YTD ROI, Total ROI, and monthly breakdown from closed trades.

    ROI % = (Net P&L / Capital Invested) * 100

    Args:
        target_date: Optional reference date (defaults to date.today()).

    Returns:
        Dict with keys:
            - monthly_roi: float (%)
            - monthly_pnl: float (₹)
            - monthly_invested: float (₹)
            - monthly_trades_count: int
            - ytd_roi: float (%)
            - ytd_pnl: float (₹)
            - ytd_invested: float (₹)
            - ytd_trades_count: int
            - total_roi: float (%)
            - total_pnl: float (₹)
            - total_invested: float (₹)
            - total_trades_count: int
            - monthly_breakdown: list of dicts sorted by month DESC
    """
    closed = get_closed_trades()
    ref_date = target_date or date.today()
    current_month_str = ref_date.strftime("%Y-%m")
    current_year_str = str(ref_date.year)

    monthly_closed = []
    ytd_closed = []
    m_groups: dict[str, dict[str, Any]] = defaultdict(lambda: {"pnl": 0.0, "invested": 0.0, "count": 0})

    for t in closed:
        pnl = float(t.get("pnl") or 0.0)
        entry_price = float(t.get("entry_price") or 0.0)
        quantity = float(t.get("quantity") or 0)
        invested = entry_price * quantity
        d_str = t.get("exit_date") or t.get("entry_date") or ""

        if d_str.startswith(current_month_str):
            monthly_closed.append(t)

        if d_str.startswith(current_year_str):
            ytd_closed.append(t)

        if len(d_str) >= 7:
            m_key = d_str[:7]
            m_groups[m_key]["pnl"] += pnl
            m_groups[m_key]["invested"] += invested
            m_groups[m_key]["count"] += 1

    # Monthly stats
    m_pnl = sum(float(t.get("pnl") or 0.0) for t in monthly_closed)
    m_inv = sum(float(t.get("entry_price") or 0.0) * float(t.get("quantity") or 0) for t in monthly_closed)
    m_roi = round((m_pnl / m_inv * 100.0), 2) if m_inv > 0 else 0.0

    # YTD stats
    y_pnl = sum(float(t.get("pnl") or 0.0) for t in ytd_closed)
    y_inv = sum(float(t.get("entry_price") or 0.0) * float(t.get("quantity") or 0) for t in ytd_closed)
    y_roi = round((y_pnl / y_inv * 100.0), 2) if y_inv > 0 else 0.0

    # Total stats
    t_pnl = sum(float(t.get("pnl") or 0.0) for t in closed)
    t_inv = sum(float(t.get("entry_price") or 0.0) * float(t.get("quantity") or 0) for t in closed)
    t_roi = round((t_pnl / t_inv * 100.0), 2) if t_inv > 0 else 0.0

    # Monthly breakdown
    monthly_breakdown = []
    for m_key in sorted(m_groups.keys(), reverse=True):
        pnl = m_groups[m_key]["pnl"]
        inv = m_groups[m_key]["invested"]
        cnt = m_groups[m_key]["count"]
        roi = round((pnl / inv * 100.0), 2) if inv > 0 else 0.0
        monthly_breakdown.append({
            "month": m_key,
            "pnl": round(pnl, 2),
            "invested": round(inv, 2),
            "roi": roi,
            "count": cnt,
        })

    return {
        "monthly_roi": m_roi,
        "monthly_pnl": round(m_pnl, 2),
        "monthly_invested": round(m_inv, 2),
        "monthly_trades_count": len(monthly_closed),
        "ytd_roi": y_roi,
        "ytd_pnl": round(y_pnl, 2),
        "ytd_invested": round(y_inv, 2),
        "ytd_trades_count": len(ytd_closed),
        "total_roi": t_roi,
        "total_pnl": round(t_pnl, 2),
        "total_invested": round(t_inv, 2),
        "total_trades_count": len(closed),
        "monthly_breakdown": monthly_breakdown,
    }


def sync_trade_gtt_actual(trade_id: int, gtt_price: float) -> bool:
    """Update confirmed resting GTT trigger level in Kite."""
    conn = _get_conn()
    try:
        cursor = conn.execute(
            """
            UPDATE trades
            SET sl_gtt_actual = ?, sl_gtt_synced_at = datetime('now')
            WHERE id = ?
            """,
            (gtt_price, trade_id),
        )
        conn.commit()
        return cursor.rowcount > 0
    finally:
        conn.close()


def create_kb_proposal(proposal: dict[str, Any]) -> tuple[bool, int, str]:
    """
    Create or update a KB rule proposal with rejection memory.
    Returns: (is_new_or_updated: bool, proposal_id: int, status: str)
    """
    conn = _get_conn()
    try:
        p_hash = proposal["proposal_hash"]
        existing = conn.execute("SELECT * FROM kb_proposals WHERE proposal_hash = ?", (p_hash,)).fetchone()
        if existing:
            # Check rejection memory: if REJECTED, only resurrect if weighted_n grew by >= 25%
            if existing["status"] == "REJECTED":
                prev_n = float(existing["weighted_n"] or 0)
                curr_n = float(proposal["weighted_n"] or 0)
                if prev_n > 0 and (curr_n - prev_n) / prev_n < 0.25:
                    logger.info("KB proposal %s suppressed by rejection memory (n=%.1f vs prev=%.1f)", p_hash, curr_n, prev_n)
                    return False, existing["id"], "SUPPRESSED"
            
            # Update existing proposal
            conn.execute(
                """
                UPDATE kb_proposals SET
                    weighted_n = ?,
                    raw_t1_count = ?,
                    persistence_weeks = ?,
                    regimes = ?,
                    contamination_pct = ?,
                    effect_pts = ?,
                    classification = ?,
                    proposal_text = ?,
                    action_ts = datetime('now')
                WHERE id = ?
                """,
                (
                    proposal["weighted_n"],
                    proposal["raw_t1_count"],
                    proposal["persistence_weeks"],
                    proposal["regimes"],
                    proposal["contamination_pct"],
                    proposal["effect_pts"],
                    proposal["classification"],
                    proposal["proposal_text"],
                    existing["id"],
                ),
            )
            conn.commit()
            return True, existing["id"], existing["status"]
        else:
            cursor = conn.execute(
                """
                INSERT INTO kb_proposals (
                    proposal_hash, target_section, dimension, weighted_n, raw_t1_count,
                    persistence_weeks, regimes, contamination_pct, effect_pts,
                    classification, proposal_text, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'PENDING')
                """,
                (
                    p_hash,
                    proposal["target_section"],
                    proposal["dimension"],
                    proposal["weighted_n"],
                    proposal["raw_t1_count"],
                    proposal["persistence_weeks"],
                    proposal["regimes"],
                    proposal["contamination_pct"],
                    proposal["effect_pts"],
                    proposal["classification"],
                    proposal["proposal_text"],
                ),
            )
            conn.commit()
            return True, cursor.lastrowid, "PENDING"
    finally:
        conn.close()


def get_active_kb_proposals(status: Optional[str] = "PENDING") -> list[dict[str, Any]]:
    """Return KB proposals (filtered by status or all)."""
    conn = _get_conn()
    try:
        if status:
            rows = conn.execute(
                "SELECT * FROM kb_proposals WHERE status = ? ORDER BY id DESC",
                (status,),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM kb_proposals ORDER BY id DESC").fetchall()
        return [_row_to_dict(r) for r in rows]
    finally:
        conn.close()


def update_kb_proposal_status(proposal_id: int, new_status: str) -> bool:
    """Update status of a KB proposal ('APPROVED', 'REJECTED', 'DEFERRED')."""
    conn = _get_conn()
    try:
        cursor = conn.execute(
            "UPDATE kb_proposals SET status = ?, action_ts = datetime('now') WHERE id = ?",
            (new_status, proposal_id),
        )
        conn.commit()
        return cursor.rowcount > 0
    finally:
        conn.close()


def get_trade_audit_records(audit_type: Optional[str] = None) -> list[dict[str, Any]]:
    """Return trade audit records (missed winners or divergent trades)."""
    conn = _get_conn()
    try:
        if audit_type:
            rows = conn.execute(
                "SELECT * FROM trade_audit_records WHERE audit_type = ? ORDER BY id DESC LIMIT 50",
                (audit_type,),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM trade_audit_records ORDER BY id DESC LIMIT 50").fetchall()
        return [_row_to_dict(r) for r in rows]
    except Exception:
        return []
    finally:
        conn.close()

