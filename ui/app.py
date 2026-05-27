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
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import streamlit as st
from dotenv import load_dotenv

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
   THEME: Zerodha Kite Dark — Clean, minimal, Indian market
   Background: #1b1b1b | Cards: #262626 | Accent: #00bcd4 (teal)
   Positive: #4caf50 | Negative: #f44336 | Text: #f5f5f5
   ═══════════════════════════════════════════════════════════════ */

/* Global */
.stApp { background: #1b1b1b; color: #f5f5f5; font-family: 'Inter', -apple-system, 'Segoe UI', Roboto, sans-serif; }
[data-testid="stMainBlockContainer"] { padding: 0.5rem 1.5rem; }

/* Top bar */
.top-bar {
    display: flex; align-items: center; gap: 1.5rem;
    padding: 0.8rem 1.5rem; background: #212121;
    border-bottom: 1px solid #333; margin: -0.5rem -1.5rem 1rem -1.5rem;
}
.top-bar .logo { font-size: 1.4rem; font-weight: 700; color: #fff; letter-spacing: -0.5px; }
.top-bar .logo span { color: #00bcd4; }
.top-bar .version { color: #757575; font-size: 0.75rem; }

/* Chips */
.chip { display: inline-block; padding: 0.35rem 0.9rem; border-radius: 4px; font-size: 0.8rem; font-weight: 600; }
.chip-green { background: #1b5e20; color: #4caf50; border: 1px solid #4caf50; }
.chip-red { background: #4a0000; color: #f44336; border: 1px solid #f44336; }
.chip-grey { background: #333; color: #e0e0e0; border: 1px solid #555; }

/* TABS */
[data-testid="stTabs"] [data-baseweb="tab-list"] { gap: 0; border-bottom: 2px solid #333; background: #212121; }
[data-testid="stTabs"] button[data-baseweb="tab"] {
    color: #bdbdbd !important; font-weight: 600 !important; font-size: 0.88rem !important;
    padding: 0.75rem 1.3rem !important; border-bottom: 3px solid transparent !important;
    background: transparent !important; transition: all 0.2s ease;
}
[data-testid="stTabs"] button[data-baseweb="tab"]:hover { color: #fff !important; background: #2a2a2a !important; }
[data-testid="stTabs"] button[aria-selected="true"] { color: #00bcd4 !important; border-bottom: 3px solid #00bcd4 !important; }

/* File uploader */
[data-testid="stFileUploader"] { border: 2px dashed #00bcd4 !important; border-radius: 8px !important; padding: 1.2rem !important; background: #262626 !important; }
[data-testid="stFileUploader"] label { color: #f5f5f5 !important; font-weight: 600 !important; }
[data-testid="stFileUploader"] small { color: #9e9e9e !important; }
[data-testid="stFileUploader"] button { background: #00bcd4 !important; color: #000 !important; font-weight: 700 !important; }

/* Buttons */
.stButton > button[kind="primary"] { background: #00bcd4 !important; color: #000 !important; font-weight: 700 !important; border: none !important; border-radius: 4px !important; }
.stButton > button[kind="primary"]:hover { background: #00acc1 !important; }
.stButton > button[kind="secondary"], .stButton > button:not([kind="primary"]) { background: #333 !important; color: #f5f5f5 !important; border: 1px solid #555 !important; font-weight: 600 !important; }
.stButton > button:not([kind="primary"]):hover { background: #444 !important; border-color: #00bcd4 !important; }

/* Headers */
h1 { color: #fff !important; font-weight: 700 !important; }
h2 { color: #f5f5f5 !important; font-weight: 700 !important; font-size: 1.3rem !important; }
h3 { color: #e0e0e0 !important; font-weight: 600 !important; font-size: 1.05rem !important; }

/* Metrics */
[data-testid="stMetricValue"] { color: #fff !important; font-weight: 700 !important; }
[data-testid="stMetricLabel"] { color: #9e9e9e !important; }

/* Alerts */
.stAlert { background: #262626 !important; border: 1px solid #333 !important; border-radius: 6px !important; }

/* Inputs */
[data-testid="stSlider"] label, [data-testid="stSelectbox"] label,
[data-testid="stTextInput"] label, [data-testid="stNumberInput"] label,
[data-testid="stDateInput"] label, [data-testid="stTextArea"] label { color: #e0e0e0 !important; }

/* Expanders */
[data-testid="stExpander"] { background: #262626 !important; border: 1px solid #333 !important; border-radius: 6px !important; }
[data-testid="stExpander"] summary { color: #f5f5f5 !important; font-weight: 600 !important; }

/* Dividers */
hr { border-color: #333 !important; }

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
nifty_chip = "□ Nifty 50 — loading"
nifty_chip_class = "chip-grey"
banknifty_chip = "□ Bank Nifty — loading"
banknifty_chip_class = "chip-grey"
vix_display = "VIX —"

try:
    if kite_connected:
        nifty_q = handler.get_quote("NIFTY 50")
        nifty_change = ((nifty_q["ltp"] - nifty_q["close"]) / nifty_q["close"]) * 100 if nifty_q["close"] else 0
        nifty_dir = "bullish" if nifty_change > 0.3 else "bearish" if nifty_change < -0.3 else "flat"
        nifty_chip = f"□ Nifty 50 — {nifty_dir}"
        nifty_chip_class = "chip-green" if nifty_dir == "bullish" else "chip-red" if nifty_dir == "bearish" else "chip-grey"

        try:
            bn_q = handler.get_quote("NIFTY BANK")
            bn_change = ((bn_q["ltp"] - bn_q["close"]) / bn_q["close"]) * 100 if bn_q["close"] else 0
            bn_dir = "bullish" if bn_change > 0.3 else "bearish" if bn_change < -0.3 else "flat"
            banknifty_chip = f"□ Bank Nifty — {bn_dir}"
            banknifty_chip_class = "chip-green" if bn_dir == "bullish" else "chip-red" if bn_dir == "bearish" else "chip-grey"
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
    <span class="chip {nifty_chip_class}">{nifty_chip}</span>
    <span class="chip {banknifty_chip_class}">{banknifty_chip}</span>
    <span class="chip chip-grey">{vix_display}</span>
    <span style="margin-left:auto; color:{kite_color};">Kite {kite_status}</span>
</div>
""", unsafe_allow_html=True)

# ---------------------------------------------------------------------------
# Tabs
# ---------------------------------------------------------------------------

take_count = sum(1 for r in st.session_state.scan_results.values() if r.get("verdict") == "TAKE TRADE")
wait_count = sum(1 for r in st.session_state.scan_results.values() if r.get("verdict") == "WAIT")
scanner_count = len(st.session_state.scan_results)

tab_labels = [
    "Watchlist",
    f"Scanner {'❽' if scanner_count else ''}",
    f"Take trade {'❺' if take_count else ''}",
    f"Wait {'❸' if wait_count else ''}",
    "Journal",
    "Position sizing",
    "Reports",
    "📊 Live Monitor",
]

tabs = st.tabs(tab_labels)

with tabs[0]:
    from ui.watchlist_tab import render_watchlist
    render_watchlist()

with tabs[1]:
    from ui.scanner_tab import render_scanner
    render_scanner()

with tabs[2]:
    from ui.watchlist_tab import render_take_trade_tab
    render_take_trade_tab()

with tabs[3]:
    from ui.watchlist_tab import render_wait_tab
    render_wait_tab()

with tabs[4]:
    from ui.journal_tab import render_journal
    render_journal()

with tabs[5]:
    from ui.position_sizing_tab import render_position_sizing
    render_position_sizing()

with tabs[6]:
    from ui.reports_tab import render_reports
    render_reports()

with tabs[7]:
    from ui.live_monitor_tab import render_live_monitor
    render_live_monitor()
