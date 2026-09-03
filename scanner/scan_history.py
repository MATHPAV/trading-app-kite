"""
Scan History — tracks all Haiku/Sonnet scan results to avoid duplicate scans.

Dedup rules:
- TAKE TRADE / WAIT in last 7 days → skip re-scan, use cached result
- SKIP in last 7 days → allow re-scan (stock may have gained momentum)
- New stock (never scanned) → always scan

Also provides the watchlist of Sonnet-analysed stocks for live tracking.
"""

import json
import logging
import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger(__name__)

_DB_PATH = Path(__file__).parent.parent / "journal" / "trading_journal.db"

_CREATE_SCAN_HISTORY_SQL = """
CREATE TABLE IF NOT EXISTS scan_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    symbol TEXT NOT NULL,
    scan_date TEXT NOT NULL,
    haiku_score REAL,
    haiku_verdict TEXT,
    haiku_pattern TEXT,
    haiku_result TEXT,
    sonnet_result TEXT,
    sonnet_entry REAL,
    sonnet_sl REAL,
    sonnet_t1 REAL,
    sonnet_t2 REAL,
    market_context TEXT,
    created_at TEXT DEFAULT (datetime('now'))
)
"""

_CREATE_INDEX_SQL = """
CREATE INDEX IF NOT EXISTS idx_scan_history_symbol_date
ON scan_history (symbol, scan_date)
"""


def _get_conn() -> sqlite3.Connection:
    """Get DB connection and ensure table exists."""
    _DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(_DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute(_CREATE_SCAN_HISTORY_SQL)
    conn.execute(_CREATE_INDEX_SQL)
    # Auto-purge records older than 90 days
    try:
        cutoff = (date.today() - timedelta(days=90)).isoformat()
        conn.execute("DELETE FROM scan_history WHERE scan_date < ?", (cutoff,))
    except Exception:
        pass
    conn.commit()
    return conn


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def log_scan_result(
    symbol: str,
    haiku_result: dict[str, Any],
    sonnet_result: Optional[dict[str, Any]] = None,
    market_context: str = "",
) -> int:
    """
    Log a scan result to history.

    Args:
        symbol:         Stock symbol
        haiku_result:   Haiku scan result dict
        sonnet_result:  Sonnet deep dive result (None if not sent to Sonnet)
        market_context: Market context string used during scan

    Returns:
        Inserted row ID.
    """
    conn = _get_conn()
    try:
        # Extract Sonnet fields
        s_entry = None
        s_sl = None
        s_t1 = None
        s_t2 = None
        s_json = None

        if sonnet_result:
            trade_setup = sonnet_result.get("trade_setup", {})
            s_entry = trade_setup.get("entry", sonnet_result.get("entry"))
            s_sl = trade_setup.get("sl", sonnet_result.get("sl"))
            s_t1 = trade_setup.get("t1", sonnet_result.get("t1"))
            s_t2 = trade_setup.get("t2", sonnet_result.get("t2"))
            s_json = json.dumps(sonnet_result, default=str)
        elif haiku_result:
            s_entry = haiku_result.get("entry")
            s_sl = haiku_result.get("sl")
            s_t1 = haiku_result.get("t1")
            s_t2 = haiku_result.get("t2")

        if s_entry and s_t1:
            try:
                e_val = float(s_entry)
                t1_val = float(s_t1)
                t2_val = float(s_t2) if s_t2 is not None else 0.0
                if t2_val <= t1_val or t2_val <= 0:
                    s_t2 = round(max(t1_val * 1.08, e_val * 1.15), 2)
            except (ValueError, TypeError):
                pass

        # Determine final verdict: if Sonnet analysed the stock, use Sonnet's final verdict!
        final_verdict = haiku_result.get("verdict", "SKIP")
        if sonnet_result and isinstance(sonnet_result, dict) and sonnet_result.get("verdict"):
            final_verdict = sonnet_result["verdict"]

        cursor = conn.execute(
            """
            INSERT INTO scan_history (
                symbol, scan_date, haiku_score, haiku_verdict, haiku_pattern,
                haiku_result, sonnet_result, sonnet_entry, sonnet_sl,
                sonnet_t1, sonnet_t2, market_context
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                symbol,
                date.today().isoformat(),
                haiku_result.get("score", 0),
                final_verdict,
                haiku_result.get("pattern", ""),
                json.dumps(haiku_result, default=str),
                s_json,
                s_entry,
                s_sl,
                s_t1,
                s_t2,
                market_context,
            ),
        )
        conn.commit()
        return cursor.lastrowid
    finally:
        conn.close()


def get_recent_scans(symbol: str, days: int = 7) -> list[dict[str, Any]]:
    """
    Get scan history for a symbol within the last N days.

    Returns list of scan records, newest first.
    """
    conn = _get_conn()
    try:
        cutoff = (date.today() - timedelta(days=days)).isoformat()
        rows = conn.execute(
            """
            SELECT * FROM scan_history
            WHERE symbol = ? AND scan_date >= ?
            ORDER BY created_at DESC
            """,
            (symbol, cutoff),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def _is_genuine_ai(sonnet_data: dict) -> bool:
    if not isinstance(sonnet_data, dict) or "error" in sonnet_data:
        return False
    return True


def purge_old_scans(days: int = 7) -> int:
    """Purge scan history records older than N days (default: 7 days)."""
    conn = sqlite3.connect(str(_DB_PATH))
    try:
        cutoff = (date.today() - timedelta(days=days)).isoformat()
        cursor = conn.execute("DELETE FROM scan_history WHERE scan_date < ?", (cutoff,))
        conn.commit()
        return cursor.rowcount
    finally:
        conn.close()


def should_rescan(symbol: str, days: int = 7) -> tuple[bool, Optional[dict]]:
    """
    Determine if a stock should be re-scanned.
    Rule: Re-use cached result ONLY if a genuine detailed Secondary AI review exists
    within the last 7 days (saves API tokens). Otherwise scan fresh.
    """
    recent = get_recent_scans(symbol, days)
    if not recent:
        return True, None

    latest = recent[0]
    verdict = str(latest.get("haiku_verdict", "SKIP")).strip().upper()
    if verdict in ("TAKE TRADE", "WAIT", "WATCH", "SONNET_REVIEW") and latest.get("sonnet_result"):
        try:
            sdata = json.loads(latest["sonnet_result"]) if isinstance(latest["sonnet_result"], str) else latest["sonnet_result"]
            if _is_genuine_ai(sdata):
                cached = {
                    "symbol": symbol,
                    "score": float(sdata.get("score") or sdata.get("conviction") or latest.get("haiku_score") or 7.0),
                    "verdict": verdict,
                    "pattern": latest.get("haiku_pattern", ""),
                    "scan_date": latest.get("scan_date", ""),
                    "sonnet": sdata,
                    "thesis": str(sdata.get("thesis") or sdata.get("summary") or "").strip(),
                    "from_cache": True,
                    "days_ago": (date.today() - date.fromisoformat(latest["scan_date"])).days,
                }
                return False, cached
        except Exception:
            pass

    return True, None


def get_sonnet_watchlist() -> list[dict[str, Any]]:
    """
    Get all stocks with actionable verdicts from last 14 days
    that have scan history — these should be tracked in live market.
    Returns newest scan first.

    Returns list of dicts with: symbol, entry, sl, t1, t2, scan_date, created_at, score
    """
    conn = _get_conn()
    try:
        cutoff = (date.today() - timedelta(days=14)).isoformat()
        rows = conn.execute(
            """
            SELECT DISTINCT symbol, haiku_score, haiku_verdict, haiku_pattern,
                   sonnet_entry, sonnet_sl, sonnet_t1, sonnet_t2, scan_date,
                   sonnet_result, haiku_result, created_at
            FROM scan_history
            WHERE haiku_verdict NOT IN ('SKIP', 'REJECT', 'NONE')
              AND scan_date >= ?
            ORDER BY created_at DESC, id DESC
            """,
            (cutoff,),
        ).fetchall()

        watchlist = []
        seen = set()
        for row in rows:
            sym = row["symbol"]
            if sym in seen:
                continue
            seen.add(sym)

            entry_val = row["sonnet_entry"]
            sl_val = row["sonnet_sl"]
            t1_val = row["sonnet_t1"]
            t2_val = row["sonnet_t2"]

            # Try parsing from sonnet_result or haiku_result if columns are empty
            raw_res = row["sonnet_result"] or row["haiku_result"]
            if (entry_val is None or sl_val is None) and raw_res:
                try:
                    s_data = json.loads(raw_res) if isinstance(raw_res, str) else raw_res
                    if isinstance(s_data, dict):
                        ts = s_data.get("trade_setup", {})
                        entry_val = entry_val or ts.get("entry") or s_data.get("entry") or s_data.get("close")
                        sl_val = sl_val or ts.get("sl") or s_data.get("sl") or s_data.get("sl_anchor")
                        t1_val = t1_val or ts.get("t1") or s_data.get("t1")
                        t2_val = t2_val or ts.get("t2") or s_data.get("t2")
                except Exception:
                    pass

            watchlist.append({
                "symbol": sym,
                "entry": entry_val,
                "sl": sl_val,
                "t1": t1_val,
                "t2": t2_val,
                "score": row["haiku_score"],
                "verdict": row["haiku_verdict"],
                "pattern": row["haiku_pattern"],
                "scan_date": row["scan_date"],
                "created_at": row["created_at"],
                "sonnet_result": row["sonnet_result"],
                "days_ago": (date.today() - date.fromisoformat(row["scan_date"])).days,
            })

        return watchlist
    finally:
        conn.close()


def get_scan_stats() -> dict[str, Any]:
    """Get summary stats for display."""
    conn = _get_conn()
    try:
        cutoff = (date.today() - timedelta(days=7)).isoformat()
        row = conn.execute(
            """
            SELECT
                COUNT(*) as total_scans,
                COUNT(DISTINCT symbol) as unique_stocks,
                SUM(CASE WHEN haiku_verdict = 'TAKE TRADE' THEN 1 ELSE 0 END) as take_trade,
                SUM(CASE WHEN haiku_verdict = 'WAIT' THEN 1 ELSE 0 END) as wait,
                SUM(CASE WHEN haiku_verdict = 'SKIP' THEN 1 ELSE 0 END) as skip,
                SUM(CASE WHEN sonnet_result IS NOT NULL THEN 1 ELSE 0 END) as sonnet_analysed
            FROM scan_history
            WHERE scan_date >= ?
            """,
            (cutoff,),
        ).fetchone()
        return dict(row) if row else {}
    finally:
        conn.close()
