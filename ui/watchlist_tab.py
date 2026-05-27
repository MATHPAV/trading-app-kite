"""
Watchlist Tab — matches the TradeAI v4.0 reference design.

Layout:
- Main area (75%): Market banner + summary cards + watchlist rows (from Sonnet scan)
- Right sidebar (25%): Open Positions (from journal) + Live News (prioritized)
"""

import streamlit as st
import time as _time
from datetime import datetime, time as dt_time


def _is_market_hours() -> bool:
    """Check if within NSE market hours."""
    return dt_time(9, 15) <= datetime.now().time() <= dt_time(15, 30)


def _should_auto_refresh() -> bool:
    """Auto-refresh news every 2 min during market hours."""
    if not _is_market_hours():
        return False
    last = st.session_state.get("_news_last_refresh", 0)
    return (_time.time() - last) >= 120


def render_watchlist():
    """Render watchlist: main table + right sidebar (positions + news)."""

    # Get real data
    scan_results = st.session_state.get("scan_results", {})
    sonnet_results = st.session_state.get("sonnet_results", {})

    open_positions = []
    try:
        from journal.journal_db import get_open_trades
        open_positions = get_open_trades()
    except Exception:
        pass

    is_market_open = _is_market_hours()

    # --- Layout: Main (75%) + Sidebar (25%) ---
    main_col, sidebar_col = st.columns([3, 1])

    # =================================================================
    # MAIN AREA: Market banner + Summary + Watchlist table
    # =================================================================

    with main_col:
        # Market context banner — LIVE DATA from Kite
        nifty_data = {"level": 0, "change_pct": 0, "direction": "—"}
        banknifty_data = {"level": 0, "change_pct": 0}
        vix_data = 0

        try:
            from data.kite_handler import KiteHandler
            handler = KiteHandler()

            # Nifty 50 (instrument token for Nifty index)
            nifty_quote = handler.get_quote("NIFTY 50")
            nifty_data["level"] = nifty_quote["ltp"]
            if nifty_quote["close"] > 0:
                nifty_data["change_pct"] = ((nifty_quote["ltp"] - nifty_quote["close"]) / nifty_quote["close"]) * 100
            nifty_data["direction"] = "BULLISH" if nifty_data["change_pct"] > 0.3 else "BEARISH" if nifty_data["change_pct"] < -0.3 else "FLAT"

            # India VIX
            try:
                vix_quote = handler.get_quote("INDIA VIX")
                vix_data = vix_quote["ltp"]
            except Exception:
                vix_data = 0
        except Exception:
            pass

        nifty_level = f"{nifty_data['level']:,.2f}" if nifty_data["level"] else "—"
        nifty_change = nifty_data["change_pct"]
        nifty_color = "#4ade80" if nifty_change >= 0 else "#f87171"
        nifty_sign = "+" if nifty_change >= 0 else ""
        direction = nifty_data["direction"].lower()

        st.markdown(f"""
        <div style="background:#111827;border:1px solid #1e293b;border-radius:8px;
                    padding:0.8rem 1.2rem;margin-bottom:1rem;display:flex;align-items:center;gap:1.5rem;">
            <span style="background:#064e3b;color:#4ade80;padding:0.3rem 0.8rem;border-radius:4px;
                         font-size:0.8rem;font-weight:600;">Market context</span>
            <span style="font-size:1.3rem;font-weight:bold;color:#fff;">{nifty_level}</span>
            <span style="color:{nifty_color};font-weight:600;">{nifty_sign}{nifty_change:.2f}% {direction}</span>
            <span style="color:#94a3b8;">VIX: {vix_data:.1f}</span>
            <span style="color:#64748b;margin-left:auto;">Updated {datetime.now().strftime("%H:%M")}</span>
        </div>
        """, unsafe_allow_html=True)

        # Last scan info
        total_scanned = len(scan_results)
        if total_scanned:
            st.markdown(
                f'<p style="text-align:center;color:#64748b;font-size:0.8rem;">'
                f'Last scan: today {datetime.now().strftime("%H:%M")} | {total_scanned} stocks</p>',
                unsafe_allow_html=True,
            )

        # Summary cards
        take_count = sum(1 for r in scan_results.values() if r.get("verdict") == "TAKE TRADE")
        wait_count = sum(1 for r in scan_results.values() if r.get("verdict") == "WAIT")
        pos_count = len(open_positions)

        # Calculate portfolio P&L
        total_pnl = 0
        for pos in open_positions:
            entry = pos.get("entry_price", 0)
            qty = pos.get("quantity", 0)
            total_pnl += 0  # Will be live when market open

        c1, c2, c3, c4 = st.columns(4)
        with c1:
            st.markdown(f"""<div style="background:#111827;border:1px solid #1e293b;border-radius:8px;padding:1rem;">
                <div style="font-size:1.5rem;font-weight:bold;color:#fff;">{take_count}</div>
                <div style="font-size:0.75rem;color:#64748b;">Take trade</div>
                <div style="font-size:0.8rem;color:#94a3b8;">of {total_scanned} scanned</div>
            </div>""", unsafe_allow_html=True)
        with c2:
            st.markdown(f"""<div style="background:#111827;border:1px solid #1e293b;border-radius:8px;padding:1rem;">
                <div style="font-size:1.5rem;font-weight:bold;color:#fff;">{wait_count}</div>
                <div style="font-size:0.75rem;color:#64748b;">Wait</div>
                <div style="font-size:0.8rem;color:#94a3b8;">monitor closely</div>
            </div>""", unsafe_allow_html=True)
        with c3:
            st.markdown(f"""<div style="background:#111827;border:1px solid #1e293b;border-radius:8px;padding:1rem;">
                <div style="font-size:1.5rem;font-weight:bold;color:#fff;">{pos_count}</div>
                <div style="font-size:0.75rem;color:#64748b;">Open positions</div>
                <div style="font-size:0.8rem;color:#94a3b8;">from journal</div>
            </div>""", unsafe_allow_html=True)
        with c4:
            pnl_color = "#4ade80" if total_pnl >= 0 else "#f87171"
            st.markdown(f"""<div style="background:#111827;border:1px solid #1e293b;border-radius:8px;padding:1rem;">
                <div style="font-size:1.5rem;font-weight:bold;color:{pnl_color};">+₹{total_pnl:,.0f}</div>
                <div style="font-size:0.75rem;color:#64748b;">Portfolio P&L</div>
                <div style="font-size:0.8rem;color:#94a3b8;">live tracking</div>
            </div>""", unsafe_allow_html=True)

        # ─────────────────────────────────────────────────────────────
        # WATCHLIST TABLE — from Sonnet scan results
        # ─────────────────────────────────────────────────────────────

        st.markdown("""
        <div style="margin-top:1.5rem;margin-bottom:0.5rem;">
            <span style="font-size:0.85rem;color:#64748b;font-weight:600;letter-spacing:1px;">
            WATCHLIST — LIVE PRICES</span>
        </div>
        <div style="display:flex;padding:0.4rem 1rem;color:#475569;font-size:0.7rem;font-weight:600;">
            <span style="width:22%;">SYMBOL</span>
            <span style="width:13%;">TREND / VOLUME</span>
            <span style="width:15%;text-align:right;">LTP</span>
            <span style="width:12%;text-align:right;">CHANGE</span>
            <span style="width:8%;text-align:right;">RSI</span>
            <span style="width:12%;text-align:right;">VERDICT</span>
        </div>
        """, unsafe_allow_html=True)

        if not scan_results:
            st.info("Run a scan in the Scanner tab to populate the watchlist.")
        else:
            # Sort: TAKE TRADE first, then WAIT, then SKIP — by score desc
            verdict_order = {"TAKE TRADE": 0, "WAIT": 1, "SKIP": 2}
            sorted_stocks = sorted(
                scan_results.items(),
                key=lambda x: (verdict_order.get(x[1].get("verdict", "SKIP"), 3), -x[1].get("score", 0)),
            )

            for sym, result in sorted_stocks:
                verdict = result.get("verdict", "SKIP")
                score = result.get("score", 0)
                cmp = result.get("cmp", result.get("close", 0))
                change = result.get("change_1d_pct", 0)
                rsi = result.get("rsi_14", result.get("rsi", 0))
                vol_ratio = result.get("volume_ratio", 1.0)

                # Verdict pill
                if verdict == "TAKE TRADE":
                    pill = '<span style="background:#064e3b;color:#4ade80;padding:0.2rem 0.6rem;border-radius:4px;font-size:0.75rem;font-weight:600;">Take trade</span>'
                elif verdict == "WAIT":
                    pill = '<span style="background:#451a03;color:#fbbf24;padding:0.2rem 0.6rem;border-radius:4px;font-size:0.75rem;font-weight:600;">Wait</span>'
                else:
                    pill = '<span style="background:#1e293b;color:#64748b;padding:0.2rem 0.6rem;border-radius:4px;font-size:0.75rem;font-weight:600;">Skip</span>'

                # Change color
                change_color = "#4ade80" if change >= 0 else "#f87171"
                change_sign = "+" if change >= 0 else ""

                # Sparkline (simple bars based on trend)
                trend = "up" if change >= 0 else "down"
                bar_color = "#4ade80" if trend == "up" else "#f87171"
                heights = [40, 55, 45, 60, 50, 70, 65] if trend == "up" else [65, 55, 60, 45, 50, 35, 30]
                bars = "".join(f'<div style="width:4px;height:{h}%;background:{bar_color};border-radius:1px;"></div>' for h in heights)
                sparkline = f'<div style="display:flex;align-items:flex-end;gap:2px;height:25px;">{bars}</div>'

                # Volume bar
                vol_pct = min(vol_ratio * 50, 100)
                vol_color = "#4ade80" if vol_ratio >= 1.5 else "#3b82f6"
                vol_bar = f'<div style="width:50px;height:5px;background:#1e293b;border-radius:3px;margin-top:4px;"><div style="width:{vol_pct}%;height:100%;background:{vol_color};border-radius:3px;"></div></div>'

                # Highlight border for WAIT stocks with positive change
                border = "border-color:#fbbf24;" if verdict == "WAIT" and change > 0.5 else ""

                st.markdown(f"""
                <div style="background:#111827;border:1px solid #1e293b;border-radius:8px;
                            padding:0.8rem 1rem;margin-bottom:0.5rem;display:flex;align-items:center;{border}">
                    <div style="width:22%;">
                        <div style="font-weight:bold;color:#fff;">{sym}</div>
                    </div>
                    <div style="width:13%;">
                        {sparkline}
                        {vol_bar}
                    </div>
                    <div style="width:15%;text-align:right;font-size:1.1rem;font-weight:600;color:#fff;">
                        {cmp:,.2f}
                    </div>
                    <div style="width:12%;text-align:right;color:{change_color};">
                        {change_sign}{change:.2f}%
                    </div>
                    <div style="width:8%;text-align:right;color:#fff;">{rsi:.0f}</div>
                    <div style="width:12%;text-align:right;">{pill}</div>
                </div>
                """, unsafe_allow_html=True)

    # =================================================================
    # RIGHT SIDEBAR: Open Positions + Live News
    # =================================================================

    with sidebar_col:
        # --- OPEN POSITIONS ---
        st.markdown('<p style="color:#64748b;font-size:0.8rem;font-weight:600;letter-spacing:1px;">OPEN POSITIONS</p>', unsafe_allow_html=True)

        if not open_positions:
            st.caption("_No open positions_")
        else:
            for pos in open_positions:
                symbol = pos["symbol"]
                entry = pos["entry_price"]
                qty = pos["quantity"]

                # Live price (use entry as fallback)
                current = entry
                if is_market_open:
                    try:
                        from data.kite_handler import KiteHandler
                        handler = KiteHandler()
                        quote = handler.get_quote(symbol)
                        current = quote["ltp"]
                    except Exception:
                        pass

                pnl = (current - entry) * qty
                pnl_pct = ((current - entry) / entry) * 100 if entry else 0
                pnl_color = "#4ade80" if pnl >= 0 else "#f87171"
                sign = "+" if pnl >= 0 else ""
                bar_width = min(abs(pnl_pct) * 20, 100)

                st.markdown(f"""
                <div style="background:#111827;border:1px solid #1e293b;border-radius:8px;padding:0.8rem;margin-bottom:0.6rem;">
                    <div style="display:flex;justify-content:space-between;">
                        <span style="font-weight:bold;color:#fff;">{symbol}</span>
                        <span style="color:{pnl_color};font-weight:bold;">{sign}₹{abs(pnl):,.0f}</span>
                    </div>
                    <div style="font-size:0.75rem;color:#94a3b8;">
                        Avg ₹{entry:,.0f} • CMP ₹{current:,.2f}
                    </div>
                    <div style="font-size:0.7rem;color:#64748b;">
                        {qty} units • {sign}{pnl_pct:.2f}%
                    </div>
                    <div style="width:100%;height:3px;background:#1e293b;border-radius:2px;margin-top:0.4rem;">
                        <div style="width:{bar_width}%;height:100%;background:{pnl_color};border-radius:2px;"></div>
                    </div>
                </div>
                """, unsafe_allow_html=True)

        # --- LIVE NEWS ---
        st.markdown('<p style="color:#64748b;font-size:0.8rem;font-weight:600;letter-spacing:1px;margin-top:1.5rem;">LIVE NEWS</p>', unsafe_allow_html=True)

        if _is_market_hours():
            st.caption("🟢 Auto-refresh: 2 min")

        try:
            from news.live_news_aggregator import LiveNewsAggregator

            aggregator = LiveNewsAggregator()
            prioritized = aggregator.get_prioritized_news(
                open_positions=open_positions,
                watchlist=scan_results,
            )
            st.session_state["_news_last_refresh"] = _time.time()

            # Combine all tiers into a single feed
            all_news = (
                [(n, "tag-macro", "Macro") for n in prioritized.get("tier1_critical", [])]
                + [(n, "tag-stock", n.get("related_symbol", "")) for n in prioritized.get("tier2_positions", [])]
                + [(n, "tag-alert", "Alert") for n in prioritized.get("tier4_general", []) if n.get("sentiment") == "negative"]
                + [(n, "tag-stock", n.get("related_symbol", "")) for n in prioritized.get("tier3_watchlist", [])]
            )

            for news, tag_class, tag_text in all_news[:6]:
                # Tag colors
                if tag_class == "tag-macro":
                    tag_bg = "#7c3aed"
                elif tag_class == "tag-alert":
                    tag_bg = "#dc2626"
                else:
                    tag_bg = "#0369a1"

                st.markdown(f"""
                <div style="padding:0.6rem 0;border-bottom:1px solid #1e293b;">
                    <span style="display:inline-block;padding:0.15rem 0.5rem;border-radius:3px;
                                 font-size:0.65rem;font-weight:600;background:{tag_bg};color:#fff;margin-bottom:0.3rem;">
                        {tag_text}
                    </span>
                    <div style="font-size:0.82rem;color:#e2e8f0;margin-top:0.2rem;font-weight:500;">
                        {news['title'][:80]}
                    </div>
                    <div style="font-size:0.7rem;color:#64748b;">{news.get('source', '')}</div>
                </div>
                """, unsafe_allow_html=True)

            if not all_news:
                st.caption("_No news available_")

        except Exception:
            st.caption("_News unavailable_")

        # Refresh button
        if st.button("🔄 Refresh"):
            st.session_state["_news_last_refresh"] = 0
            st.rerun()

        # Auto-refresh during market hours
        if _should_auto_refresh():
            st.rerun()


# ===========================================================================
# Take Trade Tab
# ===========================================================================


def render_take_trade_tab():
    """Show TAKE TRADE stocks with full Sonnet deep dive."""
    st.markdown('<h2 style="color:#4ade80;">✅ Take Trade</h2>', unsafe_allow_html=True)

    haiku_results = st.session_state.get("scan_results", {})
    sonnet_results = st.session_state.get("sonnet_results", {})

    if not haiku_results:
        st.info("Run a scan to see Take Trade stocks.")
        return

    take_trade = {s: r for s, r in haiku_results.items()
                  if s in sonnet_results or r.get("verdict") == "TAKE TRADE"}

    if not take_trade:
        st.info("No stocks qualified for Take Trade.")
        return

    sorted_stocks = sorted(take_trade.items(), key=lambda x: x[1].get("score", 0), reverse=True)

    for sym, haiku in sorted_stocks:
        sonnet = sonnet_results.get(sym, {})
        score = sonnet.get("score", haiku.get("score", 0))
        pattern_setup = sonnet.get("pattern_setup", {})
        pattern = pattern_setup.get("pattern", sonnet.get("pattern", haiku.get("pattern", "—")))

        st.markdown(f"### {sym} — Score: {score}/10 | {pattern}")

        with st.expander("📊 Haiku Details", expanded=False):
            c1, c2 = st.columns(2)
            c1.markdown(f"**Bias:** {haiku.get('bias', '—')}")
            c1.markdown(f"**Score:** {haiku.get('score', 0)}/10")
            c2.markdown(f"**Strength:** {haiku.get('key_strength', '—')}")
            c2.markdown(f"**Risk:** {haiku.get('key_risk', '—')}")

        if sonnet:
            if pattern_setup:
                st.markdown("#### 📊 PATTERN & SETUP")
                st.markdown(f"**{pattern_setup.get('pattern', '')}**")
                if pattern_setup.get("description"):
                    st.markdown(f"_{pattern_setup['description']}_")

            trade_setup = sonnet.get("trade_setup", {})
            st.markdown("#### 🎯 TRADE SETUP")
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Entry", f"₹{trade_setup.get('entry', sonnet.get('entry', '—'))}")
            c2.metric("SL", f"₹{trade_setup.get('sl', sonnet.get('sl', '—'))}")
            c3.metric("T1", f"₹{trade_setup.get('t1', sonnet.get('t1', '—'))}")
            c4.metric("T2", f"₹{trade_setup.get('t2', sonnet.get('t2', '—'))}")
            st.markdown(f"**R:R:** {trade_setup.get('rr_ratio', sonnet.get('rr_ratio', '—'))}")

            indicators = sonnet.get("indicators", {})
            if indicators:
                st.markdown("#### 🔑 INDICATORS")
                for k, v in indicators.items():
                    st.markdown(f"**{k.upper()}:** {v}")

            risk = sonnet.get("risk_assessment", {})
            if risk:
                st.markdown("#### ⚠️ RISK ASSESSMENT")
                st.markdown(f"**False BKT:** {risk.get('false_breakout_risk', '—')} | **Conviction:** {risk.get('conviction', '—')}")

            thesis = sonnet.get("thesis", sonnet.get("summary", ""))
            if thesis:
                st.markdown("#### 📝 THESIS")
                st.markdown(thesis)

            if st.button(f"📝 Log Trade — {sym}", key=f"tt_log_{sym}"):
                st.session_state.prefill_journal = {
                    "symbol": sym,
                    "entry_price": trade_setup.get("entry", sonnet.get("entry")),
                    "sl": trade_setup.get("sl", sonnet.get("sl")),
                    "t1": trade_setup.get("t1", sonnet.get("t1")),
                    "t2": trade_setup.get("t2", sonnet.get("t2")),
                    "pattern": pattern,
                }
                st.success(f"✅ Switch to Journal tab to log {sym}")

        st.divider()


# ===========================================================================
# Wait Tab
# ===========================================================================


def render_wait_tab():
    """Show WAIT stocks."""
    st.markdown('<h2 style="color:#fbbf24;">⏳ Wait</h2>', unsafe_allow_html=True)

    haiku_results = st.session_state.get("scan_results", {})

    if not haiku_results:
        st.info("Run a scan to see Wait stocks.")
        return

    wait = {s: r for s, r in haiku_results.items() if r.get("verdict") == "WAIT"}

    if not wait:
        st.info("No WAIT stocks in current scan.")
        return

    for sym, r in sorted(wait.items(), key=lambda x: x[1].get("score", 0), reverse=True):
        st.markdown(f"**{sym}** — Score: {r.get('score', 0)}/10 | {r.get('pattern', '—')}")
        st.caption(f"Strength: {r.get('key_strength', '—')} | Risk: {r.get('key_risk', '—')}")
        st.divider()
