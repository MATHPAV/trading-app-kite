"""
Watchlist Tab — Terminal-density layout (v2 mockup).

Layout:
- Stat chips (1 row, compact)
- Main (75%): Open positions table (dense, sorted by Dist-to-SL) + Ranked watchlist
- Sidebar (25%): Entry queue (sorted by proximity) + News T1-T2
"""

import streamlit as st
import time as _time
from datetime import datetime, time as dt_time


def _is_market_hours() -> bool:
    return dt_time(9, 15) <= datetime.now().time() <= dt_time(15, 30)


def _should_auto_refresh() -> bool:
    if not _is_market_hours():
        return False
    last = st.session_state.get("_news_last_refresh", 0)
    if last == 0:
        # First load — set it now to prevent immediate rerun loop
        st.session_state["_news_last_refresh"] = _time.time()
        return False
    return (_time.time() - last) >= 120


def render_watchlist():
    """Main watchlist: positions + ranked queue + entry sidebar."""

    # Reload from DB if session state is empty or missing actionable trades
    has_actionable = any(r.get("verdict") in ("TAKE TRADE", "WAIT") for r in st.session_state.get("scan_results", {}).values())
    if "scan_results" not in st.session_state or not st.session_state.get("scan_results") or not has_actionable:
        try:
            from scanner.scan_history import get_sonnet_watchlist
            import json
            watchlist = get_sonnet_watchlist()
            if watchlist:
                loaded = {}
                for w in watchlist:
                    sym = w["symbol"]
                    loaded[sym] = {
                        "symbol": sym, "score": w["score"],
                        "verdict": w["verdict"], "pattern": w.get("pattern", ""),
                        "entry": w.get("entry"), "sl": w.get("sl"),
                        "t1": w.get("t1"), "t2": w.get("t2"),
                        "from_cache": False, "days_ago": w.get("days_ago", 0),
                        "created_at": w.get("created_at"),
                    }
                    if w.get("sonnet_result"):
                        try:
                            if "sonnet_results" not in st.session_state:
                                st.session_state.sonnet_results = {}
                            st.session_state.sonnet_results[sym] = json.loads(w["sonnet_result"])
                        except Exception:
                            pass
                st.session_state.scan_results = loaded
        except Exception:
            pass

    scan_results = st.session_state.get("scan_results", {})
    sonnet_results = st.session_state.get("sonnet_results", {})

    # Filter: only TAKE TRADE + WAIT
    actionable = {s: r for s, r in scan_results.items()
                  if r.get("verdict", "").startswith("TAKE TRADE") or r.get("verdict", "") == "WAIT"}

    # Exclude closed trades
    try:
        from journal.journal_db import get_closed_trades
        closed_symbols = {t["symbol"] for t in get_closed_trades()}
        actionable = {s: r for s, r in actionable.items() if s not in closed_symbols}
    except Exception:
        pass

    # Open positions from journal
    open_positions = []
    try:
        from journal.journal_db import get_open_trades
        open_positions = get_open_trades()
    except Exception:
        pass

    # Kite handler for live/closing prices
    kite_handler = None
    try:
        from data.kite_handler import KiteHandler
        kite_handler = KiteHandler()
    except Exception:
        pass

    take_count = sum(1 for r in actionable.values() if r.get("verdict") == "TAKE TRADE")
    wait_count = sum(1 for r in actionable.values() if r.get("verdict") == "WAIT")

    # ═══════════════════════════════════════════════════════════════════
    # STAT CHIPS ROW (compact, one line)
    # ═══════════════════════════════════════════════════════════════════

    # Compute stats
    total_deployed = 0
    total_pnl = 0
    total_risk_at_sl = 0
    position_data = []  # For the table below

    for pos in open_positions:
        entry = pos.get("entry_price", 0)
        sl = pos.get("sl", 0)
        qty = pos.get("quantity", 0)
        symbol = pos.get("symbol", "")

        # Fetch live/closing price
        current = entry
        if kite_handler:
            try:
                q = kite_handler.get_quote(symbol)
                current = q["ltp"]
            except Exception:
                pass

        pnl = (current - entry) * qty
        pnl_pct = ((current - entry) / entry * 100) if entry else 0
        dist_sl_pct = ((current - sl) / current * 100) if current and sl else 0
        deployed = entry * qty

        total_deployed += deployed
        total_pnl += pnl
        total_risk_at_sl += (entry - sl) * qty if sl else 0

        # Status determination
        if sl and current <= sl:
            status = "SL HIT"
            status_color = "#f87171"
        elif dist_sl_pct < 3:
            status = "NEAR SL"
            status_color = "#f87171"
        elif pnl_pct >= entry * 0.01 if entry else False:  # >= 1R profit
            status = "BE SET"
            status_color = "#2196f3"
        elif pnl >= 0:
            status = "HOLD"
            status_color = "#7ee081"
        else:
            status = "HOLD"
            status_color = "#ffb703"

        position_data.append({
            "symbol": symbol,
            "entry": entry,
            "qty": qty,
            "ltp": current,
            "pnl": pnl,
            "pnl_pct": pnl_pct,
            "sl": sl,
            "dist_sl_pct": dist_sl_pct,
            "status": status,
            "status_color": status_color,
        })

    # Sort by distance to SL ascending (closest first)
    position_data.sort(key=lambda x: x["dist_sl_pct"])

    # Entry queue count (stocks with known entry level)
    entry_queue = []
    for sym, r in actionable.items():
        if r.get("verdict") != "TAKE TRADE":
            continue
        sonnet = sonnet_results.get(sym, {})
        entry_level = sonnet.get("trade_setup", {}).get("entry", sonnet.get("entry"))
        if not entry_level:
            continue
        # Get CMP
        cmp = 0
        if kite_handler:
            try:
                q = kite_handler.get_quote(sym)
                cmp = q["ltp"]
            except Exception:
                continue
        if cmp and entry_level:
            try:
                to_entry_pct = (float(entry_level) - cmp) / cmp * 100
                entry_queue.append({
                    "symbol": sym,
                    "score": sonnet.get("score", r.get("score", 0)),
                    "cmp": cmp,
                    "entry": float(entry_level),
                    "to_entry_pct": to_entry_pct,
                })
            except (ValueError, TypeError):
                pass

    # Sort entry queue by proximity (nearest to entry first)
    entry_queue.sort(key=lambda x: abs(x["to_entry_pct"]))

    pos_count = len(open_positions)
    deployed_str = f"₹{total_deployed/1e5:.1f}L" if total_deployed >= 1e5 else f"₹{total_deployed:,.0f}"
    pnl_color = "#7ee081" if total_pnl >= 0 else "#f87171"
    pnl_pct_total = (total_pnl / total_deployed * 100) if total_deployed else 0
    risk_pct = (total_risk_at_sl / 1500000 * 100) if total_risk_at_sl else 0  # vs 15L capital

    st.markdown(
        f"<div style='display:flex;gap:1rem;padding:0.4rem 0;flex-wrap:wrap;font-size:0.8rem;'>"
        f"<span style='background:#111b24;border:1px solid #253340;border-radius:4px;padding:4px 10px;'>"
        f"<b style='color:#eaf7ef;'>Positions</b> <span style='color:#2fc9b8;'>{pos_count}</span>"
        f"<span style='color:#8ba39b;'> · {deployed_str} deployed</span></span>"
        f"<span style='background:#111b24;border:1px solid #253340;border-radius:4px;padding:4px 10px;'>"
        f"<b style='color:#eaf7ef;'>Open P&L</b> "
        f"<span style='color:{pnl_color};'>₹{total_pnl:+,.0f} · {pnl_pct_total:+.2f}%</span></span>"
        f"<span style='background:#111b24;border:1px solid #253340;border-radius:4px;padding:4px 10px;'>"
        f"<b style='color:#eaf7ef;'>Risk at SL</b> "
        f"<span style='color:#ffb703;'>₹{total_risk_at_sl:,.0f} · {risk_pct:.1f}% of capital</span></span>"
        f"<span style='background:#111b24;border:1px solid #253340;border-radius:4px;padding:4px 10px;'>"
        f"<b style='color:#eaf7ef;'>Entry queue</b> "
        f"<span style='color:#2fc9b8;'>{len(entry_queue[:10])}</span>"
        f"<span style='color:#8ba39b;'> of {take_count} ranked</span></span>"
        f"<span style='background:#111b24;border:1px solid #253340;border-radius:4px;padding:4px 10px;'>"
        f"<b style='color:#eaf7ef;'>Watch</b> "
        f"<span style='color:#8ba39b;'>{wait_count}</span>"
        f"{'<span style=\"color:#ffb703;\"> review threshold ⚠</span>' if wait_count > 50 else ''}"
        f"</span>"
        f"</div>",
        unsafe_allow_html=True,
    )

    st.markdown("")

    # ═══════════════════════════════════════════════════════════════════
    # LAYOUT: Main (positions + watchlist) | Sidebar (entry queue + news)
    # ═══════════════════════════════════════════════════════════════════

    main_col, sidebar_col = st.columns([3, 1])

    with main_col:
        # ─── OPEN POSITIONS TABLE (compact, dense rows) ───
        if position_data:
            st.markdown(
                "<div style='color:#8ba39b;font-size:0.75rem;margin-bottom:4px;'>"
                "Open positions sorted by distance to SL — closest first</div>",
                unsafe_allow_html=True,
            )

            # Table header
            st.markdown(
                "<div style='display:grid;grid-template-columns:2fr 1.2fr 0.8fr 1.2fr 1.8fr 1fr 1fr 1fr;"
                "gap:0;padding:4px 8px;border-bottom:1px solid #253340;font-size:0.7rem;color:#8ba39b;'>"
                "<span>Symbol</span><span>Entry</span><span>Qty</span><span>LTP</span>"
                "<span>P&L</span><span>SL</span><span>Dist SL</span><span></span></div>",
                unsafe_allow_html=True,
            )

            # Table rows (compact 32px each)
            for p in position_data:
                pnl_color = "#7ee081" if p["pnl"] >= 0 else "#f87171"
                dist_color = "#f87171" if p["dist_sl_pct"] < 3 else "#ffb703" if p["dist_sl_pct"] < 5 else "#7ee081"

                st.markdown(
                    f"<div style='display:grid;grid-template-columns:2fr 1.2fr 0.8fr 1.2fr 1.8fr 1fr 1fr 1fr;"
                    f"gap:0;padding:5px 8px;border-bottom:1px solid #253340;font-size:0.8rem;align-items:center;'>"
                    f"<span style='font-weight:bold;color:#eaf7ef;'>{p['symbol']}</span>"
                    f"<span style='color:#8ba39b;'>{p['entry']:,.2f}</span>"
                    f"<span style='color:#8ba39b;'>{p['qty']}</span>"
                    f"<span style='color:#eaf7ef;'>{p['ltp']:,.2f}</span>"
                    f"<span style='color:{pnl_color};'>{p['pnl']:+,.0f} · {p['pnl_pct']:+.1f}%</span>"
                    f"<span style='color:#8ba39b;'>{p['sl']:,.0f}</span>"
                    f"<span style='color:{dist_color};font-weight:bold;'>{p['dist_sl_pct']:.1f}%</span>"
                    f"<span style='color:{p['status_color']};font-size:0.7rem;'>{p['status']}</span>"
                    f"</div>",
                    unsafe_allow_html=True,
                )

                # Fire alerts for critical positions
                if p["status"] == "SL HIT" and f"alerted_sl_{p['symbol']}" not in st.session_state:
                    try:
                        from alerts.telegram_bot import send_message
                        from alerts.event_alerts import format_sl_alert
                        send_message(format_sl_alert(p["symbol"], p["ltp"], p["sl"]))
                        st.session_state[f"alerted_sl_{p['symbol']}"] = True
                    except Exception:
                        pass
        else:
            st.info("No open positions. Log trades from the Act tab.")

        st.markdown("")

        # ─── RANKED WATCHLIST TABLE (bottom section) ───
        st.markdown(
            "<div style='color:#8ba39b;font-size:0.75rem;margin-bottom:4px;margin-top:1rem;'>"
            "Watchlist ranked by score · top 10</div>",
            unsafe_allow_html=True,
        )

        # Filter chips
        filter_key = st.radio(
            "Filter",
            ["Act", "Wait", "All"],
            horizontal=True,
            label_visibility="collapsed",
            key="watchlist_filter",
        )

        if filter_key == "Act":
            filtered = {s: r for s, r in actionable.items() if r.get("verdict") == "TAKE TRADE"}
        elif filter_key == "Wait":
            filtered = {s: r for s, r in actionable.items() if r.get("verdict") == "WAIT"}
        else:
            filtered = actionable

        # Sort by score descending
        sorted_filtered = sorted(filtered.items(), key=lambda x: -x[1].get("score", 0))[:10]

        if sorted_filtered:
            # Table header
            st.markdown(
                "<div style='display:grid;grid-template-columns:0.4fr 2fr 0.8fr 1.2fr 1.2fr 1fr 2fr;"
                "gap:0;padding:4px 8px;border-bottom:1px solid #253340;font-size:0.7rem;color:#8ba39b;'>"
                "<span>#</span><span>Symbol</span><span>Score</span><span>CMP</span>"
                "<span>Entry</span><span>To entry</span><span>Sector</span></div>",
                unsafe_allow_html=True,
            )

            from sector_map import get_sector

            for i, (sym, r) in enumerate(sorted_filtered, 1):
                sonnet = sonnet_results.get(sym, {})
                score = sonnet.get("score", r.get("score", 0))
                entry_level = sonnet.get("trade_setup", {}).get("entry", sonnet.get("entry", ""))
                sector = get_sector(sym)

                # CMP + to-entry calculation
                cmp_str = "—"
                to_entry_str = "—"
                to_entry_color = "#8ba39b"
                track_code = sonnet.get("track_code", r.get("track_code", ""))
                track_label = f"[{track_code}] " if track_code else ""

                if kite_handler:
                    try:
                        q = kite_handler.get_quote(sym)
                        cmp = q["ltp"]
                        cmp_str = f"{cmp:,.1f}"
                        if entry_level:
                            to_entry = (float(entry_level) - cmp) / cmp * 100
                            to_entry_str = f"{to_entry:+.1f}%"
                            to_entry_color = "#7ee081" if to_entry <= 0 else "#ffb703" if to_entry < 3 else "#8ba39b"
                    except Exception:
                        pass

                # Get sector quadrant if available
                sector_label = sector

                st.markdown(
                    f"<div style='display:grid;grid-template-columns:0.4fr 2fr 0.8fr 1.2fr 1.2fr 1fr 2fr;"
                    f"gap:0;padding:5px 8px;border-bottom:1px solid #253340;font-size:0.8rem;align-items:center;'>"
                    f"<span style='color:#8ba39b;'>{i}</span>"
                    f"<span style='font-weight:bold;color:#eaf7ef;'><span style='color:#2fc9b8;font-size:0.65rem;'>{track_label}</span>{sym}</span>"
                    f"<span style='color:#2fc9b8;font-weight:bold;'>{score}</span>"
                    f"<span style='color:#8ba39b;'>{cmp_str}</span>"
                    f"<span style='color:#8ba39b;'>{entry_level if entry_level else '—'}</span>"
                    f"<span style='color:{to_entry_color};'>{to_entry_str}</span>"
                    f"<span style='color:#8ba39b;font-size:0.7rem;'>{sector_label}</span>"
                    f"</div>",
                    unsafe_allow_html=True,
                )
        else:
            st.caption("_No stocks in this filter. Run a scan._")

    # ═══════════════════════════════════════════════════════════════════
    # SIDEBAR: Entry queue + News
    # ═══════════════════════════════════════════════════════════════════

    with sidebar_col:
        # ─── ENTRY QUEUE (nearest first) ───
        st.markdown(
            "<div style='font-weight:bold;color:#eaf7ef;font-size:0.85rem;margin-bottom:4px;'>"
            "Entry queue nearest first</div>",
            unsafe_allow_html=True,
        )

        if entry_queue:
            for eq in entry_queue[:8]:
                to_entry_color = "#7ee081" if eq["to_entry_pct"] <= 0 else "#ffb703" if abs(eq["to_entry_pct"]) < 3 else "#8ba39b"
                st.markdown(
                    f"<div style='background:#111b24;border:1px solid #253340;border-radius:4px;"
                    f"padding:6px 8px;margin-bottom:4px;'>"
                    f"<div style='display:flex;justify-content:space-between;align-items:center;'>"
                    f"<span style='font-weight:bold;color:#eaf7ef;font-size:0.85rem;'>{eq['symbol']}</span>"
                    f"<span style='color:#2fc9b8;font-size:0.75rem;'>{eq['score']}</span>"
                    f"</div>"
                    f"<div style='color:#8ba39b;font-size:0.72rem;'>"
                    f"CMP {eq['cmp']:,.1f} → entry {eq['entry']:,.1f}"
                    f"<span style='color:{to_entry_color};font-weight:bold;margin-left:6px;'>"
                    f"{eq['to_entry_pct']:+.1f}%</span>"
                    f"</div></div>",
                    unsafe_allow_html=True,
                )
        else:
            st.caption("_No entries with known levels_")

        # ─── NEWS T1-T2 ───
        st.markdown("")
        st.markdown(
            "<div style='font-weight:bold;color:#eaf7ef;font-size:0.85rem;margin-bottom:4px;'>"
            "News T1–T2</div>",
            unsafe_allow_html=True,
        )

        try:
            prioritized = st.session_state.get("_news_prioritized", {})

            news_items = (
                [(n, "T1", "#f87171") for n in prioritized.get("tier1_critical", [])]
                + [(n, "T2", "#ffb703") for n in prioritized.get("tier2_positions", [])]
            )

            if news_items:
                for news, tier, color in news_items[:5]:
                    title = news.get("title", "")[:60]
                    time_str = news.get("time", "")
                    st.markdown(
                        f"<div style='padding:3px 0;border-bottom:1px solid #253340;'>"
                        f"<span style='color:{color};font-size:0.7rem;font-weight:bold;'>{tier}</span>"
                        f"<span style='color:#ddd;font-size:0.75rem;margin-left:4px;'>{title}</span>"
                        f"<span style='color:#666;font-size:0.65rem;float:right;'>{time_str}</span>"
                        f"</div>",
                        unsafe_allow_html=True,
                    )
            else:
                st.caption("_No critical news_")
        except Exception:
            st.caption("_News unavailable_")

        if _is_market_hours() and _should_auto_refresh():
            st.rerun()


# ===========================================================================
# Take Trade Tab — ONLY Sonnet output (now called from "Act" tab)
# ===========================================================================


def _render_stock_card(sym: str, sonnet: dict, show_log_button: bool = True):
    """Render a single stock card with Sonnet analysis."""
    from sector_map import get_sector

    score = sonnet.get("score", 0)
    pattern_setup = sonnet.get("pattern_setup", {})
    pattern = pattern_setup.get("pattern", sonnet.get("pattern", "—"))
    sector = get_sector(sym)
    track_code = sonnet.get("track_code", sonnet.get("track", "")[:1] if sonnet.get("track") else "")
    track_label = f"[{track_code}] " if track_code else ""

    st.markdown(f"### {track_label}{sym} — {score}/10 | {pattern}")
    st.caption(f"Sector: {sector}")

    if pattern_setup.get("description"):
        st.markdown(f"_{pattern_setup['description']}_")

    trade_setup = sonnet.get("trade_setup", {})
    entry = trade_setup.get("entry", sonnet.get("entry", "—"))
    sl = trade_setup.get("sl", sonnet.get("sl", "—"))
    t1 = trade_setup.get("t1", sonnet.get("t1", "—"))
    t2 = trade_setup.get("t2", sonnet.get("t2", "—"))
    rr = trade_setup.get("rr_ratio", sonnet.get("rr_ratio", "—"))

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Entry", f"₹{entry}")
    c2.metric("SL", f"₹{sl}")
    c3.metric("T1", f"₹{t1}")
    c4.metric("T2", f"₹{t2}")
    c5.metric("R:R", rr)

    if trade_setup.get("entry_reasoning"):
        st.caption(f"Entry: {trade_setup['entry_reasoning']}")
    if trade_setup.get("sl_reasoning"):
        st.caption(f"SL: {trade_setup['sl_reasoning']}")

    indicators = sonnet.get("indicators", {})
    if indicators:
        with st.expander("🔑 Indicators"):
            for k, v in indicators.items():
                st.markdown(f"**{k.upper()}:** {v}")

    risk = sonnet.get("risk_assessment", {})
    if risk:
        fbr = risk.get("false_breakout_risk", "—")
        st.markdown(f"**Risk:** {fbr} | **Conviction:** {risk.get('conviction', '—')}")

    thesis = sonnet.get("thesis", sonnet.get("summary", ""))
    if thesis:
        st.markdown(f"**Thesis:** {thesis}")

    if show_log_button:
        if st.button(f"📝 Log Trade — {sym}", key=f"tt_{sym}"):
            st.session_state.prefill_journal = {
                "symbol": sym, "entry_price": entry, "sl": sl,
                "t1": t1, "t2": t2, "pattern": pattern,
            }
            st.success(f"✅ Switch to Journal tab to log {sym}")

    st.divider()


def render_act_tab():
    """Merged Take Trade + Wait tab with filter chips."""
    from sector_map import get_sector
    from scanner.scan_history import _get_conn
    from datetime import date, timedelta
    import json

    st.markdown("## Act — v2")  # Version marker to confirm new code is running

    # Load directly from DB every time — no session state dependency
    conn = _get_conn()
    cutoff = (date.today() - timedelta(days=7)).isoformat()
    rows = conn.execute("""
        SELECT symbol, haiku_score, haiku_verdict, haiku_pattern, sonnet_result, scan_date, created_at
        FROM scan_history
        WHERE scan_date >= ? AND sonnet_result IS NOT NULL
          AND haiku_pattern NOT LIKE '%INVALIDATED%'
        ORDER BY created_at DESC, id DESC
    """, (cutoff,)).fetchall()
    conn.close()

    st.caption(f"DB: {len(rows)} rows with sonnet data (last 7 days)")

    sonnet_results = {}
    seen = set()
    for r in rows:
        sym = r["symbol"]
        if sym in seen:
            continue
        seen.add(sym)
        try:
            sonnet_data = json.loads(r["sonnet_result"])
            sonnet_data["score"] = r["haiku_score"]
            if "verdict" not in sonnet_data:
                sonnet_data["verdict"] = r["haiku_verdict"]
            sonnet_data["from_cache"] = False
            sonnet_data["days_ago"] = (date.today() - date.fromisoformat(r["scan_date"])).days
            loaded_sym = sonnet_data
            sonnet_results[sym] = loaded_sym
        except (json.JSONDecodeError, TypeError):
            pass

    scan_results = st.session_state.get("scan_results", {})

    # Filter chips
    act_filter = st.radio(
        "Show",
        ["Take Trade", "Watch", "All"],
        horizontal=True,
        key="act_tab_filter",
    )

    if act_filter == "Take Trade":
        filtered = {s: r for s, r in sonnet_results.items() if r.get("verdict", "") == "TAKE TRADE"}
    elif act_filter == "Watch":
        # Watch stocks from sonnet_results (includes WAIT and WATCH verdicts)
        filtered = {s: r for s, r in sonnet_results.items() if r.get("verdict", "") in ("WAIT", "WATCH")}
    else:
        filtered = {s: r for s, r in sonnet_results.items()
                    if r.get("verdict", "") in ("TAKE TRADE", "WAIT", "WATCH")}

    if not filtered:
        st.error(f"No stocks in '{act_filter}' filter.")
        st.markdown(f"**Debug info:**")
        st.markdown(f"- DB rows loaded: {len(rows)}")
        st.markdown(f"- Unique stocks parsed: {len(sonnet_results)}")
        verdicts = {}
        for s, r in sonnet_results.items():
            v = r.get("verdict", "MISSING")
            verdicts[v] = verdicts.get(v, 0) + 1
        st.markdown(f"- Verdicts breakdown: {verdicts}")
        today_count = sum(1 for s, r in sonnet_results.items() if r.get("days_ago") == 0)
        st.markdown(f"- Today's stocks: {today_count}")
        # Show first 5
        for sym in list(sonnet_results.keys())[:5]:
            r = sonnet_results[sym]
            st.caption(f"  {sym}: verdict='{r.get('verdict')}' score={r.get('score')} days_ago={r.get('days_ago')}")
        return

    # Search bar
    search = st.text_input("🔍 Search", placeholder="Symbol, sector, or pattern...", key="act_search")
    if search:
        query = search.upper().strip()
        filtered = {
            s: r for s, r in filtered.items()
            if query in s.upper()
            or query in get_sector(s).upper()
            or query in r.get("pattern_setup", {}).get("pattern", r.get("pattern", "")).upper()
        }

    st.markdown(f"**{len(filtered)} stocks**")

    # Render cards sorted by date (newest first)
    for sym, sonnet in sorted(filtered.items(), key=lambda x: x[1].get("days_ago", 0)):
        if sonnet.get("trade_setup") or sonnet.get("entry"):
            _render_stock_card(sym, sonnet, show_log_button=True)
        else:
            # Minimal card for Wait stocks without Sonnet data
            score = sonnet.get("score", 0)
            pattern = sonnet.get("pattern", "—")
            st.markdown(f"**{sym}** — {score}/10 | {pattern}")
            st.caption(f"Sector: {get_sector(sym)}")
            st.divider()
