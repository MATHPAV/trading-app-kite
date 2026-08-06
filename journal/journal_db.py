"""
Trade Journal Database — SQLite storage for all trades.

Database file: journal/trading_journal.db (created on first use).
Schema auto-created if not exists.
"""

import logging
import os
import sqlite3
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


def _get_db_path() -> Path:
    """Return the database path (allows override for testing)."""
    return _DB_PATH


def _connect(db_path: Optional[Path] = None) -> sqlite3.Connection:
    """Get a connection to the SQLite database."""
    path = db_path or _get_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute(_CREATE_TABLE_SQL)
    conn.commit()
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
    Insert a new trade into the journal.

    Required fields: symbol, entry_date, entry_price, sl, t1, quantity
    Optional: t2, pattern, sector, market_condition, timeframe,
              haiku_score, sonnet_score, notes

    Returns:
        The inserted trade ID.

    Raises:
        ValueError: If required fields are missing.
    """
    missing = _REQUIRED_FIELDS - set(trade.keys())
    if missing:
        raise ValueError(f"Missing required fields: {missing}")

    conn = _get_conn()
    try:
        cursor = conn.execute(
            """
            INSERT INTO trades (
                symbol, entry_date, entry_price, sl, t1, t2, quantity,
                pattern, sector, market_condition, timeframe,
                haiku_score, sonnet_score, notes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                trade["symbol"],
                trade["entry_date"],
                trade["entry_price"],
                trade["sl"],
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
        logger.info("Trade logged: id=%d symbol=%s", trade_id, trade["symbol"])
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
