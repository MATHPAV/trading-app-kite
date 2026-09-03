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

import os
import sys
import time as _time
from datetime import datetime, time as dt_time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import streamlit as st
import logging
from logging.handlers import RotatingFileHandler
from dotenv import load_dotenv
from streamlit_autorefresh import st_autorefresh

load_dotenv(override=True)

# Helper: Load setting from st.secrets (Streamlit Cloud) or os.getenv (.env)
def get_secret(key: str, default: str = "") -> str:
    try:
        if hasattr(st, "secrets") and key in st.secrets:
            return str(st.secrets[key]).strip()
    except Exception:
        pass
    return os.getenv(key, default).strip()

# Sync st.secrets into os.environ for backend modules
try:
    if hasattr(st, "secrets"):
        for k, v in st.secrets.items():
            if isinstance(v, (str, int, float)):
                os.environ[str(k)] = str(v)
except Exception:
    pass

# Configure root logger with persistent file output in logs/
_log_dir = Path(__file__).parent.parent / "logs"
_log_dir.mkdir(exist_ok=True)
_log_file = _log_dir / "app.log"
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        RotatingFileHandler(_log_file, maxBytes=10 * 1024 * 1024, backupCount=5, encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ],
)


# ---------------------------------------------------------------------------
# Security & Authentication
# ---------------------------------------------------------------------------
# Security & Authentication (12-Hour Session Expiration)
# ---------------------------------------------------------------------------
APP_PASSWORD = get_secret("APP_PASSWORD", "tradeai2026")
SESSION_TIMEOUT_HOURS = 12
SESSION_TIMEOUT_SECONDS = SESSION_TIMEOUT_HOURS * 3600

if "authenticated" not in st.session_state:
    st.session_state.authenticated = False
if "login_timestamp" not in st.session_state:
    st.session_state.login_timestamp = 0

# Check 12-hour session timeout
if st.session_state.authenticated:
    now_ts = _time.time()
    login_ts = st.session_state.get("login_timestamp", 0)
    if login_ts > 0 and (now_ts - login_ts) >= SESSION_TIMEOUT_SECONDS:
        st.session_state.authenticated = False
        st.session_state.login_timestamp = 0
        st.warning("🔒 Your 12-hour terminal session has expired for security. Please sign in again.")
        st.rerun()

def render_login_screen():
    st.markdown("""
    <div style='max-width:460px;margin:60px auto 20px auto;background:#111b24;border:1px solid #253340;border-radius:12px;padding:32px;box-shadow:0 8px 32px rgba(0,0,0,0.5);text-align:center;'>
        <div style='font-family:Outfit,sans-serif;font-size:2.2rem;font-weight:700;color:#ffffff;margin-bottom:6px;'>Trade<span style='color:#7ee081;'>AI</span> <span style='font-size:1rem;color:#cbd5e1;'>v4.0</span></div>
        <div style='color:#cbd5e1;font-size:0.88rem;margin-bottom:24px;line-height:1.5;'>Institutional Trading Terminal & AI Strategy Analytics</div>
    </div>
    """, unsafe_allow_html=True)
    
    col1, col2, col3 = st.columns([1, 2, 1])
    with col2:
        pwd_input = st.text_input("Enter Passcode to Access Terminal", type="password", key="login_pwd")
        if st.button("🔓 Unlock Terminal", type="primary", use_container_width=True):
            if pwd_input == APP_PASSWORD:
                st.session_state.authenticated = True
                st.session_state.login_timestamp = _time.time()
                st.success("✅ Access Granted! Loading terminal...")
                _time.sleep(0.5)
                st.rerun()
            else:
                st.error("❌ Invalid Passcode. Access Denied.")
        st.caption("🔒 12-Hour Encrypted Session · Auto-Logout Enabled")

# ---------------------------------------------------------------------------
# Page config
# ---------------------------------------------------------------------------

st.set_page_config(
    page_title="TradeAI v4.0",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="collapsed",
)

if not st.session_state.authenticated:
    render_login_screen()
    st.stop()

# ---------------------------------------------------------------------------
# CSS — Dark trading terminal matching the reference design
# ---------------------------------------------------------------------------

st.markdown("""
<style>
/* ═══════════════════════════════════════════════════════════════
   THEME: Glassmorphic Dark Slate Terminal
   Background: #0a0f14 | Surface: #111b24 | Text: #eaf7ef
   Primary Accent: #7ee081 | Secondary: #2fc9b8 | Warning: #ffb703 | Alert: #f87171
   Border: #253340 | Glass Blur: 12px
   ═══════════════════════════════════════════════════════════════ */

@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Outfit:wght@500;600;700&display=swap');

/* Global Reset & Base */
.stApp {
    background: #0a0f14;
    color: #f8fafc;
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
}
[data-testid="stMainBlockContainer"] {
    padding: 0.5rem 1.5rem 2rem 1.5rem;
}

/* ═══════════════════════════════════════════════════════════════
   STREAMLIT EXPANDER & THESIS RIBBON OVERRIDES (Fix White Ribbon)
   ═══════════════════════════════════════════════════════════════ */
[data-testid="stExpander"], details {
    background-color: #111b24 !important;
    border: 1px solid #253340 !important;
    border-radius: 8px !important;
    color: #eaf7ef !important;
    box-shadow: 0 4px 16px rgba(0,0,0,0.4) !important;
}
[data-testid="stExpander"] summary, details summary {
    background-color: #15222e !important;
    color: #7ee081 !important;
    border-bottom: 1px solid #253340 !important;
    font-weight: 600 !important;
    padding: 10px 14px !important;
    font-size: 0.9rem !important;
}
[data-testid="stExpanderDetails"], details > div {
    background-color: #111b24 !important;
    color: #eaf7ef !important;
    padding: 14px !important;
}
[data-testid="stExpander"] p, [data-testid="stExpander"] span, details p, details span, details div {
    color: #eaf7ef !important;
    background-color: transparent !important;
}

/* ═══════════════════════════════════════════════════════════════
   HIGH-CONTRAST TYPOGRAPHY & METRICS OVERRIDES
   ═══════════════════════════════════════════════════════════════ */
.stApp p, .stApp span, .stApp label, .stMarkdown p {
    color: #f8fafc !important;
}

/* Built-in Streamlit Metrics High Contrast */
[data-testid="stMetricValue"] {
    color: #ffffff !important;
    font-weight: 700 !important;
    font-size: 1.45rem !important;
    letter-spacing: -0.3px !important;
    text-shadow: 0 0 10px rgba(255, 255, 255, 0.2) !important;
}
[data-testid="stMetricLabel"] {
    color: #cbd5e1 !important;
    font-weight: 600 !important;
    font-size: 0.85rem !important;
    text-transform: uppercase !important;
    letter-spacing: 0.5px !important;
}
[data-testid="stMetricDelta"] {
    font-weight: 700 !important;
}

/* Captions and Secondary Muted Text */
.stCaption, [data-testid="stCaptionContainer"], small, .version {
    color: #cbd5e1 !important;
    font-weight: 500 !important;
}

/* Glassmorphic Top Bar */
.top-bar {
    position: sticky;
    top: 0;
    z-index: 999;
    display: flex;
    align-items: center;
    gap: 1.2rem;
    padding: 0.8rem 1.5rem;
    background: rgba(17, 27, 36, 0.85);
    backdrop-filter: blur(12px);
    -webkit-backdrop-filter: blur(12px);
    border-bottom: 1px solid rgba(37, 51, 64, 0.8);
    margin: -0.5rem -1.5rem 1.2rem -1.5rem;
    box-shadow: 0 4px 20px rgba(0, 0, 0, 0.4);
}
.top-bar .logo {
    font-family: 'Outfit', sans-serif;
    font-size: 1.45rem;
    font-weight: 700;
    color: #ffffff;
    letter-spacing: -0.5px;
}
.top-bar .logo span {
    color: #7ee081;
    text-shadow: 0 0 10px rgba(126, 224, 129, 0.4);
}
.top-bar .version {
    color: #cbd5e1;
    font-size: 0.72rem;
    font-weight: 500;
}

/* Pulsating Animation for Telemetry Badges */
@keyframes pulse_glow {
    0% { opacity: 0.7; transform: scale(1); }
    50% { opacity: 1; transform: scale(1.05); filter: drop-shadow(0 0 6px rgba(126, 224, 129, 0.6)); }
    100% { opacity: 0.7; transform: scale(1); }
}

.pulsating-dot {
    display: inline-block;
    width: 8px;
    height: 8px;
    border-radius: 50%;
    margin-right: 6px;
    animation: pulse_glow 2s infinite ease-in-out;
}
.pulsating-green { background: #7ee081; box-shadow: 0 0 8px #7ee081; }
.pulsating-yellow { background: #ffb703; box-shadow: 0 0 8px #ffb703; }
.pulsating-blue { background: #2fc9b8; box-shadow: 0 0 8px #2fc9b8; }

/* Chips & Badges */
.chip {
    display: inline-flex;
    align-items: center;
    padding: 0.35rem 0.85rem;
    border-radius: 6px;
    font-size: 0.80rem;
    font-weight: 600;
    transition: all 0.2s ease-in-out;
}
.chip:hover {
    transform: translateY(-1px);
}
.chip-green {
    background: rgba(17, 46, 26, 0.85);
    color: #7ee081;
    border: 1px solid rgba(126, 224, 129, 0.4);
    box-shadow: 0 2px 8px rgba(126, 224, 129, 0.15);
}
.chip-red {
    background: rgba(42, 16, 16, 0.85);
    color: #f87171;
    border: 1px solid rgba(248, 113, 113, 0.4);
    box-shadow: 0 2px 8px rgba(248, 113, 113, 0.15);
}
.chip-grey {
    background: rgba(26, 42, 54, 0.85);
    color: #ffffff;
    border: 1px solid #253340;
}
.telemetry-pill {
    background: rgba(17, 27, 36, 0.9);
    border: 1px solid #253340;
    padding: 0.35rem 0.85rem;
    border-radius: 20px;
    font-size: 0.76rem;
    color: #ffffff;
    display: inline-flex;
    align-items: center;
}

/* Tabs Styling */
[data-testid="stTabs"] [data-baseweb="tab-list"] {
    gap: 0;
    border-bottom: 2px solid #253340;
    background: #111b24;
    border-radius: 6px 6px 0 0;
}
[data-testid="stTabs"] button[data-baseweb="tab"] {
    color: #cbd5e1 !important;
    font-weight: 600 !important;
    font-size: 0.88rem !important;
    padding: 0.75rem 1.3rem !important;
    border-bottom: 3px solid transparent !important;
    background: transparent !important;
    transition: all 0.25s ease-in-out;
}
[data-testid="stTabs"] button[data-baseweb="tab"]:hover {
    color: #ffffff !important;
    background: rgba(26, 42, 54, 0.6) !important;
}
[data-testid="stTabs"] button[aria-selected="true"] {
    color: #7ee081 !important;
    border-bottom: 3px solid #7ee081 !important;
    background: rgba(17, 46, 26, 0.3) !important;
    text-shadow: 0 0 8px rgba(126, 224, 129, 0.3);
}

/* Cards & Elevation */
.glass-card {
    background: #111b24;
    border: 1px solid #253340;
    border-radius: 8px;
    padding: 16px;
    margin-bottom: 14px;
    transition: all 0.25s ease-in-out;
}
.glass-card:hover {
    transform: translateY(-2px);
    box-shadow: 0 8px 24px rgba(0, 0, 0, 0.4);
    border-color: #384d61;
}

/* Buttons */
.stButton > button[kind="primary"] {
    background: linear-gradient(135deg, #7ee081 0%, #5acb5e 100%) !important;
    color: #0a0f14 !important;
    font-weight: 700 !important;
    border: none !important;
    border-radius: 6px !important;
    box-shadow: 0 4px 12px rgba(126, 224, 129, 0.25) !important;
    transition: all 0.2s ease-in-out !important;
}
.stButton > button[kind="primary"]:hover,
.stButton > button[kind="primary"]:focus,
.stButton > button[kind="primary"]:active {
    background: linear-gradient(135deg, #95f098 0%, #68d66c 100%) !important;
    color: #0a0f14 !important;
    box-shadow: 0 6px 16px rgba(126, 224, 129, 0.4) !important;
}
.stButton > button:not([kind="primary"]) {
    background: #111b24 !important;
    color: #ffffff !important;
    border: 1px solid #253340 !important;
    font-weight: 600 !important;
    border-radius: 6px !important;
    transition: all 0.2s ease-in-out !important;
}
.stButton > button:not([kind="primary"]):hover,
.stButton > button:not([kind="primary"]):focus,
.stButton > button:not([kind="primary"]):active {
    background: #1a2a36 !important;
    border-color: #7ee081 !important;
    color: #7ee081 !important;
    box-shadow: 0 2px 10px rgba(126, 224, 129, 0.2) !important;
}

/* Top Bar Logout Button Custom Styling — Dark Red Glass Pill (No White Background) */
button[key="btn_logout_topbar"],
button[key="btn_manual_logout_session"] {
    background: rgba(42, 16, 16, 0.85) !important;
    color: #f87171 !important;
    border: 1px solid rgba(248, 113, 113, 0.5) !important;
    border-radius: 6px !important;
    font-weight: 600 !important;
}
button[key="btn_logout_topbar"]:hover,
button[key="btn_logout_topbar"]:focus,
button[key="btn_logout_topbar"]:active,
button[key="btn_manual_logout_session"]:hover,
button[key="btn_manual_logout_session"]:focus,
button[key="btn_manual_logout_session"]:active {
    background: rgba(70, 20, 20, 0.95) !important;
    color: #ffaaaa !important;
    border-color: #f87171 !important;
    box-shadow: 0 0 12px rgba(248, 113, 113, 0.4) !important;
}

/* Custom Scrollbar */
::-webkit-scrollbar {
    width: 6px;
    height: 6px;
}
::-webkit-scrollbar-track {
    background: #0a0f14;
}
::-webkit-scrollbar-thumb {
    background: #253340;
    border-radius: 3px;
}
::-webkit-scrollbar-thumb:hover {
    background: #384d61;
}

/* Hide Streamlit chrome */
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

# Auto-hydrate scan results from DB on page load / refresh if session state is empty
if not st.session_state.scan_results:
    try:
        from scanner.scan_history import get_sonnet_watchlist
        import json
        wl = get_sonnet_watchlist()
        if wl:
            loaded_scan = {}
            loaded_sonnet = {}
            for w in wl:
                sym = w["symbol"]
                loaded_scan[sym] = {
                    "symbol": sym,
                    "score": w["score"],
                    "verdict": w["verdict"],
                    "pattern": w.get("pattern", ""),
                    "entry": w.get("entry"),
                    "sl": w.get("sl"),
                    "t1": w.get("t1"),
                    "t2": w.get("t2"),
                    "days_ago": w.get("days_ago", 0),
                    "created_at": w.get("created_at"),
                }
                if w.get("sonnet_result"):
                    try:
                        s_data = json.loads(w["sonnet_result"]) if isinstance(w["sonnet_result"], str) else w["sonnet_result"]
                        loaded_sonnet[sym] = s_data
                    except Exception:
                        pass
            st.session_state.scan_results = loaded_scan
            if not st.session_state.sonnet_results:
                st.session_state.sonnet_results = loaded_sonnet
    except Exception:
        pass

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
kite_color = "#7ee081" if kite_connected else "#f87171"

# Fetch live market data for top bar
from utils.time_utils import is_market_open, get_ist_now

nifty_chip = "NIFTY — loading"
nifty_chip_class = "chip-grey"
nifty_price = ""
banknifty_chip = "BANKNIFTY — loading"
banknifty_chip_class = "chip-grey"
vix_display = "VIX —"
market_state = "MARKET CLOSED" if not is_market_open() else "LIVE STREAM"
market_state_color = "#8ba39b" if "CLOSED" in market_state else "#7ee081"

try:
    if kite_connected:
        nifty_q = handler.get_quote("NIFTY 50")
        if nifty_q and "ltp" in nifty_q:
            ltp = nifty_q["ltp"]
            close = nifty_q.get("close") or ltp
            chg = ((ltp - close) / close * 100) if close else 0.0
            nifty_price = f"NIFTY {ltp:,.2f} ({chg:+.2f}%)"
            nifty_chip_class = "chip-green" if chg >= 0 else "chip-red"
        
        bank_q = handler.get_quote("NIFTY BANK")
        if bank_q and "ltp" in bank_q:
            ltp = bank_q["ltp"]
            close = bank_q.get("close") or ltp
            chg = ((ltp - close) / close * 100) if close else 0.0
            banknifty_chip = f"BANKNIFTY {ltp:,.2f} ({chg:+.2f}%)"
            banknifty_chip_class = "chip-green" if chg >= 0 else "chip-red"

        vix_q = handler.get_quote("INDIA VIX")
        if vix_q and "ltp" in vix_q:
            ltp = vix_q["ltp"]
            close = vix_q.get("close") or ltp
            chg = ((ltp - close) / close * 100) if close else 0.0
            vix_display = f"VIX {ltp:.2f} ({chg:+.2f}%)"
except Exception:
    pass

top_bar_html = f"""<div class="top-bar">
<div><span class="logo">Trade<span>AI</span></span> <span class="version">v4.0</span></div>
<span class="chip {nifty_chip_class}">{nifty_price if nifty_price else nifty_chip}</span>
<span class="chip {banknifty_chip_class}">{banknifty_chip}</span>
<span class="chip chip-grey">{vix_display}</span>
<span style="color:{market_state_color};font-size:0.75rem;font-weight:600;margin-left:0.2rem;">{market_state}</span>
<div style="margin-left:auto; display:flex; gap:0.6rem; align-items:center;">
<span class="telemetry-pill"><span class="pulsating-dot pulsating-green"></span> Kite Stream: <b>{kite_status.upper()}</b></span>
<span class="telemetry-pill"><span class="pulsating-dot pulsating-yellow"></span> <b>6 Risk Gates Active</b></span>
</div>
</div>"""

col_top_left, col_top_right = st.columns([14, 1])
with col_top_left:
    st.markdown(top_bar_html, unsafe_allow_html=True)
with col_top_right:
    if st.button("🔒 Logout", key="btn_logout_topbar", use_container_width=True, help="Sign out of terminal session"):
        st.session_state.authenticated = False
        st.session_state.login_timestamp = 0
        st.rerun()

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
    "🔑 Session",
]

tabs = st.tabs(tab_labels)

with tabs[0]:
    try:
        from ui.watchlist_tab import render_watchlist
        render_watchlist()
    except Exception as exc:
        st.error(f"Error loading Watchlist: {exc}")

with tabs[1]:
    try:
        from ui.scanner_tab import render_scanner
        render_scanner()
    except Exception as exc:
        st.error(f"Error loading Scanner: {exc}")

with tabs[2]:
    try:
        from ui.watchlist_tab import render_act_tab
        render_act_tab()
    except Exception as exc:
        st.error(f"Error loading Act tab: {exc}")

with tabs[3]:
    try:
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
    except Exception as exc:
        st.error(f"Error loading Market: {exc}")

with tabs[4]:
    try:
        from ui.charts_tab import render_charts_tab
        render_charts_tab()
    except Exception as exc:
        st.error(f"Error loading Charts: {exc}")

with tabs[5]:
    try:
        from ui.journal_tab import render_journal
        render_journal()
    except Exception as exc:
        st.error(f"Error loading Journal: {exc}")

with tabs[6]:
    try:
        from ui.reports_tab import render_reports
        render_reports()
    except Exception as exc:
        st.error(f"Error loading Reports: {exc}")

with tabs[7]:
    try:
        from ui.intelligence_tab import render_intelligence_tab
        render_intelligence_tab()
    except Exception as exc:
        import traceback
        st.error(f"Error loading Intelligence Tab: {exc}")
        st.code(traceback.format_exc())

with tabs[8]:
    st.markdown("### 🔑 Zerodha Morning Token Manager & Security")
    st.caption("Authenticate your daily Zerodha Kite session in 1 click without editing cloud settings or code.")
    
    col_a, col_b = st.columns([1, 1])
    with col_a:
        st.markdown(
            f"<div class='glass-card' style='border:1px solid #253340;'>"
            f"<h4 style='margin-top:0;color:#ffffff;'>Live Session Status</h4>"
            f"<p style='color:#cbd5e1;'><b>Kite Connection:</b> <span style='color:{kite_color};font-weight:700;'>{kite_status.upper()}</span></p>"
            f"<p style='color:#cbd5e1;'><b>API Key:</b> <code style='color:#7ee081;'>{os.getenv('KITE_API_KEY', 'Not Set')[:6]}...</code></p>"
            f"</div>",
            unsafe_allow_html=True
        )
        api_key = os.getenv("KITE_API_KEY", "").strip()
        login_url = f"https://kite.zerodha.com/connect/login?v=3&api_key={api_key}"
        st.markdown(f"👉 **Step 1:** [Click here to Login & Get Zerodha Request Token]({login_url})")

    with col_b:
        req_token_input = st.text_input("Step 2: Paste Request Token (from Zerodha redirect URL)", type="password", key="token_input_field")
        if st.button("⚡ Connect Morning Zerodha Session", type="primary", use_container_width=True):
            if not req_token_input:
                st.error("Please paste the Request Token.")
            else:
                try:
                    import hashlib, requests
                    from urllib.parse import urlparse, parse_qs

                    raw_tok = req_token_input.strip()
                    if "request_token=" in raw_tok:
                        parsed_url = urlparse(raw_tok)
                        query_params = parse_qs(parsed_url.query)
                        token_candidate = query_params.get("request_token", [raw_tok])[0]
                    else:
                        token_candidate = raw_tok.split("&")[0].split("=")[-1].strip()

                    api_key = os.getenv("KITE_API_KEY", "").strip()
                    api_secret = os.getenv("KITE_API_SECRET", "").strip()
                    checksum = hashlib.sha256(f"{api_key}{token_candidate}{api_secret}".encode()).hexdigest()
                    resp = requests.post(
                        "https://api.kite.trade/session/token",
                        data={"api_key": api_key, "request_token": token_candidate, "checksum": checksum}
                    ).json()
                    
                    if resp.get("status") == "success":
                        new_token = resp["data"]["access_token"]
                        os.environ["KITE_ACCESS_TOKEN"] = new_token
                        st.session_state["kite_access_token"] = new_token
                        
                        # Update .env file using set_key
                        from dotenv import set_key, load_dotenv
                        env_path = Path(__file__).parent.parent / ".env"
                        if env_path.exists():
                            set_key(str(env_path), "KITE_ACCESS_TOKEN", new_token)
                        load_dotenv(str(env_path), override=True)
                        st.success("✅ Zerodha Authenticated Successfully! Kite Stream Live.")
                        _time.sleep(1)
                        st.rerun()
                    else:
                        st.error(f"❌ Zerodha Error: {resp.get('message', 'Invalid request token')}")
                except Exception as ex_t:
                    st.error(f"❌ Authentication Failed: {ex_t}")

    # ─── TELEGRAM BOT & BACKGROUND DAEMON DIAGNOSTICS ───
    st.divider()
    st.markdown("### 📱 Telegram Bot & 24/7 Alert Daemon Diagnostics")
    st.caption("Live monitoring of real-time price alerts, background worker daemon, and scheduled session digests.")
    
    try:
        from monitor.background_alert_daemon import get_daemon_status, dispatch_position_digest
    except Exception:
        def get_daemon_status() -> dict:
            return {"is_alive": False, "auth_status": "OFFLINE", "alerts_sent_today": 0, "open_positions_count": 0}
        def dispatch_position_digest(handler=None, slot_label="Manual Snapshot") -> bool:
            return False

    daemon_st = get_daemon_status()
    d_alive = daemon_st.get("is_alive", False)
    d_auth = daemon_st.get("auth_status", "UNKNOWN")
    d_open = daemon_st.get("open_positions_count", 0)
    d_sent = daemon_st.get("alerts_sent_today", 0)

    col_tg1, col_tg2 = st.columns([1, 1])
    with col_tg1:
        from alerts.telegram_bot import is_configured, _get_credentials
        token, chat_id = _get_credentials()
        tg_status = "CONFIGURED ✅" if is_configured() else "NOT CONFIGURED ❌"
        tg_color = "#7ee081" if is_configured() else "#f87171"
        
        d_color = "#7ee081" if d_alive and d_auth == "AUTHENTICATED_LIVE" else "#fbbf24" if d_alive else "#f87171"
        d_label = "LIVE & POLLING (30s)" if d_alive and d_auth == "AUTHENTICATED_LIVE" else "WAITING KITE LOGIN" if d_alive else "INACTIVE"
        
        st.markdown(
            f"<div class='glass-card' style='border:1px solid #253340;'>"
            f"<h4 style='margin-top:0;color:#ffffff;'>Alert Engine Status</h4>"
            f"<p style='color:#cbd5e1;'><b>Telegram Bot:</b> <span style='color:{tg_color};font-weight:700;'>{tg_status}</span></p>"
            f"<p style='color:#cbd5e1;'><b>Background Daemon:</b> <span style='color:{d_color};font-weight:700;'>🟢 {d_label}</span></p>"
            f"<p style='color:#cbd5e1;'><b>Guarded Positions:</b> <code style='color:#7ee081;'>{d_open} Open Trades</code> │ <b>Alerts Dispatched:</b> <code style='color:#7ee081;'>{d_sent} Today</code></p>"
            f"<p style='color:#cbd5e1;'><b>Scheduled Digests:</b> <code style='color:#7ee081;'>11:30 AM & 2:00 PM IST</code></p>"
            f"</div>",
            unsafe_allow_html=True
        )
    with col_tg2:
        st.write("**Instant Telegram Channel Actions:**")
        col_tgb1, col_tgb2 = st.columns(2)
        with col_tgb1:
            if st.button("🧪 Connection Test", type="primary", use_container_width=True, key="btn_test_tg_session"):
                from alerts.telegram_bot import send_message
                now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                test_msg = f"⚡ <b>TradeAI Terminal Connection Test</b>\nTime: {now_str}\nStatus: Telegram Bot Connected & Live! 🚀"
                if send_message(test_msg):
                    st.success("✅ Test connection delivered to Telegram!")
                else:
                    st.error("❌ Failed to send Telegram message.")

        with col_tgb2:
            if st.button("📊 Send Position Snapshot", use_container_width=True, key="btn_dispatch_digest_now"):
                with st.spinner("Compiling live position quotes..."):
                    try:
                        from data.kite_handler import KiteHandler
                        kh = KiteHandler()
                        if dispatch_position_digest(kh, "Live On-Demand Snapshot"):
                            st.success("📱 Live position snapshot delivered to Telegram!")
                        else:
                            st.info("ℹ️ No open positions found in journal to snapshot.")
                    except Exception as ex_dig:
                        st.error(f"❌ Failed to dispatch snapshot: {ex_dig}")

        st.markdown("")
        col_tgb3, col_tgb4 = st.columns(2)
        with col_tgb3:
            if st.button("🎯 Test Target & SL Sample", use_container_width=True, key="btn_test_target_alert"):
                from alerts.telegram_bot import send_message
                from alerts.event_alerts import format_target_alert, format_sl_alert
                msg_target = format_target_alert("RELIANCE", 2650.0, "T1", 2650.0, 2750.0, 2500.0)
                msg_sl = format_sl_alert("TATASTEEL", 145.0, 148.0)
                res1 = send_message(msg_target)
                res2 = send_message(msg_sl)
                if res1 and res2:
                    st.success("🎯 Sample Target & SL alerts delivered!")
                else:
                    st.error("❌ Failed to dispatch sample alert.")

        with col_tgb4:
            if st.button("🔔 Evaluate Breaches Now", use_container_width=True, key="btn_eval_alerts_now"):
                with st.spinner("Evaluating price levels..."):
                    sent_c, log_msgs = evaluate_live_telegram_alerts()
                    if sent_c > 0:
                        st.success(f"📱 Sent {sent_c} alert(s) to Telegram!")
                    else:
                        st.info("ℹ️ Evaluation complete — no new price thresholds breached.")
                    for lm in log_msgs:
                        st.caption(f"• {lm}")

        # ─── TERMINAL SESSION SECURITY & LOGOUT ───
        st.divider()
        st.markdown("### 🔒 Terminal Session Security & Auto-Logout")
        col_s1, col_s2 = st.columns([1, 1])
        with col_s1:
            login_ts = st.session_state.get("login_timestamp", _time.time())
            login_str = datetime.fromtimestamp(login_ts).strftime("%d %b %Y, %I:%M %p") if login_ts else "Unknown"
            st.markdown(
                f"<div class='glass-card' style='border:1px solid #253340;'>"
                f"<h4 style='margin-top:0;color:#ffffff;'>Active Session Lifetime</h4>"
                f"<p style='color:#cbd5e1;'><b>Signed In At:</b> {login_str}</p>"
                f"<p style='color:#cbd5e1;'><b>Auto-Logout Limit:</b> <span style='color:#7ee081;'>12 Hours Inactivity/Duration Limit</span></p>"
                f"</div>",
                unsafe_allow_html=True
            )
        with col_s2:
            st.write("**Manual Session Termination:**")
            if st.button("🔒 Sign Out / Logout of Terminal", key="btn_manual_logout_session", use_container_width=True):
                st.session_state.authenticated = False
                st.session_state.username = None
                st.session_state.login_timestamp = None
                st.rerun()

# ---------------------------------------------------------------------------
# Auto-refresh every 30 seconds during market hours (9:15 AM - 3:30 PM)
# Also checks Telegram alerts on every refresh regardless of active tab
# ---------------------------------------------------------------------------

_REFRESH_INTERVAL = 30  # seconds

def _market_open():
    return is_market_open()

def evaluate_live_telegram_alerts() -> tuple[int, list[str]]:
    """
    Evaluates price levels against live market quotes for:
    1. Open journal trades (SL breach, T1 hit, T2 hit)
    2. Watchlist candidate pool (Entry zone within 0.5%, SL breach, T1 hit)
    
    Returns (sent_count, log_messages)
    """
    from journal.journal_db import get_open_trades
    from scanner.scan_history import get_sonnet_watchlist
    from data.kite_handler import KiteHandler, normalize_symbol
    from alerts.telegram_bot import send_message, is_configured
    from alerts.event_alerts import format_sl_alert, format_target_alert

    if not is_configured():
        return 0, ["Telegram bot not configured."]

    sent_count = 0
    logs = []

    try:
        handler = KiteHandler()
    except Exception as exc:
        return 0, [f"Kite session error: {exc}"]

    # ─── 1. Open Positions ───
    open_trades = get_open_trades()
    for trade in open_trades:
        sym = normalize_symbol(trade["symbol"])
        sl = trade["sl"]
        t1 = trade["t1"]
        t2 = trade.get("t2")
        entry_price = trade.get("entry_price", 0)

        try:
            q = handler.get_quote(sym)
            cmp = q["ltp"]

            if cmp <= sl and f"_alerted_sl_{sym}" not in st.session_state:
                if send_message(format_sl_alert(sym, cmp, sl)):
                    st.session_state[f"_alerted_sl_{sym}"] = True
                    sent_count += 1
                    logs.append(f"SL Alert sent for position {sym}")

            # Target 1 Approaching (within 1.0% of T1)
            dist_t1_pct = ((t1 - cmp) / t1 * 100) if t1 else 999
            if 0 <= dist_t1_pct <= 1.0 and f"_alerted_t1_near_{sym}" not in st.session_state:
                from sector_map import get_sector
                sec = get_sector(sym)
                msg = (f"🎯 <b>TARGET 1 APPROACHING — {sym}</b> [{sec}]\n"
                       f"CMP ₹{cmp:.2f} is within {dist_t1_pct:.2f}% of Target 1 ₹{t1:.2f}\n"
                       f"Action: Prepare to book 50% partial profits / trail SL to cost.")
                if send_message(msg):
                    st.session_state[f"_alerted_t1_near_{sym}"] = True
                    sent_count += 1
                    logs.append(f"Target 1 Approaching Alert sent for position {sym}")

            elif cmp >= t1 and f"_alerted_t1_{sym}" not in st.session_state:
                if send_message(format_target_alert(sym, cmp, "T1", t1, t2, entry_price)):
                    st.session_state[f"_alerted_t1_{sym}"] = True
                    sent_count += 1
                    logs.append(f"T1 Hit Alert sent for position {sym}")

            if t2:
                dist_t2_pct = ((t2 - cmp) / t2 * 100) if t2 else 999
                if 0 <= dist_t2_pct <= 1.0 and f"_alerted_t2_near_{sym}" not in st.session_state:
                    from sector_map import get_sector
                    sec = get_sector(sym)
                    msg = (f"🎯 <b>TARGET 2 APPROACHING — {sym}</b> [{sec}]\n"
                           f"CMP ₹{cmp:.2f} is within {dist_t2_pct:.2f}% of Target 2 ₹{t2:.2f}\n"
                           f"Action: Prepare for final exit.")
                    if send_message(msg):
                        st.session_state[f"_alerted_t2_near_{sym}"] = True
                        sent_count += 1
                        logs.append(f"Target 2 Approaching Alert sent for position {sym}")

                elif cmp >= t2 and f"_alerted_t2_{sym}" not in st.session_state:
                    if send_message(format_target_alert(sym, cmp, "T2", t2, entry_price=entry_price)):
                        st.session_state[f"_alerted_t2_{sym}"] = True
                        sent_count += 1
                        logs.append(f"T2 Hit Alert sent for position {sym}")
        except Exception as exc:
            logs.append(f"Quote check skipped for position {sym}: {exc}")

    # ─── 2. Watchlist Candidate Pool ───
    journal_symbols = {normalize_symbol(t["symbol"]) for t in open_trades}
    watchlist = get_sonnet_watchlist()

    for w in watchlist:
        sym = normalize_symbol(w["symbol"])
        if sym in journal_symbols:
            continue

        entry = w.get("entry")
        sl = w.get("sl")
        t1 = w.get("t1")

        if not entry or not sl:
            continue

        try:
            q = handler.get_quote(sym)
            cmp = q["ltp"]

            # Entry zone alert (within 0.5% of entry)
            if entry and abs(cmp - float(entry)) / float(entry) * 100 <= 0.5:
                if f"_alerted_entry_{sym}" not in st.session_state:
                    upside_pct = ((float(t1) - float(entry)) / float(entry) * 100) if t1 and entry else 0
                    msg = (f"📈 ENTRY ZONE — {sym}\n"
                           f"CMP ₹{cmp:.2f} → Entry ₹{float(entry):.2f}\n"
                           f"T1 ₹{float(t1):.2f} ({upside_pct:.1f}% upside)\n"
                           f"Sonnet score: {w.get('score', '?')}/10")
                    if send_message(msg):
                        st.session_state[f"_alerted_entry_{sym}"] = True
                        sent_count += 1
                        logs.append(f"Entry Zone Alert sent for watchlist {sym}")

            # Watchlist SL breach
            elif cmp <= float(sl) and f"_alerted_wl_sl_{sym}" not in st.session_state:
                msg = (f"🔴 WATCHLIST SL — {sym}\n"
                       f"CMP ₹{cmp:.2f} below SL ₹{float(sl):.2f}\n"
                       f"Thesis invalidated — remove from watchlist")
                if send_message(msg):
                    st.session_state[f"_alerted_wl_sl_{sym}"] = True
                    sent_count += 1
                    logs.append(f"Watchlist SL Alert sent for {sym}")

            # Watchlist T1 hit
            elif t1 and cmp >= float(t1) and f"_alerted_wl_t1_{sym}" not in st.session_state:
                upside_pct = ((float(t1) - float(entry)) / float(entry) * 100) if entry else 0
                msg = (f"🎯 WATCHLIST T1 — {sym}\n"
                       f"CMP ₹{cmp:.2f} hit T1 ₹{float(t1):.2f} ({upside_pct:.1f}% from entry)\n"
                       f"Stock moved without entry")
                if send_message(msg):
                    st.session_state[f"_alerted_wl_t1_{sym}"] = True
                    sent_count += 1
                    logs.append(f"Watchlist T1 Alert sent for {sym}")
        except Exception as exc:
            logs.append(f"Quote check skipped for watchlist {sym}: {exc}")

    return sent_count, logs

# Check Telegram alerts automatically during market hours
if is_market_open():
    try:
        evaluate_live_telegram_alerts()
    except Exception:
        pass

# Auto-refresh trigger (client-side JavaScript timer — works even without interaction)
if is_market_open():
    st_autorefresh(interval=30_000, limit=None, key="live_refresh")


# ---------------------------------------------------------------------------
# Streamlit Server Background Worker Daemon (Runs 24/7 on Streamlit Cloud)
# ---------------------------------------------------------------------------
@st.cache_resource
def _get_background_worker_container():
    """Persistent container for background worker thread handle."""
    return {"thread": None}


def _ensure_background_telegram_worker():
    """Starts or recovers the persistent background daemon thread."""
    try:
        import threading
        from monitor.background_alert_daemon import run_daemon

        container = _get_background_worker_container()
        th = container.get("thread")
        if th is None or not th.is_alive():
            worker = threading.Thread(target=run_daemon, kwargs={"poll_interval": 30}, daemon=True)
            worker.name = "TradeAI-BackgroundAlertDaemon"
            worker.start()
            container["thread"] = worker
            return worker
        return th
    except Exception:
        return None


try:
    _ensure_background_telegram_worker()
except Exception:
    pass
