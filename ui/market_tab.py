"""
Market Direction Tab — FII Positioning Matrix + Market Mood (PCR/VIX/OI).

Combines:
1. FII Positioning Matrix (Equity/Futures/Options stances → classification)
2. Market Mood (PCR, OI S/R, Max Pain, VIX → composite direction)

Data sources:
- VIX: Kite quote (available now)
- FII data: NSE post-market (fetcher TBD — uses stored data or placeholder)
- Options chain: NSE (fetcher TBD — uses stored data or placeholder)

This tab provides market-level directional context for trading decisions.
"""

import streamlit as st
import sqlite3
import logging
from datetime import date, timedelta
from pathlib import Path

logger = logging.getLogger(__name__)

_DB_PATH = Path(__file__).parent.parent / "journal" / "trading_journal.db"

# ---------------------------------------------------------------------------
# FII Matrix Classification Table (Naga Prasad)
# ---------------------------------------------------------------------------

FII_CLASSIFICATION_TABLE = {
    ("BUY", "BUY", "BUY"): "SUPER BULLISH",
    ("BUY", "BUY", "SELL"): "BULLISH",
    ("BUY", "SELL", "SELL"): "SIDEWAYS",
    ("SELL", "SELL", "BUY"): "BEARISH",
    ("SELL", "SELL", "SELL"): "SUPER BEARISH",
    ("SELL", "BUY", "BUY"): "BOTTOM OUT",
    ("SELL", "BUY", "SELL"): "PROFIT BOOKING",
    ("BUY", "SELL", "BUY"): "MIXED (unmapped)",
}

_CLASSIFICATION_COLORS = {
    "SUPER BULLISH": "#7ee081",
    "BULLISH": "#2fc9b8",
    "MODERATELY BULLISH": "#2fc9b8",
    "BULLISH ACCUMULATION": "#7ee081",
    "LEAN BULLISH": "#7ee081",
    "BOTTOM OUT": "#2fc9b8",
    "SIDEWAYS": "#ffb703",
    "SIDEWAYS / NEUTRAL": "#ffb703",
    "PROFIT BOOKING": "#ffb703",
    "MODERATELY BEARISH": "#ff5722",
    "BEARISH DISTRIBUTION": "#f87171",
    "LEAN BEARISH": "#ff5722",
    "BEARISH": "#f87171",
    "SUPER BEARISH": "#f87171",
    "MIXED (unmapped)": "#8ba39b",
}

_VIX_BANDS = {
    "complacent": (0, 12, "#7ee081"),
    "normal": (12, 18, "#ffb703"),
    "elevated": (18, 25, "#ff5722"),
    "high_fear": (25, 100, "#f87171"),
}


def _get_vix() -> dict | None:
    """Fetch India VIX from Kite."""
    try:
        from data.kite_handler import KiteHandler

        if "_market_kite_handler" not in st.session_state:
            handler = KiteHandler()
            st.session_state["_market_kite_handler"] = handler
        else:
            handler = st.session_state["_market_kite_handler"]

        q = handler.get_quote("INDIA VIX")
        return {
            "ltp": q["ltp"],
            "change": q["ltp"] - q["close"],
            "change_pct": ((q["ltp"] - q["close"]) / q["close"] * 100) if q["close"] else 0,
        }
    except Exception as e:
        logger.warning(f"VIX fetch failed: {e}")
        st.session_state.pop("_market_kite_handler", None)
        return None


def _get_nifty_quote() -> dict | None:
    """Fetch Nifty 50 quote from Kite."""
    try:
        from data.kite_handler import KiteHandler

        if "_market_kite_handler" not in st.session_state:
            handler = KiteHandler()
            st.session_state["_market_kite_handler"] = handler
        else:
            handler = st.session_state["_market_kite_handler"]

        q = handler.get_quote("NIFTY 50")
        return {
            "ltp": q["ltp"],
            "change_pct": ((q["ltp"] - q["close"]) / q["close"] * 100) if q["close"] else 0,
        }
    except Exception:
        return None


def _classify_vix(vix: float) -> tuple[str, str]:
    """Classify VIX into band and color."""
    if vix < 12:
        return "Complacent", "#7ee081"
    elif vix < 18:
        return "Normal", "#ffb703"
    elif vix < 25:
        return "Elevated Fear", "#ff5722"
    else:
        return "High Fear", "#f87171"


def _get_fii_matrix_history(days: int = 20) -> list[dict]:
    """Get FII matrix history from DB (if populated)."""
    try:
        conn = sqlite3.connect(str(_DB_PATH))
        conn.row_factory = sqlite3.Row
        # Check if table exists
        tables = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='fii_matrix_daily'"
        ).fetchall()
        if not tables:
            conn.close()
            return []
        rows = conn.execute(
            "SELECT * FROM fii_matrix_daily ORDER BY date DESC LIMIT ?", (days,)
        ).fetchall()
        conn.close()
        return [dict(r) for r in rows]
    except Exception:
        return []


def _get_market_mood_history(days: int = 20) -> list[dict]:
    """Get market mood history from DB (if populated)."""
    try:
        conn = sqlite3.connect(str(_DB_PATH))
        conn.row_factory = sqlite3.Row
        tables = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='market_mood_daily'"
        ).fetchall()
        if not tables:
            conn.close()
            return []
        rows = conn.execute(
            "SELECT * FROM market_mood_daily WHERE instrument='NIFTY' ORDER BY date DESC LIMIT ?", (days,)
        ).fetchall()
        conn.close()
        return [dict(r) for r in rows]
    except Exception:
        return []


# ---------------------------------------------------------------------------
# Main Render
# ---------------------------------------------------------------------------


def _auto_fetch_if_needed():
    """Auto-run the pipeline if no data exists for today."""
    import sqlite3
    from datetime import date
    from pathlib import Path

    today_str = date.today().isoformat()
    db_path = Path(__file__).parent.parent / "journal" / "trading_journal.db"

    # Check if we already have today's data
    has_today_data = False
    try:
        conn = sqlite3.connect(str(db_path))
        conn.row_factory = sqlite3.Row
        # Check FII table
        tables = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='fii_matrix_daily'").fetchall()
        if tables:
            row = conn.execute("SELECT COUNT(*) as c FROM fii_matrix_daily WHERE date = ?", (today_str,)).fetchone()
            if row and row["c"] > 0:
                has_today_data = True
        # Also check mood table
        if not has_today_data:
            tables2 = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='market_mood_daily'").fetchall()
            if tables2:
                row2 = conn.execute("SELECT COUNT(*) as c FROM market_mood_daily WHERE date = ?", (today_str,)).fetchone()
                if row2 and row2["c"] > 0:
                    has_today_data = True
        conn.close()
    except Exception:
        pass

    if has_today_data:
        return  # Already fetched today

    # Skip if already attempted this session (avoid repeated failures)
    if st.session_state.get("_market_fetch_attempted_today") == today_str:
        return

    # Run the pipeline
    with st.spinner("Fetching market data (FII + Option Chain)..."):
        try:
            from data.market_data_pipeline import run_pipeline
            result = run_pipeline()
            st.session_state["_market_fetch_attempted_today"] = today_str

            if result.get("errors"):
                for err in result["errors"]:
                    st.caption(f"⚠️ {err}")
            if result.get("fii_result"):
                st.caption(f"✅ FII data fetched: {result['fii_result']['classification']}")
            if result.get("mood_result"):
                st.caption(f"✅ Market mood: {result['mood_result']['composite_mood']}")
        except Exception as e:
            st.session_state["_market_fetch_attempted_today"] = today_str
            st.caption(f"⚠️ Auto-fetch failed: {e}")


def render_market_direction():
    """Render the Market Direction tab."""
    st.markdown("## 🧭 Market Direction")
    st.caption("FII Positioning + Market Mood — daily market-level direction context")

    # Auto-fetch: only run if user is on this tab (check via session state)
    # Don't block page load with network calls
    if st.button("🔄 Refresh Market Data", key="refresh_market_data"):
        _auto_fetch_if_needed()

    st.markdown("")

    # ═══════════════════════════════════════════════════════
    # TOP: Live Market Pulse (VIX + Nifty)
    # ═══════════════════════════════════════════════════════
    vix_data = _get_vix()
    nifty_data = _get_nifty_quote()

    col1, col2, col3 = st.columns(3)

    with col1:
        if nifty_data:
            chg_color = "#7ee081" if nifty_data["change_pct"] >= 0 else "#f87171"
            st.markdown(
                f"<div style='background:#111b24;border-radius:8px;padding:1rem;text-align:center;'>"
                f"<div style='color:#8ba39b;font-size:0.75rem;'>NIFTY 50</div>"
                f"<div style='font-size:1.3rem;font-weight:bold;color:#eaf7ef;'>₹{nifty_data['ltp']:,.0f}</div>"
                f"<div style='color:{chg_color};'>{nifty_data['change_pct']:+.2f}%</div>"
                f"</div>",
                unsafe_allow_html=True,
            )
        else:
            st.markdown("**Nifty 50:** _unavailable_")

    with col2:
        if vix_data:
            vix_class, vix_color = _classify_vix(vix_data["ltp"])
            st.markdown(
                f"<div style='background:#111b24;border-radius:8px;padding:1rem;text-align:center;'>"
                f"<div style='color:#8ba39b;font-size:0.75rem;'>INDIA VIX</div>"
                f"<div style='font-size:1.3rem;font-weight:bold;color:{vix_color};'>{vix_data['ltp']:.1f}</div>"
                f"<div style='color:{vix_color};'>{vix_class}</div>"
                f"</div>",
                unsafe_allow_html=True,
            )
        else:
            st.markdown("**VIX:** _unavailable_")

    with col3:
        # FII Matrix today (from DB if available)
        fii_history = _get_fii_matrix_history(1)
        if fii_history:
            today_fii = fii_history[0]
            classification = today_fii.get("classification", "—")
            cls_color = _CLASSIFICATION_COLORS.get(classification, "#253340")
            st.markdown(
                f"<div style='background:#111b24;border-radius:8px;padding:1rem;text-align:center;'>"
                f"<div style='color:#8ba39b;font-size:0.75rem;'>FII SIGNAL</div>"
                f"<div style='font-size:1.1rem;font-weight:bold;color:{cls_color};'>{classification}</div>"
                f"<div style='color:#8ba39b;font-size:0.75rem;'>{today_fii.get('date', '')}</div>"
                f"</div>",
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                f"<div style='background:#111b24;border-radius:8px;padding:1rem;text-align:center;'>"
                f"<div style='color:#8ba39b;font-size:0.75rem;'>FII SIGNAL</div>"
                f"<div style='color:#253340;'>Awaiting data</div>"
                f"<div style='color:#8ba39b;font-size:0.7rem;'>Run FII fetcher post-market</div>"
                f"</div>",
                unsafe_allow_html=True,
            )

    st.markdown("")

    # ═══════════════════════════════════════════════════════
    # FII POSITIONING MATRIX
    # ═══════════════════════════════════════════════════════
    st.markdown("---")
    st.markdown("### 📊 FII Positioning Matrix")
    st.caption("Equity + Futures + Options stances → market prediction for next session")

    # FII History
    fii_history = _get_fii_matrix_history(20)
    if fii_history:
        latest = fii_history[0]
        eq_stance = latest.get("equity_stance", "—")
        fut_stance = latest.get("futures_stance", "—")
        opt_stance = latest.get("options_stance", "—")
        classification = latest.get("classification", "—")
        cls_color = _CLASSIFICATION_COLORS.get(classification, "#253340")
        eq_net = latest.get("equity_net_cr", 0)
        fut_net = latest.get("futures_net_oi_change", 0)

        # Stance colors: BUY/BULLISH = green, SELL/BEARISH = red, NEUTRAL = yellow/grey
        def _stance_color(stance):
            if stance in ("BUY", "BULLISH"):
                return "#7ee081"
            elif stance in ("SELL", "BEARISH"):
                return "#f87171"
            return "#ffb703"

        opt_display = "BULLISH" if opt_stance == "BUY" else ("BEARISH" if opt_stance == "SELL" else "NEUTRAL")
        opt_subtext = "Call Heavy / Put Write" if opt_stance == "BUY" else ("Put Heavy / Call Write" if opt_stance == "SELL" else "Hedged / Balanced")

        # Weekend check
        session_date_str = latest.get('date', '')
        weekend_tag = ""
        try:
            from datetime import datetime
            dt_val = datetime.strptime(session_date_str, "%Y-%m-%d")
            if dt_val.weekday() >= 5:  # Sat or Sun
                weekend_tag = " · 📅 Weekend Non-Trading Session (Showing Friday Close)"
        except Exception:
            pass

        # Today's stances (big, clear, institutional)
        st.markdown(
            f"<div style='background:#111b24;border-radius:8px;padding:1.2rem;margin-bottom:1rem;border:1px solid #253340;'>"
            f"<div style='display:grid;grid-template-columns:1fr 1fr 1fr;gap:1rem;text-align:center;'>"
            # Equity
            f"<div>"
            f"<div style='color:#cbd5e1;font-size:0.78rem;font-weight:600;'>Equity Cash</div>"
            f"<div style='font-size:1.8rem;font-weight:bold;color:{_stance_color(eq_stance)};'>{eq_stance}</div>"
            f"<div style='color:{_stance_color(eq_stance)};font-size:0.82rem;font-weight:600;'>₹{eq_net:,.0f} Cr</div>"
            f"</div>"
            # Futures
            f"<div>"
            f"<div style='color:#cbd5e1;font-size:0.78rem;font-weight:600;'>Futures Contract OI</div>"
            f"<div style='font-size:1.8rem;font-weight:bold;color:{_stance_color(fut_stance)};'>{fut_stance}</div>"
            f"<div style='color:{_stance_color(fut_stance)};font-size:0.82rem;font-weight:600;'>{fut_net:,.0f} Contracts Δ</div>"
            f"</div>"
            # Options
            f"<div>"
            f"<div style='color:#cbd5e1;font-size:0.78rem;font-weight:600;'>Options Positioning</div>"
            f"<div style='font-size:1.8rem;font-weight:bold;color:{_stance_color(opt_display)};'>{opt_display}</div>"
            f"<div style='color:#cbd5e1;font-size:0.78rem;'>{opt_subtext}</div>"
            f"</div>"
            f"</div>"
            # Prediction
            f"<div style='text-align:center;margin-top:1rem;padding-top:1rem;border-top:1px solid #253340;'>"
            f"<div style='color:#cbd5e1;font-size:0.78rem;font-weight:600;'>NEXT SESSION INSTITUTIONAL PREDICTION</div>"
            f"<div style='font-size:1.6rem;font-weight:bold;color:{cls_color};margin-top:4px;'>{classification}</div>"
            f"<div style='color:#8ba39b;font-size:0.75rem;margin-top:4px;'>{session_date_str}{weekend_tag}</div>"
            f"</div>"
            f"</div>",
            unsafe_allow_html=True,
        )

        # History strip (last 20 sessions)
        st.markdown("**History (last 20 sessions):**")
        chips_html = ""
        for row in reversed(fii_history):  # Oldest first
            cls = row.get("classification", "—")
            color = _CLASSIFICATION_COLORS.get(cls, "#8ba39b")
            chips_html += (
                f"<span style='display:inline-block;padding:4px 8px;margin:2px;"
                f"background:#111b24;border:1px solid {color};border-radius:4px;"
                f"font-size:0.7rem;color:{color};font-weight:bold;'>"
                f"{row.get('date', '')[-5:]}</span>"
            )
        st.markdown(f"<div style='overflow-x:auto;white-space:nowrap;'>{chips_html}</div>", unsafe_allow_html=True)

    else:
        st.info("FII data not yet populated. Opens the Market Direction tab to auto-fetch, or wait for the 7:30 PM scheduler.")

    # ═══════════════════════════════════════════════════════
    # MARKET MOOD (PCR / OI / Max Pain)
    # ═══════════════════════════════════════════════════════
    st.markdown("---")
    st.markdown("### 🌡️ Market Mood")
    st.caption("Options-derived direction: PCR, OI support/resistance, VIX regime")

    mood_history = _get_market_mood_history(20)
    if mood_history:
        latest_mood = mood_history[0]
        composite = latest_mood.get("composite_mood", "—")

        # Mood header
        mood_colors = {
            "STRONG BULLISH": "#1b5e20", "LEAN BULLISH": "#7ee081",
            "NEUTRAL-MIXED": "#ffb703", "LEAN BEARISH": "#ff5722",
            "STRONG BEARISH": "#f87171", "UNRELIABLE(high-VIX)": "#253340",
        }
        mood_color = mood_colors.get(composite, "#253340")

        st.markdown(
            f"<div style='background:#111b24;border-radius:8px;padding:1rem;display:inline-block;'>"
            f"<span style='color:#8ba39b;'>Composite Mood: </span>"
            f"<span style='font-weight:bold;font-size:1.2rem;color:{mood_color};'>{composite}</span>"
            f"</div>",
            unsafe_allow_html=True,
        )

        # Indicator strip
        col1, col2, col3, col4 = st.columns(4)
        with col1:
            pcr = latest_mood.get("pcr_oi_weekly", "—")
            st.metric("PCR (OI)", f"{pcr}" if pcr != "—" else "—")
        with col2:
            max_put = latest_mood.get("max_put_oi_strike", "—")
            st.metric("Max Put OI (Support)", f"{max_put}")
        with col3:
            max_call = latest_mood.get("max_call_oi_strike", "—")
            st.metric("Max Call OI (Resistance)", f"{max_call}")
        with col4:
            max_pain = latest_mood.get("max_pain", "—")
            st.metric("Max Pain", f"{max_pain}")

        # Mood history strip
        st.markdown("**Mood — last 20 sessions:**")
        mood_chips = ""
        for row in reversed(mood_history):
            m = row.get("composite_mood", "—")
            mc = mood_colors.get(m, "#253340")
            mood_chips += (
                f"<span style='display:inline-block;padding:3px 6px;margin:2px;"
                f"background:{mc};border-radius:4px;font-size:0.65rem;color:#eaf7ef;'>"
                f"{row.get('date', '')[-5:]}</span>"
            )
        st.markdown(f"<div style='overflow-x:auto;white-space:nowrap;'>{mood_chips}</div>", unsafe_allow_html=True)
    else:
        st.info(
            "Market Mood data not yet populated. The options pipeline runs post-market (~18:30 IST) "
            "to fetch NSE option chain data and compute PCR, OI levels, max pain."
        )
        st.caption("Once populated, you'll see: PCR + OI support/resistance + max pain + composite mood + 20-day history.")

    # ═══════════════════════════════════════════════════════
    # VIX CONTEXT
    # ═══════════════════════════════════════════════════════
    if vix_data:
        st.markdown("---")
        st.markdown("### 📈 VIX Context")
        vix = vix_data["ltp"]
        vix_class, vix_color = _classify_vix(vix)

        st.markdown(
            f"<div style='display:flex;gap:2rem;align-items:center;'>"
            f"<div>"
            f"<span style='font-size:2rem;font-weight:bold;color:{vix_color};'>{vix:.1f}</span>"
            f"<span style='color:#8ba39b;margin-left:0.5rem;'>{vix_class}</span>"
            f"</div>"
            f"<div style='color:#8ba39b;font-size:0.85rem;'>"
            f"{'✅ Signals reliable — normal volatility' if vix < 18 else '⚠️ Elevated volatility — signals may whipsaw' if vix < 25 else '🔴 HIGH FEAR — all signals UNRELIABLE, reduce size'}"
            f"</div>"
            f"</div>",
            unsafe_allow_html=True,
        )

        # VIX bands visual
        st.markdown(
            "<div style='display:flex;gap:0;margin-top:0.5rem;border-radius:4px;overflow:hidden;height:8px;'>"
            "<div style='flex:12;background:#7ee081;' title='Complacent <12'></div>"
            "<div style='flex:6;background:#ffb703;' title='Normal 12-18'></div>"
            "<div style='flex:7;background:#ff5722;' title='Elevated 18-25'></div>"
            "<div style='flex:10;background:#f87171;' title='High Fear >25'></div>"
            "</div>"
            "<div style='display:flex;gap:0;font-size:0.65rem;color:#8ba39b;'>"
            "<div style='flex:12;'>0</div>"
            "<div style='flex:6;'>12</div>"
            "<div style='flex:7;'>18</div>"
            "<div style='flex:10;'>25+</div>"
            "</div>",
            unsafe_allow_html=True,
        )

    # ═══════════════════════════════════════════════════════
    # TRADING IMPLICATIONS
    # ═══════════════════════════════════════════════════════
    st.markdown("---")
    st.markdown("### 💡 Trading Implications")

    implications = []

    if vix_data:
        vix = vix_data["ltp"]
        if vix > 25:
            implications.append("🔴 **VIX > 25** — High fear regime. All technical signals are UNRELIABLE. Reduce position sizes or stay flat.")
        elif vix > 18:
            implications.append("⚠️ **VIX elevated (18-25)** — Expect wider swings. Widen stops, reduce size.")
        elif vix < 12:
            implications.append("🟢 **VIX complacent (<12)** — Low volatility. Expect range-bound markets, tighten targets.")
        else:
            implications.append("✅ **VIX normal** — Standard trading conditions. Follow signals as usual.")

    if fii_history:
        latest_cls = fii_history[0].get("classification", "")
        if "BULLISH" in latest_cls:
            implications.append(f"🟢 **FII: {latest_cls}** — Institutional buying active. Favor long positions.")
        elif "BEARISH" in latest_cls:
            implications.append(f"🔴 **FII: {latest_cls}** — Institutional selling. Avoid new longs, tighten existing.")
        elif "BOTTOM" in latest_cls:
            implications.append(f"🔵 **FII: {latest_cls}** — Possible reversal forming. Watch for confirmation.")
        elif "PROFIT" in latest_cls:
            implications.append(f"🟠 **FII: {latest_cls}** — Institutions booking profits. Expect short-term weakness.")

    if not implications:
        implications.append("ℹ️ Connect Kite and run the FII/Mood fetchers to get market direction signals.")

    for imp in implications:
        st.markdown(imp)
