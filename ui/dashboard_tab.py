"""
Dashboard Tab — Portfolio performance overview.
"""

import streamlit as st
from datetime import datetime, date
from collections import defaultdict


def render_dashboard():
    """Portfolio dashboard with KPIs and monthly tracker."""
    st.header("📊 Dashboard")

    try:
        from journal.journal_db import get_open_trades, get_closed_trades, get_all_trades
        open_trades = get_open_trades()
        closed_trades = get_closed_trades()
        all_trades = get_all_trades()
    except Exception:
        open_trades, closed_trades, all_trades = [], [], []

    # ─── KPI METRICS ───
    total_invested = sum(t["entry_price"] * t["quantity"] for t in open_trades)
    total_pnl = sum((t.get("pnl") or 0) for t in closed_trades)
    roi = (total_pnl / total_invested * 100) if total_invested > 0 else 0

    # Emoji
    if total_pnl > 0:
        pnl_emoji = "🟢"
        pnl_label = "Profit"
    elif total_pnl < 0:
        pnl_emoji = "🔴"
        pnl_label = "Loss"
    else:
        pnl_emoji = "⚪"
        pnl_label = "Neutral"

    st.markdown(f"### {pnl_emoji} Overall: {pnl_label}")

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("💰 Invested (Open)", f"₹{total_invested:,.0f}")
    c2.metric("📈 Total P&L (Closed)", f"₹{total_pnl:+,.0f}")
    c3.metric("📊 ROI", f"{roi:+.2f}%")
    c4.metric("📋 Total Trades", f"{len(all_trades)}")

    st.divider()

    # ─── TRADE STATS ───
    wins = [t for t in closed_trades if (t.get("pnl") or 0) > 0]
    losses = [t for t in closed_trades if (t.get("pnl") or 0) < 0]
    win_rate = (len(wins) / len(closed_trades) * 100) if closed_trades else 0

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("✅ Wins", len(wins))
    c2.metric("❌ Losses", len(losses))
    c3.metric("🎯 Win Rate", f"{win_rate:.0f}%")
    c4.metric("📂 Open", len(open_trades))

    st.divider()

    # ─── AVERAGE DAYS ───
    durations = []
    for t in closed_trades:
        entry_d = t.get("entry_date", "")
        exit_d = t.get("exit_date", "")
        if entry_d and exit_d:
            try:
                d1 = date.fromisoformat(entry_d)
                d2 = date.fromisoformat(exit_d)
                durations.append((d2 - d1).days)
            except (ValueError, TypeError):
                pass

    avg_days = sum(durations) / len(durations) if durations else 0

    win_durations = []
    loss_durations = []
    for t in closed_trades:
        entry_d = t.get("entry_date", "")
        exit_d = t.get("exit_date", "")
        pnl = t.get("pnl") or 0
        if entry_d and exit_d:
            try:
                days = (date.fromisoformat(exit_d) - date.fromisoformat(entry_d)).days
                if pnl > 0:
                    win_durations.append(days)
                elif pnl < 0:
                    loss_durations.append(days)
            except (ValueError, TypeError):
                pass

    avg_win_days = sum(win_durations) / len(win_durations) if win_durations else 0
    avg_loss_days = sum(loss_durations) / len(loss_durations) if loss_durations else 0

    st.markdown("### ⏱️ Average Holding Period")
    c1, c2, c3 = st.columns(3)
    c1.metric("Overall", f"{avg_days:.1f} days")
    c2.metric("Winning Trades", f"{avg_win_days:.1f} days")
    c3.metric("Losing Trades", f"{avg_loss_days:.1f} days")

    st.divider()

    # ─── MONTH ON MONTH P&L ───
    st.markdown("### 📅 Monthly P&L Tracker")

    monthly_pnl = defaultdict(float)
    monthly_count = defaultdict(int)

    for t in closed_trades:
        exit_d = t.get("exit_date", "")
        pnl = t.get("pnl") or 0
        if exit_d:
            try:
                month_key = exit_d[:7]  # YYYY-MM
                monthly_pnl[month_key] += pnl
                monthly_count[month_key] += 1
            except (ValueError, TypeError):
                pass

    if monthly_pnl:
        for month in sorted(monthly_pnl.keys(), reverse=True):
            pnl = monthly_pnl[month]
            count = monthly_count[month]
            color = "#4caf50" if pnl >= 0 else "#f44336"
            emoji = "🟢" if pnl > 0 else "🔴" if pnl < 0 else "⚪"
            bar_width = min(abs(pnl) / 10000 * 100, 100)  # Scale bar

            st.markdown(
                f"<div style='background:#262626;border:1px solid #333;border-left:4px solid {color};"
                f"border-radius:6px;padding:0.6rem 1rem;margin-bottom:0.4rem;'>"
                f"<div style='display:flex;justify-content:space-between;'>"
                f"<span style='color:#fff;font-weight:bold;'>{emoji} {month}</span>"
                f"<span style='color:{color};font-weight:bold;'>₹{pnl:+,.0f}</span>"
                f"</div>"
                f"<div style='color:#9e9e9e;font-size:0.8rem;'>{count} trades</div>"
                f"<div style='width:100%;height:4px;background:#333;border-radius:2px;margin-top:0.3rem;'>"
                f"<div style='width:{bar_width}%;height:100%;background:{color};border-radius:2px;'></div>"
                f"</div>"
                f"</div>",
                unsafe_allow_html=True,
            )
    else:
        st.info("No closed trades yet. Monthly tracker will appear after you close trades.")
