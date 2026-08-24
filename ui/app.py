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

load_dotenv()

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
APP_PASSWORD = get_secret("APP_PASSWORD", "tradeai2026")

if "authenticated" not in st.session_state:
    st.session_state.authenticated = False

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
                st.success("✅ Access Granted! Loading terminal...")
                _time.sleep(0.5)
                st.rerun()
            else:
                st.error("❌ Invalid Passcode. Access Denied.")
        st.caption("🔒 Protected System · Unauthorized Access Strictly Prohibited")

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
.stButton > button[kind="primary"]:hover {
    transform: translateY(-1px) !important;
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
.stButton > button:not([kind="primary"]):hover {
    background: #1a2a36 !important;
    border-color: #7ee081 !important;
    color: #7ee081 !important;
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
nifty_chip = "NIFTY — loading"
nifty_chip_class = "chip-grey"
nifty_price = ""
banknifty_chip = "BANKNIFTY — loading"
banknifty_chip_class = "chip-grey"
vix_display = "VIX —"
market_state = "MARKET CLOSED" if not (dt_time(9, 15) <= datetime.now().time() <= dt_time(15, 30)) else "LIVE STREAM"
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
st.markdown(top_bar_html, unsafe_allow_html=True)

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
                        # Update .env file
                        env_path = Path(__file__).parent.parent / ".env"
                        if env_path.exists():
                            lines = env_path.read_text(encoding="utf-8").splitlines()
                            new_lines = []
                            found = False
                            for line in lines:
                                if line.startswith("KITE_ACCESS_TOKEN="):
                                    new_lines.append(f"KITE_ACCESS_TOKEN={new_token}")
                                    found = True
                                else:
                                    new_lines.append(line)
                            if not found:
                                new_lines.append(f"KITE_ACCESS_TOKEN={new_token}")
                            env_path.write_text("\n".join(new_lines), encoding="utf-8")
                        st.success("✅ Zerodha Authenticated Successfully! Kite Stream Live.")
                        _time.sleep(1)
                        st.rerun()
                    else:
                        st.error(f"❌ Zerodha Error: {resp.get('message', 'Invalid request token')}")
                except Exception as ex_t:
                    st.error(f"❌ Authentication Failed: {ex_t}")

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
