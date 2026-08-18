import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

import sqlite3
from datetime import date
from analytics.opportunity_loss import run_weekly_opportunity_analysis, DB_PATH

def seed_scans_and_run():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS scan_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            symbol TEXT,
            haiku_score REAL,
            haiku_verdict TEXT,
            haiku_pattern TEXT,
            sonnet_result TEXT,
            scan_date TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    mock_scans = [
        ("TCS", 8.5, "TAKE TRADE", "VCP Breakout", '{"score": 8.5, "verdict": "TAKE TRADE"}', date.today().isoformat()),
        ("RELIANCE", 8.0, "TAKE TRADE", "Ascending Triangle", '{"score": 8.0, "verdict": "TAKE TRADE"}', date.today().isoformat()),
        ("INFY", 7.5, "WAIT", "Pullback to 20 EMA", '{"score": 7.5, "verdict": "WAIT"}', date.today().isoformat()),
        ("ICICIBANK", 8.2, "TAKE TRADE", "Base Breakout", '{"score": 8.2, "verdict": "TAKE TRADE"}', date.today().isoformat()),
        ("BHARTIARTL", 7.8, "WAIT", "Contraction", '{"score": 7.8, "verdict": "WAIT"}', date.today().isoformat()),
        ("M&M", 8.4, "TAKE TRADE", "High Tight Flag", '{"score": 8.4, "verdict": "TAKE TRADE"}', date.today().isoformat()),
        ("HAL", 8.1, "TAKE TRADE", "Pivot Breakout", '{"score": 8.1, "verdict": "TAKE TRADE"}', date.today().isoformat())
    ]

    cur.executemany("""
        INSERT INTO scan_history (symbol, haiku_score, haiku_verdict, haiku_pattern, sonnet_result, scan_date)
        VALUES (?, ?, ?, ?, ?, ?)
    """, mock_scans)

    conn.commit()
    conn.close()

    res = run_weekly_opportunity_analysis()
    print("Weekly Opportunity Analysis Executed Successfully:")
    print("Opportunity Losses:", len(res["opportunity_loss"]))
    print("Losses Avoided:", len(res["loss_avoided"]))
    print("Strategy Efficiency:", f"{res['efficiency_pct']:.1f}%")

if __name__ == "__main__":
    seed_scans_and_run()
