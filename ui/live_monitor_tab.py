"""
Live Monitor Tab — real-time tracking of open positions during market hours.
"""

import streamlit as st
from datetime import datetime, time as dt_time


def render_live_monitor():
    """Render the live market monitor tab."""
    st.header("📊 Live Market Monitor")

    # Check market hours
    current_time = datetime.now().time()
    market_open = dt_time(9, 15)
    market_close = dt_time(15, 30)
    market_hours = market_open <= current_time <= market_close

    if not market_hours:
        st.warning("⏰ Market closed. Monitoring available: 9:15 AM – 3:30 PM")
        st.caption(f"Current time: {datetime.now().strftime('%H:%M:%S')}")

    # -----------------------------------------------------------------
    # Monitoring controls
    # -----------------------------------------------------------------

    col1, col2, col3 = st.columns([1, 1, 2])

    with col1:
        if st.button("▶️ Start Monitor", type="primary", disabled=not market_hours):
            st.session_state.monitoring = True
            st.success("Monitor started")

    with col2:
        if st.button("⏹️ Stop Monitor", disabled=not st.session_state.get("monitoring", False)):
            st.session_state.monitoring = False
            st.info("Monitor stopped")

    with col3:
        is_monitoring = st.session_state.get("monitoring", False)
        status = "🟢 Connected" if is_monitoring else "⚪ Stopped"
        st.markdown(f"**Status:** {status}")

    st.divider()

    # -----------------------------------------------------------------
    # Open Positions
    # -----------------------------------------------------------------

    handler = None
    kite_authed = False
    try:
        from data.kite_handler import KiteHandler
        handler = KiteHandler()
        kite_authed = handler.is_authenticated()
    except Exception:
        kite_authed = False

    if not kite_authed:
        st.warning("⚠️ **Kite Access Token Expired:** Live market streaming is currently paused. Please refresh your session in the **🔑 Session** tab.")

    try:
        from journal.journal_db import get_open_trades
        open_trades = get_open_trades()
    except Exception:
        open_trades = []

    # Also get Sonnet watchlist (stocks analysed in last 7 days)
    sonnet_watchlist = []
    try:
        from scanner.scan_history import get_sonnet_watchlist
        sonnet_watchlist = get_sonnet_watchlist()
        # Exclude stocks already in journal
        journal_symbols = {t["symbol"] for t in open_trades}
        sonnet_watchlist = [s for s in sonnet_watchlist if s["symbol"] not in journal_symbols]
    except Exception:
        pass

    if open_trades:
        st.subheader(f"📍 Open Positions ({len(open_trades)})")

        for trade in open_trades:
            symbol = trade["symbol"]
            entry = trade["entry_price"]
            sl = trade["sl"]
            t1 = trade["t1"]
            t2 = trade.get("t2", "—")
            qty = trade["quantity"]

            # Try to get live price
            live_price = entry  # fallback
            try:
                if kite_authed:
                    quote = handler.get_quote(symbol)
                    live_price = quote["ltp"]
            except Exception:
                pass

            pnl = (live_price - entry) * qty
            pnl_pct = ((live_price - entry) / entry) * 100

            # Status icon
            sl_distance_pct = ((live_price - sl) / sl) * 100
            if live_price <= sl:
                status_icon = "🚨"
                status_text = "SL HIT"
            elif sl_distance_pct < 2:
                status_icon = "🟡"
                status_text = "Approaching SL"
            elif pnl >= 0:
                status_icon = "🟢"
                status_text = "In Profit"
            else:
                status_icon = "🔴"
                status_text = "In Loss"

            with st.container():
                st.markdown(f"### {status_icon} {symbol}")

                col_a, col_b, col_c, col_d = st.columns(4)
                col_a.metric("Entry", f"₹{entry:,.0f}")
                col_b.metric("SL", f"₹{sl:,.0f}")
                col_c.metric("T1", f"₹{t1:,.0f}")
                col_d.metric("T2", f"₹{t2}" if t2 != "—" else "—")

                col_x, col_y, col_z = st.columns(3)
                col_x.metric("CMP", f"₹{live_price:,.2f}")
                pnl_color = "normal" if pnl >= 0 else "inverse"
                col_y.metric("P&L", f"₹{pnl:+,.0f}", f"{pnl_pct:+.1f}%", delta_color=pnl_color)
                col_z.markdown(f"**Status:** {status_text}")

                # Close trade button
                if st.button(f"✖️ Close Trade", key=f"close_{trade['id']}"):
                    st.session_state[f"closing_{trade['id']}"] = True

                # Close trade form
                if st.session_state.get(f"closing_{trade['id']}", False):
                    with st.form(f"close_form_{trade['id']}"):
                        outcome = st.selectbox(
                            "Outcome",
                            ["SL_HIT", "T1_HIT", "T2_HIT", "MANUAL_EXIT"],
                            key=f"outcome_{trade['id']}",
                        )
                        exit_price = st.number_input(
                            "Exit Price",
                            value=float(live_price),
                            key=f"exit_price_{trade['id']}",
                        )
                        if st.form_submit_button("Confirm Close"):
                            try:
                                from journal.journal_db import update_outcome
                                success = update_outcome(
                                    trade["id"], outcome, exit_price,
                                    datetime.now().strftime("%Y-%m-%d"),
                                )
                                if success:
                                    st.success(f"✅ {symbol} closed: {outcome}")
                                    st.session_state.pop(f"closing_{trade['id']}", None)
                                    st.rerun()
                            except Exception as exc:
                                st.error(f"Failed: {exc}")

                st.divider()
    else:
        st.info("No open positions. Log a trade in the Journal tab to start monitoring.")

    # -----------------------------------------------------------------
    # Sonnet Watchlist (auto-tracked from scans)
    # -----------------------------------------------------------------

    if sonnet_watchlist:
        st.divider()
        st.subheader(f"🎯 Sonnet Watchlist ({len(sonnet_watchlist)} stocks)")
        st.caption("Auto-tracked from scans — watching for entry levels")

        for item in sonnet_watchlist:
            symbol = item["symbol"]
            entry = item.get("entry", 0)
            sl = item.get("sl", 0)
            t1 = item.get("t1", 0)
            score = item.get("score", 0)
            days_ago = item.get("days_ago", 0)
            verdict = item.get("verdict", "")

            # Try live price
            live_price = entry
            if kite_authed:
                try:
                    q = handler.get_quote(symbol)
                    live_price = q["ltp"]
                except Exception:
                    pass

            # Distance from entry
            if entry and live_price:
                distance_pct = ((live_price - entry) / entry) * 100
                distance_str = f"{distance_pct:+.1f}% from entry"
            else:
                distance_str = "—"

            with st.container():
                c1, c2, c3 = st.columns([2, 1, 1])
                with c1:
                    v_icon = "✅" if verdict == "TAKE TRADE" else "⏳"
                    st.markdown(f"**{v_icon} {symbol}** — Score: {score}/10")
                    st.caption(f"Scanned {days_ago}d ago | {distance_str}")
                with c2:
                    st.caption(f"Entry: ₹{entry:,.0f}" if entry else "—")
                    st.caption(f"SL: ₹{sl:,.0f}" if sl else "—")
                with c3:
                    st.caption(f"T1: ₹{t1:,.0f}" if t1 else "—")
                    if st.button("📝 Log", key=f"mon_log_{symbol}"):
                        st.session_state.prefill_journal = {
                            "symbol": symbol,
                            "entry_price": entry,
                            "sl": sl,
                            "t1": t1,
                            "t2": item.get("t2"),
                            "pattern": item.get("pattern", ""),
                        }
                        st.success(f"Switch to Journal tab to log {symbol}")

                st.divider()

    # -----------------------------------------------------------------
    # Recent Alerts
    # -----------------------------------------------------------------

    st.subheader("📢 Recent Alerts")

    alerts = st.session_state.get("recent_alerts", [])
    if alerts:
        for alert in alerts[-10:]:
            st.markdown(
                f"`{alert.get('time', '')}` {alert.get('icon', '')} "
                f"**{alert.get('type', '')}** — {alert.get('symbol', '')} | "
                f"{alert.get('message', '')}"
            )
    else:
        st.info("No alerts yet. Alerts will appear here when the monitor detects SL/target hits.")

    # Auto-refresh hint
    if st.session_state.get("monitoring"):
        st.caption("💡 Use `st.rerun()` or Streamlit's auto-refresh for live updates.")
