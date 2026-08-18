"""
Trading Analysis App v4 — Main Streamlit entry point.

Run with: streamlit run ui/app.py

Layout matches the TradeAI v4.0 design:
- Top bar: Logo, Nifty/BankNifty chips, VIX, Kite status
- Tabs with badge counts
- Main content (left 75%) + Sidebar (right 25%)
- Market context banner
- Summary cards
- Watchlist table with sparklines
"""

import sys
import time as _time
from datetime import datetime, time as dt_time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import streamlit as st
from dotenv import load_dotenv
from streamlit_autorefresh import st_autorefresh

load_dotenv()

# ---------------------------------------------------------------------------
# Page config
# ---------------------------------------------------------------------------

st.set_page_config(
    page_title="TradeAI v4.0",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# ---------------------------------------------------------------------------
# CSS — Dark trading terminal matching the reference design
# ---------------------------------------------------------------------------

st.markdown("""
<style>
/* ═══════════════════════════════════════════════════════════════
   THEME: Slate Terminal — Dark utility palette for trading terminal
   Background: #0a0f14 | Surface: #111b24 | Text: #eaf7ef
   Primary: #7ee081 | Secondary: #2fc9b8 | Accent: #ffb703
   Positive: #7ee081 | Negative: #f87171 | Muted: #8ba39b
   Border: #253340
   ═══════════════════════════════════════════════════════════════ */

/* Global */
.stApp { background: #0a0f14; color: #eaf7ef; font-family: 'Inter', -apple-system, 'Segoe UI', Roboto, sans-serif; }
[data-testid="stMainBlockContainer"] { padding: 0.5rem 1.5rem; }

/* Force consistent font across all elements */
.stApp h1, .stApp h2, .stApp h3, .stApp h4 {
    font-family: 'Inter', -apple-system, 'Segoe UI', Roboto, sans-serif !important;
    letter-spacing: -0.3px;
    color: #eaf7ef;
}

/* Top bar */
.top-bar {
    display: flex; align-items: center; gap: 1.5rem;
    padding: 0.8rem 1.5rem; background: #111b24;
    border-bottom: 1px solid #253340; margin: -0.5rem -1.5rem 1rem -1.5rem;
}
.top-bar .logo { font-size: 1.4rem; font-weight: 700; color: #eaf7ef; letter-spacing: -0.5px; }
.top-bar .logo span { color: #7ee081; }
.top-bar .version { color: #8ba39b; font-size: 0.75rem; }

/* Chips */
.chip { display: inline-block; padding: 0.35rem 0.9rem; border-radius: 4px; font-size: 0.8rem; font-weight: 600; }
.chip-green { background: #112e1a; color: #7ee081; border: 1px solid #7ee081; }
.chip-red { background: #2a1010; color: #f87171; border: 1px solid #f87171; }
.chip-grey { background: #111b24; color: #eaf7ef; border: 1px solid #253340; }

/* TABS */
[data-testid="stTabs"] [data-baseweb="tab-list"] { gap: 0; border-bottom: 2px solid #253340; background: #111b24; }
[data-testid="stTabs"] button[data-baseweb="tab"] {
    color: #8ba39b !important; font-weight: 600 !important; font-size: 0.88rem !important;
    padding: 0.75rem 1.3rem !important; border-bottom: 3px solid transparent !important;
    background: transparent !important; transition: all 0.2s ease;
}
[data-testid="stTabs"] button[data-baseweb="tab"]:hover { color: #eaf7ef !important; background: #1a2a36 !important; }
[data-testid="stTabs"] button[aria-selected="true"] { color: #7ee081 !important; border-bottom: 3px solid #7ee081 !important; }

/* File uploader */
[data-testid="stFileUploader"] { border: 2px dashed #2fc9b8 !important; border-radius: 8px !important; padding: 1.2rem !important; background: #111b24 !important; }
[data-testid="stFileUploader"] label { color: #eaf7ef !important; font-weight: 600 !important; }
[data-testid="stFileUploader"] small { color: #8ba39b !important; }
[data-testid="stFileUploader"] button { background: #2fc9b8 !important; color: #0a0f14 !important; font-weight: 700 !important; }

/* Buttons */
.stButton > button[kind="primary"] { background: #7ee081 !important; color: #0a0f14 !important; font-weight: 700 !important; border: none !important; border-radius: 4px !important; }
.stButton > button[kind="primary"]:hover { background: #6bd06e !important; }
.stButton > button[kind="secondary"], .stButton > button:not([kind="primary"]) { background: #111b24 !important; color: #eaf7ef !important; border: 1px solid #253340 !important; font-weight: 600 !important; }
.stButton > button:not([kind="primary"]):hover { background: #1a2a36 !important; border-color: #7ee081 !important; }

/* Headers */
h1 { color: #eaf7ef !important; font-weight: 700 !important; }
h2 { color: #eaf7ef !important; font-weight: 700 !important; font-size: 1.3rem !important; }
h3 { color: #eaf7ef !important; font-weight: 600 !important; font-size: 1.05rem !important; }

/* Metrics */
[data-testid="stMetricValue"] { color: #eaf7ef !important; font-weight: 700 !important; }
[data-testid="stMetricLabel"] { color: #8ba39b !important; }

/* Alerts */
.stAlert { background: #111b24 !important; border: 1px solid #253340 !important; border-radius: 6px !important; }

/* Inputs */
[data-testid="stSlider"] label, [data-testid="stSelectbox"] label,
[data-testid="stTextInput"] label, [data-testid="stNumberInput"] label,
[data-testid="stDateInput"] label, [data-testid="stTextArea"] label { color: #eaf7ef !important; }

/* Expanders */
[data-testid="stExpander"] { background: #111b24 !important; border: 1px solid #253340 !important; border-radius: 6px !important; }
[data-testid="stExpander"] summary { color: #eaf7ef !important; font-weight: 600 !important; }

/* Dividers */
hr { border-color: #253340 !important; }

/* Hide streamlit chrome */
#MainMenu { visibility: hidden; }
footer { visibility: hidden; }
[data-testid="stToolbar"] { display: none; }
[data-testid="stDecoration"] { display: none; }
header[data-testid="stHeader"] { display: none; }
</style>
""", unsafe_allow_html=True)

# ---------------------------------------------------------------------------
# Session state defaults
# ---------------------------------------------------------------------------

if "scan_results" not in st.session_state:
    st.session_state.scan_results = {}
if "sonnet_results" not in st.session_state:
    st.session_state.sonnet_results = {}

# ---------------------------------------------------------------------------
# Top bar
# ---------------------------------------------------------------------------

# Check Kite status
kite_connected = False
try:
    from data.kite_handler import KiteHandler
    handler = KiteHandler()
    kite_connected = handler.is_authenticated()
except Exception:
    pass

kite_status = "connected" if kite_connected else "disconnected"
kite_color = "#4ade80" if kite_connected else "#f87171"

# Fetch live market data for top bar
nifty_chip = "NIFTY — loading"
nifty_chip_class = "chip-grey"
nifty_price = ""
banknifty_chip = "BANKNIFTY — loading"
banknifty_chip_class = "chip-grey"
vix_display = "VIX —"
market_state = "MARKET CLOSED · closing prices" if not (dt_time(9, 15) <= datetime.now().time() <= dt_time(15, 30)) else "LIVE"
market_state_color = "#888" if "CLOSED" in market_state else "#4caf50"

try:
    if kite_connected:
        nifty_q = handler.get_quote("NIFTY 50")
        nifty_change = ((nifty_q["ltp"] - nifty_q["close"]) / nifty_q["close"]) * 100 if nifty_q["close"] else 0
        nifty_price = f"NIFTY {nifty_q['ltp']:,.2f} {nifty_change:+.2f}%"
        nifty_chip_class = "chip-green" if nifty_change > 0.3 else "chip-red" if nifty_change < -0.3 else "chip-grey"

        try:
            bn_q = handler.get_quote("NIFTY BANK")
            bn_change = ((bn_q["ltp"] - bn_q["close"]) / bn_q["close"]) * 100 if bn_q["close"] else 0
            banknifty_chip = f"BANKNIFTY {bn_q['ltp']:,.0f} {bn_change:+.2f}%"
            banknifty_chip_class = "chip-green" if bn_change > 0.3 else "chip-red" if bn_change < -0.3 else "chip-grey"
        except Exception:
            pass

        try:
            vix_q = handler.get_quote("INDIA VIX")
            vix_display = f"VIX {vix_q['ltp']:.1f}"
        except Exception:
            pass
except Exception:
    pass

st.markdown(f"""
<div class="top-bar">
    <div><span class="logo">Trade<span>AI</span></span><br><span class="version">v4.0</span></div>
    <span class="chip {nifty_chip_class}">{nifty_price if nifty_price else nifty_chip}</span>
    <span class="chip {banknifty_chip_class}">{banknifty_chip}</span>
    <span class="chip chip-grey">{vix_display}</span>
    <span style="color:{market_state_color};font-size:0.75rem;margin-left:0.5rem;">{market_state}</span>
    <span style="color:#888;font-size:0.75rem;">{datetime.now().strftime('%H:%M')}</span>
    <span style="margin-left:auto; color:{kite_color};">Kite</span>
</div>
""", unsafe_allow_html=True)

# ---------------------------------------------------------------------------
# Tabs
# ---------------------------------------------------------------------------

take_count = sum(1 for r in st.session_state.scan_results.values() if r.get("verdict") == "TAKE TRADE")
wait_count = sum(1 for r in st.session_state.scan_results.values() if r.get("verdict") == "WAIT")
act_count = take_count + wait_count

tab_labels = [
    f"Watchlist {len(st.session_state.get('scan_results', {}))}".strip(),
    "Scanner",
    f"Act {act_count}" if act_count else "Act",
    "Market",
    "Charts",
    "Journal",
    "Reports",
    "🔬 Intelligence",
]

tabs = st.tabs(tab_labels)

with tabs[0]:
    from ui.watchlist_tab import render_watchlist
    render_watchlist()

with tabs[1]:
    from ui.scanner_tab import render_scanner
    render_scanner()

with tabs[2]:
    from ui.watchlist_tab import render_act_tab
    render_act_tab()

with tabs[3]:
    # Market tab: Sector Rotation + Market Direction combined
    from ui.sector_tab import render_sector_analysis
    from ui.market_tab import render_market_direction
    market_section = st.radio(
        "Section",
        ["Sector Rotation", "FII & Mood"],
        horizontal=True,
        key="market_section",
        label_visibility="collapsed",
    )
    if market_section == "Sector Rotation":
        render_sector_analysis()
    else:
        render_market_direction()

with tabs[4]:
    from ui.charts_tab import render_charts_tab
    render_charts_tab()

with tabs[5]:
    from ui.journal_tab import render_journal
    render_journal()

with tabs[6]:
    from ui.reports_tab import render_reports
    render_reports()

with tabs[7]:
    from ui.intelligence_tab import render_intelligence_tab
    render_intelligence_tab()

# ---------------------------------------------------------------------------
# Auto-refresh every 30 seconds during market hours (9:15 AM - 3:30 PM)
# Also checks Telegram alerts on every refresh regardless of active tab
# ---------------------------------------------------------------------------

_REFRESH_INTERVAL = 30  # seconds

def _market_open():
    return dt_time(9, 15) <= datetime.now().time() <= dt_time(15, 30)

# Check Telegram alerts for open positions (runs on EVERY page load, any tab)
if _market_open():
    try:
        from journal.journal_db import get_open_trades
        from scanner.scan_history import get_sonnet_watchlist
        from data.kite_handler import KiteHandler
        from alerts.telegram_bot import send_message, is_configured
        from alerts.event_alerts import format_sl_alert, format_target_alert, format_entry_alert, EntryAlert

        if is_configured():
            _alert_handler = KiteHandler()

            # ─── ALERT GROUP 1: Open positions (journal trades) ───
            _open_trades = get_open_trades()
            for _trade in _open_trades:
                _sym = _trade["symbol"]
                _sl = _trade["sl"]
                _t1 = _trade["t1"]
                _t2 = _trade.get("t2")

                try:
                    _q = _alert_handler.get_quote(_sym)
                    _cmp = _q["ltp"]
                    _entry_price = _trade.get("entry_price", 0)

                    if _cmp <= _sl and f"_alerted_sl_{_sym}" not in st.session_state:
                        send_message(format_sl_alert(_sym, _cmp, _sl))
                        st.session_state[f"_alerted_sl_{_sym}"] = True

                    elif _cmp >= _t1 and f"_alerted_t1_{_sym}" not in st.session_state:
                        send_message(format_target_alert(_sym, _cmp, "T1", _t1, _t2, _entry_price))
                        st.session_state[f"_alerted_t1_{_sym}"] = True

                    elif _t2 and _cmp >= _t2 and f"_alerted_t2_{_sym}" not in st.session_state:
                        send_message(format_target_alert(_sym, _cmp, "T2", _t2, entry_price=_entry_price))
                        st.session_state[f"_alerted_t2_{_sym}"] = True
                except Exception:
                    pass

            # ─── ALERT GROUP 2: Watchlist pool (Sonnet stocks not yet traded) ───
            _journal_symbols = {t["symbol"] for t in _open_trades}
            _watchlist = get_sonnet_watchlist()

            for _w in _watchlist:
                _sym = _w["symbol"]
                if _sym in _journal_symbols:
                    continue  # Already tracked as open position

                _entry = _w.get("entry")
                _sl = _w.get("sl")
                _t1 = _w.get("t1")
                _t2 = _w.get("t2")

                if not _entry or not _sl:
                    continue

                try:
                    _q = _alert_handler.get_quote(_sym)
                    _cmp = _q["ltp"]

                    # Entry zone alert (within 0.5% of entry)
                    if _entry and abs(_cmp - _entry) / _entry * 100 <= 0.5:
                        if f"_alerted_entry_{_sym}" not in st.session_state:
                            _upside_pct = ((float(_t1) - float(_entry)) / float(_entry) * 100) if _t1 and _entry else 0
                            msg = (f"📈 ENTRY ZONE — {_sym}\n"
                                   f"CMP ₹{_cmp:.0f} → Entry ₹{_entry:.0f}\n"
                                   f"T1 ₹{_t1:.0f} ({_upside_pct:.1f}% upside)\n"
                                   f"Sonnet score: {_w.get('score', '?')}/10")
                            send_message(msg)
                            st.session_state[f"_alerted_entry_{_sym}"] = True

                    # SL breach (thesis invalidated)
                    elif _cmp <= _sl and f"_alerted_wl_sl_{_sym}" not in st.session_state:
                        msg = (f"🔴 WATCHLIST SL — {_sym}\n"
                               f"CMP ₹{_cmp:.0f} below SL ₹{_sl:.0f}\n"
                               f"Thesis invalidated — remove from watchlist")
                        send_message(msg)
                        st.session_state[f"_alerted_wl_sl_{_sym}"] = True

                    # T1 hit (without entering — missed opportunity)
                    elif _t1 and _cmp >= _t1 and f"_alerted_wl_t1_{_sym}" not in st.session_state:
                        _upside_pct = ((float(_t1) - float(_entry)) / float(_entry) * 100) if _entry else 0
                        msg = (f"🎯 WATCHLIST T1 — {_sym}\n"
                               f"CMP ₹{_cmp:.0f} hit T1 ₹{_t1:.0f} ({_upside_pct:.1f}% from entry)\n"
                               f"Stock moved without entry")
                        send_message(msg)
                        st.session_state[f"_alerted_wl_t1_{_sym}"] = True
                except Exception:
                    pass
    except Exception:
        pass

# Auto-refresh trigger (client-side JavaScript timer — works even without interaction)
if _market_open():
    st_autorefresh(interval=30_000, limit=None, key="live_refresh")
