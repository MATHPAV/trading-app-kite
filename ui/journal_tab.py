"""
Journal Tab — log and track all trades.
"""

import streamlit as st
import pandas as pd
from datetime import date


def render_journal():
    """Render the journal tab with trade logging and tracking."""
    st.header("📔 Trade Journal")

    # ---------------------------------------------------------------------------
    # Log New Trade
    # ---------------------------------------------------------------------------

    with st.expander("➕ Log New Trade", expanded=False):
        with st.form("log_trade_form"):
            col1, col2, col3 = st.columns(3)

            with col1:
                symbol = st.text_input("Symbol", placeholder="RELIANCE")
                entry_date = st.date_input("Entry Date", value=date.today())
                entry_price = st.number_input("Entry Price (₹)", min_value=0.0, step=0.5)
                sl = st.number_input("Stop Loss (₹)", min_value=0.0, step=0.5)

            with col2:
                t1 = st.number_input("Target 1 (₹)", min_value=0.0, step=0.5)
                t2 = st.number_input("Target 2 (₹, optional)", min_value=0.0, step=0.5)
                quantity = st.number_input("Quantity", min_value=1, step=1, value=1)
                pattern = st.selectbox("Pattern", [
                    "Ascending Triangle", "Flag", "Pennant", "Breakout",
                    "Head & Shoulders", "Double Bottom", "Cup & Handle",
                    "Rising Wedge", "Falling Wedge", "Other",
                ])

            with col3:
                sector = st.selectbox("Sector", [
                    "IT", "Energy", "Banking", "Pharma", "Auto",
                    "FMCG", "Metals", "Infra", "Telecom", "Other",
                ])
                market_condition = st.selectbox("Market Condition", [
                    "Bullish", "Bearish", "Flat",
                ])
                timeframe = st.selectbox("Timeframe", [
                    "1-2 days", "1 week", "2-4 weeks", "1-3 months",
                ])
                notes = st.text_area("Notes", placeholder="Optional trade notes...")

            submitted = st.form_submit_button("📝 Log Trade", type="primary")

            if submitted:
                if not symbol or entry_price <= 0 or sl <= 0 or t1 <= 0 or quantity <= 0:
                    st.error("Please fill all required fields (Symbol, Entry, SL, T1, Quantity).")
                else:
                    try:
                        from journal.journal_db import log_trade

                        trade = {
                            "symbol": symbol.upper(),
                            "entry_date": entry_date.isoformat(),
                            "entry_price": entry_price,
                            "sl": sl,
                            "t1": t1,
                            "t2": t2 if t2 > 0 else None,
                            "quantity": quantity,
                            "pattern": pattern,
                            "sector": sector,
                            "market_condition": market_condition,
                            "timeframe": timeframe,
                            "notes": notes if notes else None,
                        }
                        trade_id = log_trade(trade)
                        st.success(f"✅ Trade logged! ID: {trade_id}")
                    except Exception as exc:
                        st.error(f"Failed to log trade: {exc}")

    # ---------------------------------------------------------------------------
    # Open Trades
    # ---------------------------------------------------------------------------

    st.divider()
    st.subheader("📂 Open Trades")

    try:
        from journal.journal_db import get_open_trades

        open_trades = get_open_trades()
        if open_trades:
            rows = []
            for t in open_trades:
                rows.append({
                    "ID": t["id"],
                    "Symbol": t["symbol"],
                    "Entry": f"₹{t['entry_price']:.0f}",
                    "Entry Date": t["entry_date"],
                    "SL": f"₹{t['sl']:.0f}",
                    "T1": f"₹{t['t1']:.0f}",
                    "Pattern": t.get("pattern", "—"),
                    "Qty": t["quantity"],
                })
            st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
        else:
            st.info("No open trades.")
    except Exception as exc:
        st.warning(f"Could not load open trades: {exc}")

    # ---------------------------------------------------------------------------
    # Closed Trades + Win Rates
    # ---------------------------------------------------------------------------

    st.divider()
    st.subheader("📊 Closed Trades & Analytics")

    try:
        from journal.journal_db import get_closed_trades, get_win_rates

        closed = get_closed_trades()
        if closed:
            rows = []
            for t in closed:
                pnl = t.get("pnl", 0) or 0
                rows.append({
                    "Symbol": t["symbol"],
                    "Entry": f"₹{t['entry_price']:.0f}",
                    "Exit": f"₹{t.get('exit_price', 0):.0f}",
                    "Outcome": t.get("outcome", "—"),
                    "P&L": f"₹{pnl:+,.0f}",
                    "Pattern": t.get("pattern", "—"),
                })
            st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

            # Win rates
            rates = get_win_rates()
            if rates:
                st.divider()
                col1, col2, col3 = st.columns(3)
                col1.metric("Overall Win Rate", f"{rates['overall_win_rate']}%")
                col2.metric("Total Trades", rates["total_trades"])
                col3.metric("Total Wins", rates["total_wins"])
        else:
            st.info("No closed trades yet.")
    except Exception as exc:
        st.warning(f"Could not load closed trades: {exc}")
