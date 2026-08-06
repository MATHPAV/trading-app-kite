"""
Journal Tab — Log trades + inline close with auto P&L.
"""

import streamlit as st
import pandas as pd
from datetime import date, datetime


def render_journal():
    """Journal: open trades with close button, closed trades, log new."""
    st.header("📔 Trade Journal")

    # ─── OPEN TRADES (with inline close) ───
    st.subheader("📂 Open Trades")

    try:
        from journal.journal_db import get_open_trades, update_outcome, get_closed_trades

        open_trades = get_open_trades()
        if open_trades:
            for trade in open_trades:
                sym = trade["symbol"]
                entry = trade["entry_price"]
                qty = trade["quantity"]
                sl = trade["sl"]
                t1 = trade["t1"]

                with st.container():
                    c1, c2, c3, c4, c5, c6 = st.columns([2, 2, 2, 1, 1, 1])
                    c1.markdown(f"**{sym}** | Entry ₹{entry:,.0f} | Qty {qty}")
                    c2.markdown(f"SL ₹{sl:,.0f} | T1 ₹{t1:,.0f}")
                    c3.markdown(f"Date: {trade['entry_date']}")

                    if c4.button("✏️ Edit", key=f"j_edit_{trade['id']}"):
                        st.session_state[f"j_editing_{trade['id']}"] = True

                    if c5.button("½ Partial", key=f"j_partial_btn_{trade['id']}"):
                        st.session_state[f"j_partial_show_{trade['id']}"] = True

                    if c6.button("✖ Close", key=f"j_close_{trade['id']}"):
                        st.session_state[f"j_closing_{trade['id']}"] = True

                    # ─── PARTIAL CLOSE FORM ───
                    if st.session_state.get(f"j_partial_show_{trade['id']}"):
                        with st.container():
                            pc1, pc2, pc3, pc4 = st.columns(4)
                            with pc1:
                                partial_qty = st.number_input(
                                    "Qty to sell", value=qty // 2, min_value=1, max_value=qty - 1,
                                    key=f"j_pq_{trade['id']}"
                                )
                            with pc2:
                                partial_price = st.number_input(
                                    "Exit Price", value=float(t1), key=f"j_pp_{trade['id']}"
                                )
                            with pc3:
                                partial_outcome = st.selectbox(
                                    "Outcome", ["T1_HIT", "T2_HIT", "PARTIAL_EXIT"],
                                    key=f"j_po_{trade['id']}"
                                )
                            with pc4:
                                new_sl = st.number_input(
                                    "New SL (remaining)", value=float(entry),
                                    key=f"j_psl_{trade['id']}",
                                    help="Trail SL to entry or T1"
                                )

                            pb1, pb2 = st.columns(2)
                            with pb1:
                                if st.button("💾 Confirm Partial", key=f"j_pconfirm_{trade['id']}"):
                                    if partial_price > 0:
                                        from journal.journal_db import partial_close
                                        partial_close(
                                            trade['id'], partial_qty, partial_price,
                                            partial_outcome,
                                            datetime.now().strftime("%Y-%m-%d"),
                                            new_sl,
                                        )
                                        st.session_state.pop(f"j_partial_{trade['id']}", None)
                                        pnl = (partial_price - entry) * partial_qty
                                        st.success(f"✅ {sym}: sold {partial_qty} @ ₹{partial_price:,.0f} | P&L ₹{pnl:+,.0f} | Remaining {qty - partial_qty} with SL ₹{new_sl:,.0f}")
                                        st.rerun()
                                    else:
                                        st.error("Enter exit price")
                            with pb2:
                                if st.button("Cancel", key=f"j_pcancel_{trade['id']}"):
                                    st.session_state.pop(f"j_partial_{trade['id']}", None)
                                    st.rerun()

                    # ─── EDIT FORM ───
                    if st.session_state.get(f"j_editing_{trade['id']}"):
                        with st.container():
                            ec1, ec2, ec3 = st.columns(3)
                            with ec1:
                                new_entry = st.number_input(
                                    "Entry Price", value=float(entry), key=f"j_edit_ep_{trade['id']}"
                                )
                                new_sl = st.number_input(
                                    "Stop Loss", value=float(sl), key=f"j_edit_sl_{trade['id']}"
                                )
                            with ec2:
                                new_t1 = st.number_input(
                                    "Target 1", value=float(t1), key=f"j_edit_t1_{trade['id']}"
                                )
                                new_t2 = st.number_input(
                                    "Target 2", value=float(trade.get("t2") or 0), key=f"j_edit_t2_{trade['id']}"
                                )
                            with ec3:
                                new_qty = st.number_input(
                                    "Quantity", value=int(qty), min_value=1, key=f"j_edit_qty_{trade['id']}"
                                )
                                new_pattern = st.text_input(
                                    "Pattern", value=trade.get("pattern", ""), key=f"j_edit_pat_{trade['id']}"
                                )

                            btn_col1, btn_col2 = st.columns(2)
                            with btn_col1:
                                if st.button("💾 Save", key=f"j_save_{trade['id']}"):
                                    from journal.journal_db import update_trade
                                    updates = {
                                        "entry_price": new_entry,
                                        "sl": new_sl,
                                        "t1": new_t1,
                                        "t2": new_t2 if new_t2 > 0 else None,
                                        "quantity": new_qty,
                                        "pattern": new_pattern,
                                    }
                                    update_trade(trade["id"], updates)
                                    st.session_state.pop(f"j_editing_{trade['id']}", None)
                                    st.success(f"✅ {sym} updated")
                                    st.rerun()
                            with btn_col2:
                                if st.button("Cancel", key=f"j_cancel_{trade['id']}"):
                                    st.session_state.pop(f"j_editing_{trade['id']}", None)
                                    st.rerun()

                    if st.session_state.get(f"j_closing_{trade['id']}"):
                        col_a, col_b, col_c = st.columns(3)
                        with col_a:
                            exit_price = st.number_input(
                                "Exit Price", value=0.0, key=f"j_ep_{trade['id']}"
                            )
                        with col_b:
                            outcome = st.selectbox(
                                "Outcome",
                                ["SL_HIT", "T1_HIT", "T2_HIT", "MANUAL_EXIT"],
                                key=f"j_oc_{trade['id']}",
                            )
                        with col_c:
                            if st.button("Confirm", key=f"j_confirm_{trade['id']}"):
                                if exit_price > 0:
                                    pnl = (exit_price - entry) * qty
                                    update_outcome(
                                        trade["id"], outcome, exit_price,
                                        datetime.now().strftime("%Y-%m-%d"),
                                    )
                                    st.session_state.pop(f"j_closing_{trade['id']}", None)
                                    st.success(f"✅ {sym} closed: P&L ₹{pnl:+,.0f}")
                                    st.rerun()
                                else:
                                    st.error("Enter exit price")

                    st.divider()
        else:
            st.info("No open trades.")

    except Exception as exc:
        st.warning(f"Could not load trades: {exc}")

    # ─── CLOSED TRADES (Option B cards) ───
    st.divider()
    st.subheader("📊 Closed Trades")

    try:
        closed = get_closed_trades()
        if closed:
            total_pnl = sum((t.get("pnl") or 0) for t in closed)
            wins = sum(1 for t in closed if (t.get("pnl") or 0) > 0)
            pnl_color = "#4caf50" if total_pnl >= 0 else "#f44336"

            c1, c2, c3 = st.columns(3)
            c1.metric("Total P&L", f"₹{total_pnl:+,.0f}")
            c2.metric("Win Rate", f"{wins}/{len(closed)} ({wins/len(closed)*100:.0f}%)")
            c3.metric("Trades Closed", len(closed))

            for t in closed:
                pnl = t.get("pnl") or 0
                color = "#4caf50" if pnl >= 0 else "#f44336"
                emoji = "✅" if pnl > 0 else "❌"
                outcome = t.get("outcome", "—")
                pattern = t.get("pattern", "—")

                col_card, col_del = st.columns([10, 1])
                with col_card:
                    st.markdown(
                        f"<div style='background:#262626;border:1px solid #333;border-left:4px solid {color};"
                        f"border-radius:6px;padding:0.7rem 1rem;margin-bottom:0.4rem;'>"
                        f"<div style='display:flex;justify-content:space-between;align-items:center;'>"
                        f"<span style='font-weight:bold;color:#fff;'>{emoji} {t['symbol']}</span>"
                        f"<span style='color:{color};font-weight:bold;'>₹{pnl:+,.0f}</span>"
                        f"</div>"
                        f"<div style='color:#9e9e9e;font-size:0.8rem;margin-top:0.2rem;'>"
                        f"Entry ₹{t['entry_price']:,.0f} → Exit ₹{t.get('exit_price', 0):,.0f} │ "
                        f"{outcome} │ {pattern}"
                        f"</div>"
                        f"</div>",
                        unsafe_allow_html=True,
                    )
                with col_del:
                    if st.button("🗑️", key=f"del_closed_{t['id']}"):
                        from journal.journal_db import delete_trade
                        delete_trade(t["id"])
                        st.rerun()
        else:
            st.info("No closed trades yet.")
    except Exception:
        pass

    # ─── LOG NEW TRADE ───
    st.divider()
    with st.expander("➕ Log New Trade", expanded=False):
        # Pre-fill from Take Trade tab if available
        prefill = st.session_state.get("prefill_journal", {})

        with st.form("log_trade"):
            c1, c2, c3 = st.columns(3)
            with c1:
                symbol = st.text_input("Symbol", value=prefill.get("symbol", ""))
                entry_price = st.number_input("Entry Price", value=float(prefill.get("entry_price") or 0))
                sl_val = st.number_input("Stop Loss", value=float(prefill.get("sl") or 0))
            with c2:
                t1_val = st.number_input("Target 1", value=float(prefill.get("t1") or 0))
                t2_val = st.number_input("Target 2", value=float(prefill.get("t2") or 0))
                quantity = st.number_input("Quantity", value=1, min_value=1)
            with c3:
                pattern = st.text_input("Pattern", value=prefill.get("pattern", ""))
                entry_date = st.date_input("Entry Date", value=date.today())
                sector = st.selectbox("Sector", ["IT", "Energy", "Banking", "Pharma", "Auto", "FMCG", "Other"])

            submitted = st.form_submit_button("📝 Log Trade", type="primary")
            if submitted:
                if not symbol or entry_price <= 0 or sl_val <= 0 or t1_val <= 0:
                    st.error("Fill Symbol, Entry, SL, T1")
                else:
                    from journal.journal_db import log_trade
                    trade_data = {
                        "symbol": symbol.upper(),
                        "entry_date": entry_date.isoformat(),
                        "entry_price": entry_price,
                        "sl": sl_val,
                        "t1": t1_val,
                        "t2": t2_val if t2_val > 0 else None,
                        "quantity": quantity,
                        "pattern": pattern,
                        "sector": sector,
                    }
                    tid = log_trade(trade_data)
                    st.success(f"✅ Trade logged: {symbol} (ID: {tid})")
                    st.session_state.pop("prefill_journal", None)
                    st.rerun()
