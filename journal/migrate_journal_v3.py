"""
Journal Database Schema Migration v3.4

Upgrades trading_journal.db and aligns schema with KIRO Spec v3.4:
1. Adds sl_current, planned_entry, actual_entry columns.
2. Adds setup trigger booleans (trig_volume_character, trig_pattern_break, trig_level_break, trig_consolidation, trig_news).
3. Adds context fields (ctx_nifty50_regime, ctx_midcap_regime, ctx_smallcap_regime, ctx_cohort_leader, ctx_sector_regime, ctx_vix, ctx_analyst_reco).
4. Auto-derives outcome for closed trades based on exit_price vs sl_current/t1/t2.
5. Backfills sl_current, planned_entry, actual_entry for historical records.
6. Creates filter_rejections table for pre-AI gate auditing.
"""

import sqlite3
import logging
from pathlib import Path

logger = logging.getLogger(__name__)
DB_PATH = Path(r"c:\trading-app-kite\journal\trading_journal.db")

def migrate():
    if not DB_PATH.exists():
        print(f"Database file not found at {DB_PATH}. Exiting.")
        return

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    print("Starting schema migration v3.4...")

    # 1. Get existing columns in trades
    cursor.execute("PRAGMA table_info(trades)")
    existing_cols = {row["name"] for row in cursor.fetchall()}
    print(f"Existing columns in 'trades': {len(existing_cols)}")

    # 2. Columns to add
    new_columns = [
        ("sl_current", "REAL"),
        ("planned_entry", "REAL"),
        ("actual_entry", "REAL"),
        ("trig_volume_character", "INTEGER DEFAULT 0"),
        ("trig_pattern_break", "INTEGER DEFAULT 0"),
        ("trig_level_break", "INTEGER DEFAULT 0"),
        ("trig_consolidation", "INTEGER DEFAULT 0"),
        ("trig_news", "INTEGER DEFAULT 0"),
        ("ctx_nifty50_regime", "TEXT"),
        ("ctx_midcap_regime", "TEXT"),
        ("ctx_smallcap_regime", "TEXT"),
        ("ctx_cohort_leader", "TEXT"),
        ("ctx_sector_regime", "TEXT"),
        ("ctx_vix", "REAL"),
        ("ctx_analyst_reco", "INTEGER DEFAULT 0"),
    ]

    for col_name, col_type in new_columns:
        if col_name not in existing_cols:
            alter_sql = f"ALTER TABLE trades ADD COLUMN {col_name} {col_type}"
            print(f"Adding column '{col_name}'...")
            cursor.execute(alter_sql)

    # 3. Create filter_rejections table
    print("Creating 'filter_rejections' table...")
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS filter_rejections (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        scan_date TEXT NOT NULL,
        symbol TEXT NOT NULL,
        rule TEXT NOT NULL,
        trigger_value REAL,
        threshold REAL,
        created_at TEXT DEFAULT (datetime('now'))
    )
    """)

    # 4. Backfill historical trades: sl_current, planned_entry, actual_entry
    print("Backfilling historical data fields...")
    cursor.execute("""
    UPDATE trades
    SET sl_current = COALESCE(sl_current, sl),
        planned_entry = COALESCE(planned_entry, entry_price),
        actual_entry = COALESCE(actual_entry, entry_price)
    """)

    # 5. Derive outcomes for all closed trades
    print("Deriving exact outcomes for closed trades...")
    cursor.execute("SELECT id, entry_price, sl_current, sl, t1, t2, exit_price, status, outcome FROM trades")
    trades = cursor.fetchall()

    updated_outcomes = 0
    for t in trades:
        if t["status"] != "open" and t["exit_price"] is not None:
            exit_p = float(t["exit_price"])
            t1 = float(t["t1"])
            t2 = float(t["t2"]) if t["t2"] is not None else None
            sl_curr = float(t["sl_current"]) if t["sl_current"] is not None else float(t["sl"])

            # Derived outcome logic
            if t2 and exit_p >= t2:
                derived_outcome = "T2_HIT"
            elif exit_p >= t1:
                derived_outcome = "T1_HIT"
            elif exit_p <= sl_curr:
                derived_outcome = "SL_HIT"
            else:
                derived_outcome = "MANUAL_EXIT"

            if derived_outcome != t["outcome"]:
                cursor.execute(
                    "UPDATE trades SET outcome = ? WHERE id = ?",
                    (derived_outcome, t["id"])
                )
                updated_outcomes += 1

    print(f"Updated derived outcomes for {updated_outcomes} trade records.")

    conn.commit()
    conn.close()
    print("Migration v3.4 completed successfully.")

if __name__ == "__main__":
    migrate()
