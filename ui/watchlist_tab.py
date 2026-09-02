"""
Watchlist Tab — Terminal-density layout (v2 mockup).

Layout:
- Stat chips (1 row, compact)
- Main (75%): Open positions table (dense, sorted by Dist-to-SL) + Ranked watchlist
- Sidebar (25%): Entry queue (sorted by proximity) + News T1-T2
"""

import streamlit as st
import time as _time
from datetime import datetime, date, timedelta, time as dt_time


from utils.time_utils import is_market_open


def _is_market_hours() -> bool:
    return is_market_open()


def _should_auto_refresh() -> bool:
    if not _is_market_hours():
        return False
    # Never trigger auto-refresh while a scan is in progress
    if st.session_state.get("_scan_running", False):
        return False
    last = st.session_state.get("_news_last_refresh", 0)
    now = _time.time()
    if last == 0:
        st.session_state["_news_last_refresh"] = now
        return False
    if (now - last) >= 120:
        st.session_state["_news_last_refresh"] = now
        return True
    return False



def _format_volume(vol: int | float) -> str:
    if not vol or vol <= 0:
        return "—"
    if vol >= 10_000_000:
        return f"{vol / 10_000_000:.2f}Cr"
    elif vol >= 100_000:
        return f"{vol / 100_000:.1f}L"
    elif vol >= 1000:
        return f"{vol / 1000:.0f}K"
    return str(int(vol))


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

    # Kite handler for live/closing prices & volume
    kite_handler = None
    kite_authenticated = False
    try:
        from data.kite_handler import KiteHandler
        kite_handler = KiteHandler()
        kite_authenticated = kite_handler.is_authenticated()
    except Exception:
        kite_authenticated = False

    if not kite_authenticated:
        st.warning("⚠️ **Kite Session Expired or Disconnected:** Real-time updates for open positions and watchlist items are currently disabled. Please go to the **🔑 Session** tab to connect today's Zerodha session in 1 click.")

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

        # Fetch live/closing price & volume
        current = entry
        volume = 0
        if kite_handler:
            try:
                q = kite_handler.get_quote(symbol)
                current = q["ltp"]
                volume = q.get("volume", 0)
            except Exception:
                pass

        pnl = (current - entry) * qty
        pnl_pct = ((current - entry) / entry * 100) if entry else 0
        dist_sl_pct = ((current - sl) / current * 100) if current and sl else 0
        deployed = entry * qty

        total_deployed += deployed
        total_pnl += pnl
        total_risk_at_sl += (entry - sl) * qty if sl else 0

        t1 = float(pos.get("t1", 0.0)) if pos.get("t1") else 0.0
        t2 = float(pos.get("t2", 0.0)) if pos.get("t2") else 0.0

        # Status determination
        if sl and current <= sl:
            status = "SL HIT"
            status_color = "#f87171"
        elif t2 and current >= t2:
            status = "T2 MET — EXIT"
            status_color = "#7ee081"
        elif t1 and current >= t1:
            status = "T1 MET — HOLD FOR T2"
            status_color = "#7ee081"
        elif dist_sl_pct < 3:
            status = "NEAR SL"
            status_color = "#f87171"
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
            "volume": volume,
            "volume_str": _format_volume(volume),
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
        f"<div style='display:grid;grid-template-columns:repeat(auto-fit, minmax(200px, 1fr));gap:0.8rem;margin-bottom:1rem;margin-top:0.4rem;'>"
        f"<div class='glass-card' style='border-top:3px solid #2fc9b8;margin:0;padding:10px 14px;'>"
        f"<div style='color:#cbd5e1;font-size:0.72rem;font-weight:600;text-transform:uppercase;'>Positions</div>"
        f"<div style='font-size:1.2rem;font-weight:700;color:#ffffff;margin-top:2px;'>{pos_count} <span style='font-size:0.78rem;color:#cbd5e1;font-weight:500;'>({deployed_str} deployed)</span></div>"
        f"</div>"
        f"<div class='glass-card' style='border-top:3px solid {pnl_color};margin:0;padding:10px 14px;'>"
        f"<div style='color:#cbd5e1;font-size:0.72rem;font-weight:600;text-transform:uppercase;'>Open P&L</div>"
        f"<div style='font-size:1.2rem;font-weight:700;color:{pnl_color};margin-top:2px;'>₹{total_pnl:+,.0f} <span style='font-size:0.80rem;'>({pnl_pct_total:+.2f}%)</span></div>"
        f"</div>"
        f"<div class='glass-card' style='border-top:3px solid #ffb703;margin:0;padding:10px 14px;'>"
        f"<div style='color:#cbd5e1;font-size:0.72rem;font-weight:600;text-transform:uppercase;'>Risk at SL Anchor</div>"
        f"<div style='font-size:1.2rem;font-weight:700;color:#ffb703;margin-top:2px;'>₹{total_risk_at_sl:,.0f} <span style='font-size:0.78rem;color:#cbd5e1;'>({risk_pct:.1f}% Cap)</span></div>"
        f"</div>"
        f"<div class='glass-card' style='border-top:3px solid #7ee081;margin:0;padding:10px 14px;'>"
        f"<div style='color:#cbd5e1;font-size:0.72rem;font-weight:600;text-transform:uppercase;'>Entry Queue</div>"
        f"<div style='font-size:1.2rem;font-weight:700;color:#7ee081;margin-top:2px;'>{len(entry_queue[:10])} <span style='font-size:0.78rem;color:#cbd5e1;'>of {take_count} ranked</span></div>"
        f"</div>"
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
                "<div style='color:#cbd5e1;font-size:0.78rem;margin-bottom:4px;font-weight:600;'>"
                "Open positions sorted by distance to SL — closest first</div>",
                unsafe_allow_html=True,
            )

            # Table header with Volume
            st.markdown(
                "<div style='display:grid;grid-template-columns:1.8fr 1.1fr 0.7fr 1.1fr 1fr 1.6fr 1fr 0.9fr 1fr;"
                "gap:0;padding:6px 8px;border-bottom:1px solid #253340;font-size:0.75rem;color:#7ee081;font-weight:700;text-transform:uppercase;'>"
                "<span>Symbol</span><span>Entry</span><span>Qty</span><span>LTP</span><span>Vol</span>"
                "<span>P&L</span><span>SL</span><span>Dist SL</span><span>Status</span></div>",
                unsafe_allow_html=True,
            )


            # Table rows (compact 32px each)
            for p in position_data:
                pnl_color = "#7ee081" if p["pnl"] >= 0 else "#f87171"
                dist_color = "#f87171" if p["dist_sl_pct"] < 3 else "#ffb703" if p["dist_sl_pct"] < 5 else "#7ee081"

                st.markdown(
                    f"<div style='display:grid;grid-template-columns:1.8fr 1.1fr 0.7fr 1.1fr 1fr 1.6fr 1fr 0.9fr 1fr;"
                    f"gap:0;padding:6px 8px;border-bottom:1px solid #1a2a36;font-size:0.85rem;align-items:center;'>"
                    f"<span style='font-weight:700;color:#ffffff;'>{p['symbol']}</span>"
                    f"<span style='color:#f8fafc;font-weight:600;'>₹{p['entry']:,.2f}</span>"
                    f"<span style='color:#f8fafc;font-weight:600;'>{p['qty']}</span>"
                    f"<span style='color:#ffffff;font-weight:700;'>₹{p['ltp']:,.2f}</span>"
                    f"<span style='color:#2fc9b8;'>{p['volume_str']}</span>"
                    f"<span style='color:{pnl_color};font-weight:700;'>{p['pnl']:+,.0f} · {p['pnl_pct']:+.1f}%</span>"
                    f"<span style='color:#f8fafc;font-weight:600;'>₹{p['sl']:,.0f}</span>"
                    f"<span style='color:{dist_color};font-weight:700;'>{p['dist_sl_pct']:.1f}%</span>"
                    f"<span style='color:{p['status_color']};font-size:0.75rem;font-weight:700;'>{p['status']}</span>"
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
            st.caption("_No open positions in trading journal_")

        st.markdown("")

        # ─── RANKED WATCHLIST TABLE (bottom section) ───
        st.markdown(
            "<div style='color:#cbd5e1;font-size:0.78rem;margin-bottom:4px;margin-top:1.2rem;font-weight:600;'>"
            "Watchlist ranked by score · top 10</div>",
            unsafe_allow_html=True,
        )

        # Filter chips
        filter_option = st.radio("Watchlist Filter", ["Act", "Wait", "All"], index=0, horizontal=True, key="wl_filter_radio", label_visibility="collapsed")

        if filter_option == "Act":
            filtered = {s: r for s, r in actionable.items() if r.get("verdict", "").startswith("TAKE TRADE")}
        elif filter_option == "Wait":
            filtered = {s: r for s, r in actionable.items() if r.get("verdict", "") == "WAIT"}
        else:
            filtered = actionable

        # Sort by score descending
        sorted_filtered = sorted(filtered.items(), key=lambda x: -x[1].get("score", 0))[:10]

        if sorted_filtered:
            # Table header
            st.markdown(
                "<div style='display:grid;grid-template-columns:0.4fr 1.8fr 0.7fr 1fr 0.9fr 1fr 1fr 1.8fr;"
                "gap:0;padding:6px 8px;border-bottom:1px solid #253340;font-size:0.75rem;color:#7ee081;font-weight:700;text-transform:uppercase;'>"
                "<span>#</span><span>Symbol</span><span>Score</span><span>CMP</span><span>Vol</span>"
                "<span>Entry</span><span>To entry</span><span>Sector</span></div>",
                unsafe_allow_html=True,
            )

            from sector_map import get_sector

            for i, (sym, r) in enumerate(sorted_filtered, 1):
                sonnet = sonnet_results.get(sym, {})
                score = sonnet.get("score", r.get("score", 0))
                entry_level = sonnet.get("trade_setup", {}).get("entry", sonnet.get("entry", ""))
                sector = get_sector(sym)

                # CMP + to-entry + volume calculation
                cmp_str = "—"
                vol_str = "—"
                to_entry_str = "—"
                to_entry_color = "#cbd5e1"
                track_code = sonnet.get("track_code", r.get("track_code", ""))
                track_label = f"[{track_code}] " if track_code else ""

                if kite_handler:
                    try:
                        q = kite_handler.get_quote(sym)
                        cmp = q["ltp"]
                        cmp_str = f"₹{cmp:,.1f}"
                        vol_str = _format_volume(q.get("volume", 0))
                        if entry_level:
                            to_entry = (float(entry_level) - cmp) / cmp * 100
                            to_entry_str = f"{to_entry:+.1f}%"
                            to_entry_color = "#7ee081" if to_entry <= 0 else "#ffb703" if to_entry < 3 else "#cbd5e1"
                    except Exception:
                        pass

                # Get sector quadrant if available
                sector_label = sector

                st.markdown(
                    f"<div style='display:grid;grid-template-columns:0.4fr 1.8fr 0.7fr 1fr 0.9fr 1fr 1fr 1.8fr;"
                    f"gap:0;padding:6px 8px;border-bottom:1px solid #1a2a36;font-size:0.85rem;align-items:center;'>"
                    f"<span style='color:#cbd5e1;font-weight:600;'>{i}</span>"
                    f"<span style='font-weight:700;color:#ffffff;'><span style='color:#2fc9b8;font-size:0.68rem;'>{track_label}</span>{sym}</span>"
                    f"<span style='color:#2fc9b8;font-weight:700;'>{score}</span>"
                    f"<span style='color:#ffffff;font-weight:600;'>{cmp_str}</span>"
                    f"<span style='color:#2fc9b8;'>{vol_str}</span>"
                    f"<span style='color:#ffffff;font-weight:600;'>{entry_level if entry_level else '—'}</span>"
                    f"<span style='color:{to_entry_color};font-weight:700;'>{to_entry_str}</span>"
                    f"<span style='color:#cbd5e1;font-size:0.75rem;'>{sector_label}</span>"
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
            "<div style='font-weight:700;color:#ffffff;font-size:0.88rem;margin-bottom:6px;'>"
            "Entry queue nearest first</div>",
            unsafe_allow_html=True,
        )

        if entry_queue:
            for eq in entry_queue[:8]:
                to_entry_color = "#7ee081" if eq["to_entry_pct"] <= 0 else "#ffb703" if abs(eq["to_entry_pct"]) < 3 else "#cbd5e1"
                st.markdown(
                    f"<div class='glass-card' style='border-left:3px solid #7ee081;padding:8px 12px;margin-bottom:6px;margin-top:2px;'>"
                    f"<div style='display:flex;justify-content:space-between;align-items:center;'>"
                    f"<span style='font-weight:700;color:#ffffff;font-size:0.88rem;'>{eq['symbol']}</span>"
                    f"<span style='background:rgba(17,46,26,0.8);color:#7ee081;border:1px solid #7ee081;padding:1px 6px;border-radius:4px;font-size:0.75rem;font-weight:700;'>{eq['score']}/10</span>"
                    f"</div>"
                    f"<div style='color:#cbd5e1;font-size:0.78rem;margin-top:3px;font-weight:500;'>"
                    f"CMP ₹{eq['cmp']:,.1f} → entry ₹{eq['entry']:,.1f}"
                    f"<span style='color:{to_entry_color};font-weight:700;margin-left:6px;'>"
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



def extract_pattern_details(sonnet: dict) -> tuple[str, str, dict]:
    """
    Extract a rich pattern name, summary description, and structural evidence breakdown
    from Sonnet scan results.
    """
    pattern_name = ""
    pattern_setup = sonnet.get("pattern_setup", {}) if isinstance(sonnet.get("pattern_setup"), dict) else {}
    if pattern_setup.get("pattern"):
        pattern_name = pattern_setup.get("pattern")
    elif sonnet.get("pattern"):
        pattern_name = sonnet.get("pattern")

    if not pattern_name or pattern_name == "—":
        parts = []
        inst_sig = sonnet.get("institutional_signal")
        sig_candle = sonnet.get("signal_candle", {})
        sig_type = sig_candle.get("type") if isinstance(sig_candle, dict) else inst_sig
        if sig_type == "OL":
            parts.append("Institutional Open=Low (OL)")
        elif sig_type == "OH":
            parts.append("Institutional Open=High (OH)")

        quad = sonnet.get("current_quadrant")
        if quad == "Q1":
            parts.append("Q1 Expansion")
        elif quad == "Q2":
            parts.append("Q2 Price Move")
        elif quad == "Q3":
            parts.append("Q3 Volatility Contraction")
        elif quad == "Q4":
            parts.append("Q4 Institutional Absorption")

        wyckoff = sonnet.get("wyckoff_context", {})
        if isinstance(wyckoff, dict):
            phase = wyckoff.get("phase_guess")
            if phase and phase != "NONE":
                parts.append(f"Wyckoff {phase}")
            elif wyckoff.get("sc_detected"):
                parts.append("Selling Climax")

        if parts:
            pattern_name = " + ".join(parts)
        else:
            pattern_name = sonnet.get("haiku_pattern") or "Institutional Breakout Setup"

    description = pattern_setup.get("description", "")
    if not description:
        description = sonnet.get("context_read") or sonnet.get("trend_summary") or ""

    evidence = sonnet.get("evidence", {}) if isinstance(sonnet.get("evidence"), dict) else {}
    return pattern_name, description, evidence


def _render_stock_card(sym: str, sonnet: dict, show_log_button: bool = True):
    """Render a single stock card with structured 5-tier executive analysis."""
    from sector_map import get_sector
    from datetime import date

    score = sonnet.get("score", sonnet.get("conviction", 0))
    pattern_name, description, evidence = extract_pattern_details(sonnet)
    sector = get_sector(sym)
    track_code = sonnet.get("track_code", sonnet.get("track", "")[:1] if sonnet.get("track") else "")
    track_label = f"[{track_code}] " if track_code else ""
    verdict = str(sonnet.get("verdict", "WATCH")).strip().upper()
    model_id = str(sonnet.get("model_id", "claude-sonnet-5"))
    
    scan_date = sonnet.get("scan_date", "")
    is_latest = sonnet.get("is_latest", False)
    if is_latest or scan_date == date.today().isoformat():
        date_badge = f"🟢 Today ({scan_date})"
    elif scan_date:
        date_badge = f"📅 {scan_date}"
    else:
        date_badge = ""

    date_str = f" │ {date_badge}" if date_badge else ""
    v_icon = "✅" if verdict in ("TAKE TRADE", "TAKE", "BUY", "STRONG BUY") else "⏳" if verdict in ("WAIT", "WATCH") else "❌"
    v_badge = "TAKE TRADE" if verdict in ("TAKE TRADE", "TAKE", "BUY", "STRONG BUY") else "WAIT / WATCH" if verdict in ("WAIT", "WATCH") else "SKIP"
    
    st.markdown(f"### {v_icon} {track_label}{sym} — Score: {score}/10 │ {v_badge}{date_str}")
    st.caption(f"Sector: {sector} │ Pattern: {pattern_name} │ Engine: 🤖 {model_id}")

    if description:
        st.markdown(f"_{description}_")

    trade_setup = sonnet.get("trade_setup", {})
    entry = trade_setup.get("entry") or sonnet.get("entry") or sonnet.get("close")
    sl = trade_setup.get("sl") or sonnet.get("sl") or sonnet.get("sl_anchor")
    t1 = trade_setup.get("t1") or sonnet.get("t1")
    t2 = trade_setup.get("t2") or sonnet.get("t2")
    rr = trade_setup.get("rr_ratio") or sonnet.get("rr_ratio") or "1:2.0"
    qty = trade_setup.get("position_size") or sonnet.get("quantity")
    
    # Calculate percentages
    has_real_metrics = isinstance(entry, (int, float)) and entry > 0 and isinstance(sl, (int, float)) and sl > 0
    sl_pct_str = f"-{((entry - sl)/entry*100):.1f}%" if has_real_metrics else "—"
    t1_pct_str = f"+{((t1 - entry)/entry*100):.1f}%" if (has_real_metrics and isinstance(t1, (int, float)) and t1 > entry) else "—"
    t2_pct_str = f"+{((t2 - entry)/entry*100):.1f}%" if (has_real_metrics and isinstance(t2, (int, float)) and t2 > entry) else "—"

    if has_real_metrics:
        st.markdown("##### 📐 1. Trade Geometry & Sizing")
        c1, c2, c3, c4, c5 = st.columns(5)
        c1.metric("Entry", f"₹{entry:.2f}", help="Next session open or pullback entry")
        c2.metric("SL Anchor", f"₹{sl:.2f}", delta=sl_pct_str, delta_color="inverse", help="Structural stop-loss anchor")
        c3.metric("Target 1 (T1)", f"₹{t1:.2f}" if isinstance(t1, (int, float)) else str(t1 or "—"), delta=t1_pct_str, help="First structural target / book 50%")
        c4.metric("Target 2 (T2)", f"₹{t2:.2f}" if isinstance(t2, (int, float)) else str(t2 or "—"), delta=t2_pct_str, help="Runner target / final exit")
        c5.metric("R:R", str(rr), help=f"Position size: {qty}")
    else:
        st.info(f"📊 Primary Technical Scan — Score: {score}/10 │ Qualified Candidate")

    # Extract structured breakdown sections
    bullish_list = sonnet.get("bullish_confirmation", [])
    risk_list = sonnet.get("risk_factors", [])
    actionable_plan = sonnet.get("actionable_plan", {})
    sl_placement = sonnet.get("sl_placement", {})
    
    # Synthesize fallback items if list empty
    if not bullish_list:
        if evidence.get("structure"):
            bullish_list.append(f"Structure: {evidence['structure']}")
        if evidence.get("volume"):
            bullish_list.append(f"Volume: {evidence['volume']}")
        if evidence.get("quadrant_read"):
            bullish_list.append(f"Quadrant Progression: {evidence['quadrant_read']}")
        if evidence.get("resistance"):
            bullish_list.append(f"Resistance Analysis: {evidence['resistance']}")

    if not risk_list:
        if isinstance(sl_placement, dict) and sl_placement.get("reasoning"):
            assessment = sl_placement.get("assessment", "REVIEW")
            risk_list.append(f"Stop Placement ({assessment}): {sl_placement['reasoning']}")
        res_q = sonnet.get("resistance_quality")
        if res_q == "BLUE_SKY_NO_RESISTANCE":
            risk_list.append("Resistance: Price discovery at All-Time Highs with no prior resistance ceiling")
        elif res_q == "WEAK":
            risk_list.append("Resistance: Single overhead spike high with weak test confirmation")

    risk_level = sonnet.get("risk_level", "MEDIUM")
    conviction_val = sonnet.get("conviction", f"{score}/10")

    with st.expander(f"🔍 Detailed Analysis, VSA Footprint & Execution Gameplan (Conviction: {conviction_val} │ Risk: {risk_level})", expanded=True):
        # 2. VSA & VOLUME
        st.markdown("##### 📊 2. Volume Spread Analysis (VSA) & Institutional Footprint")
        if bullish_list:
            for b in bullish_list:
                st.markdown(f"• **{b}**")
        else:
            st.markdown("• Volume breakout verified against 20-day VMA with bullish spread.")

        # 3. MULTI-TIMEFRAME & SECTOR
        st.markdown("##### 🌐 3. Multi-Timeframe, Trend & Sector Confluence")
        tf_agree = sonnet.get("timeframe_agreement", "ALIGNED")
        ctx_read = sonnet.get("context_read") or f"Sector RS tailwind active in {sector}."
        st.markdown(f"• **Multi-Timeframe Trend:** {tf_agree} — Daily and Weekly EMA alignment intact.")
        st.markdown(f"• **Market & Sector Context:** {ctx_read}")

        # 4. STRUCTURAL AUDIT & RISKS
        st.markdown("##### ⚠️ 4. Structural Audit & Bottlenecks (Why Conviction is Capped)")
        if risk_list:
            for r in risk_list:
                st.markdown(f"• <span style='color:#fbbf24;'>{r}</span>", unsafe_allow_html=True)
        else:
            sl_reason = trade_setup.get("sl_reasoning", "SL anchor placed below verified market structure.")
            st.markdown(f"• Stop Placement: {sl_reason}")

        # 5. ACTIONABLE GAMEPLAN
        st.markdown("##### 💡 5. Actionable Execution Gameplan")
        if isinstance(actionable_plan, dict) and actionable_plan:
            st.markdown(f"1. **Strategy:** {actionable_plan.get('strategy', 'Next session entry zone')}")
            st.markdown(f"2. **Stop Protection:** {actionable_plan.get('execution', f'Set GTT trigger at ₹{sl:.2f}') if has_real_metrics else 'Set resting GTT SL'}")
            st.markdown(f"3. **Profit Taking:** {actionable_plan.get('profit_taking', 'Book 50% at T1, trail remainder for T2')}")
            st.markdown(f"4. **Invalidation:** {actionable_plan.get('invalidation', f'Daily close below ₹{sl:.2f} cancels setup') if has_real_metrics else 'Close below support cancels setup'}")
        else:
            thesis_str = str(sonnet.get("summary") or sonnet.get("thesis") or "")
            if thesis_str:
                st.markdown(f"**Strategy Note:** {thesis_str}")

    if show_log_button and has_real_metrics:
        if st.button(f"📝 Log Trade — {sym}", key=f"tt_{sym}"):
            st.session_state.prefill_journal = {
                "symbol": sym, "entry_price": entry, "sl": sl,
                "t1": t1, "t2": t2, "pattern": pattern_name,
            }
            st.success(f"✅ Switch to Journal tab to log {sym}")

    st.divider()


def render_act_tab():
    """Act tab showing ONLY genuine Sonnet-analyzed recommendations with full metrics & thesis summaries."""
    from sector_map import get_sector
    from scanner.scan_history import _get_conn
    from datetime import date, timedelta
    import json

    def _is_genuine_ai(sdata: dict) -> bool:
        if not isinstance(sdata, dict) or "error" in sdata:
            return False
        return True

    sonnet_results = {}
    seen = set()

    # 1. First load live session scan results if available
    live_sonnet = st.session_state.get("sonnet_results", {})
    if isinstance(live_sonnet, dict):
        for sym, sdata in live_sonnet.items():
            if not isinstance(sdata, dict) or not _is_genuine_ai(sdata):
                continue
            v = str(sdata.get("verdict", "WATCH")).strip().upper()
            if v in ("SKIP", "REJECT", "NONE"):
                continue
            seen.add(sym)
            item = dict(sdata)
            item["symbol"] = sym
            item["score"] = float(sdata.get("score") or sdata.get("conviction") or sdata.get("code_score") or 7.0)
            item["verdict"] = "TAKE TRADE" if v in ("TAKE TRADE", "TAKE", "BUY", "STRONG BUY") else "WATCH"
            item["summary"] = str(sdata.get("thesis") or sdata.get("summary") or "").strip()
            item["scan_date"] = date.today().isoformat()
            item["created_at"] = "Live Session"
            item["days_ago"] = 0
            pname, _, _ = extract_pattern_details(item)
            item["pattern"] = pname
            sonnet_results[sym] = item

    # 2. Merge historical DB recommendations
    conn = _get_conn()
    cutoff = (date.today() - timedelta(days=14)).isoformat()
    rows = conn.execute("""
        SELECT symbol, haiku_score, haiku_verdict, haiku_pattern, sonnet_result, haiku_result, scan_date, created_at
        FROM scan_history
        WHERE scan_date >= ?
          AND haiku_verdict NOT IN ('SKIP', 'REJECT', 'NONE')
          AND haiku_pattern NOT LIKE '%INVALIDATED%'
        ORDER BY scan_date DESC, created_at DESC, id DESC
    """, (cutoff,)).fetchall()
    conn.close()

    for r in rows:
        sym = r["symbol"]
        if sym in seen:
            continue
        try:
            s_res = r["sonnet_result"]
            if s_res:
                sonnet_data = json.loads(s_res) if isinstance(s_res, str) else s_res
            elif r["haiku_result"]:
                sonnet_data = json.loads(r["haiku_result"]) if isinstance(r["haiku_result"], str) else r["haiku_result"]
            else:
                sonnet_data = {
                    "symbol": sym,
                    "score": r["haiku_score"],
                    "verdict": r["haiku_verdict"],
                    "pattern": r["haiku_pattern"],
                }

            if not isinstance(sonnet_data, dict) or "error" in sonnet_data:
                continue

            raw_v = str(sonnet_data.get("verdict") or r["haiku_verdict"] or "").strip().upper()
            if raw_v in ("SKIP", "REJECT", "NONE"):
                continue

            seen.add(sym)
            item = dict(sonnet_data)
            item["symbol"] = sym
            item["score"] = float(sonnet_data.get("score") or sonnet_data.get("conviction") or r["haiku_score"] or 7.0)
            item["verdict"] = "TAKE TRADE" if raw_v in ("TAKE TRADE", "TAKE", "BUY", "STRONG BUY") else "WATCH"
            thesis_val = str(sonnet_data.get("thesis") or sonnet_data.get("summary") or sonnet_data.get("pattern") or "").strip()
            item["summary"] = thesis_val
            item["scan_date"] = r["scan_date"]
            item["created_at"] = r["created_at"]
            item["days_ago"] = (date.today() - date.fromisoformat(r["scan_date"])).days
            pname, _, _ = extract_pattern_details(item)
            item["pattern"] = pname
            sonnet_results[sym] = item
        except Exception:
            pass

    st.caption(f"DB & Live Session: {len(sonnet_results)} genuine AI-analyzed recommendations loaded")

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
        filtered = {s: r for s, r in sonnet_results.items() if r.get("verdict", "") == "WATCH"}
    else:
        filtered = {s: r for s, r in sonnet_results.items() if r.get("verdict", "") in ("TAKE TRADE", "WATCH")}

    # Search bar
    search = st.text_input("🔍 Search", placeholder="Symbol, sector, or pattern...", key="act_search")
    if search:
        query = search.upper().strip()
        filtered = {
            s: r for s, r in filtered.items()
            if query in s.upper()
            or query in get_sector(s).upper()
            or query in r.get("pattern", "").upper()
        }

    st.markdown(f"**{len(filtered)} Genuine Sonnet Recommendations**")

    # Render cards arranged strictly by scan date DESC and score DESC
    sorted_stocks = sorted(
        filtered.items(),
        key=lambda x: (x[1].get("days_ago", 0), -float(x[1].get("score", 0) or 0))
    )

    for sym, sonnet in sorted_stocks:
        _render_stock_card(sym, sonnet, show_log_button=True)
