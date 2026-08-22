"""
Market Data Pipeline — fetches NSE data, derives stances, classifies, stores.

Run post-market (~18:30-19:30 IST) or manually from the Market Direction tab.

Pipeline:
1. Fetch FII/DII cash activity → derive equity stance
2. Fetch participant OI → derive futures + options stances
3. Classify FII matrix (7 combinations → prediction)
4. Fetch option chain → compute PCR, OI levels, max pain
5. Derive market mood composite
6. Store everything to SQLite
"""

import json
import logging
import sqlite3
from datetime import date
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger(__name__)

_DB_PATH = Path(__file__).parent.parent / "journal" / "trading_journal.db"

# ---------------------------------------------------------------------------
# Configuration (neutral bands for stance derivation)
# ---------------------------------------------------------------------------

NEUTRAL_BAND_EQ = 1000       # ₹ Cr — equity net within ±1000 Cr = NEUTRAL
NEUTRAL_BAND_FUT = 25000     # contracts — daily futures OI change within ±25,000 = NEUTRAL
NEUTRAL_BAND_OPT = 150000    # contracts — options net pressure within ±1,50,000 = NEUTRAL

PCR_HIGH = 1.3              # PCR above = contrarian BULLISH
PCR_LOW = 0.7               # PCR below = contrarian BEARISH

# FII Classification table (Naga Prasad Matrix)
FII_TABLE = {
    ("BUY", "BUY", "BUY"): "SUPER BULLISH",
    ("BUY", "BUY", "SELL"): "BULLISH",
    ("BUY", "SELL", "SELL"): "SIDEWAYS",
    ("SELL", "SELL", "BUY"): "BEARISH",
    ("SELL", "SELL", "SELL"): "SUPER BEARISH",
    ("SELL", "BUY", "BUY"): "BOTTOM OUT",
    ("SELL", "BUY", "SELL"): "PROFIT BOOKING",
    ("BUY", "SELL", "BUY"): "MIXED (unmapped)",
    ("NEUTRAL", "NEUTRAL", "NEUTRAL"): "SIDEWAYS / NEUTRAL",
    ("NEUTRAL", "SELL", "SELL"): "MODERATELY BEARISH",
    ("NEUTRAL", "BUY", "BUY"): "MODERATELY BULLISH",
    ("BUY", "NEUTRAL", "BUY"): "BULLISH ACCUMULATION",
    ("SELL", "NEUTRAL", "SELL"): "BEARISH DISTRIBUTION",
    ("NEUTRAL", "NEUTRAL", "BUY"): "LEAN BULLISH",
    ("NEUTRAL", "NEUTRAL", "SELL"): "LEAN BEARISH",
}


# ---------------------------------------------------------------------------
# DB setup
# ---------------------------------------------------------------------------

_CREATE_FII_TABLE = """
CREATE TABLE IF NOT EXISTS fii_matrix_daily (
    date TEXT PRIMARY KEY,
    equity_net_cr REAL,
    futures_net_oi_change REAL,
    opt_bull_pressure REAL,
    opt_bear_pressure REAL,
    equity_stance TEXT,
    futures_stance TEXT,
    options_stance TEXT,
    classification TEXT,
    expiry_affected INTEGER DEFAULT 0,
    provisional INTEGER DEFAULT 1,
    fetched_at TEXT,
    raw_payload_path TEXT
)
"""

_CREATE_MOOD_TABLE = """
CREATE TABLE IF NOT EXISTS market_mood_daily (
    date TEXT,
    instrument TEXT,
    session TEXT DEFAULT 'close',
    pcr_oi_weekly REAL,
    pcr_volume REAL,
    max_put_oi_strike REAL,
    max_call_oi_strike REAL,
    max_pain REAL,
    max_pain_drift_3d TEXT,
    vix REAL,
    vix_class TEXT,
    atm_iv REAL,
    iv_percentile_60d REAL,
    composite_mood TEXT,
    unreliable_flag INTEGER DEFAULT 0,
    expiry_affected INTEGER DEFAULT 0,
    spot_price REAL,
    total_put_oi INTEGER,
    total_call_oi INTEGER,
    raw_payload_path TEXT,
    fetched_at TEXT,
    PRIMARY KEY (date, instrument, session)
)
"""


def _ensure_tables():
    """Create tables if they don't exist."""
    conn = sqlite3.connect(str(_DB_PATH))
    conn.execute(_CREATE_FII_TABLE)
    conn.execute(_CREATE_MOOD_TABLE)
    conn.commit()
    conn.close()


# ---------------------------------------------------------------------------
# Stance derivation
# ---------------------------------------------------------------------------

def derive_equity_stance(net_cr: float) -> str:
    """BUY / SELL / NEUTRAL from FII equity net value."""
    if net_cr > NEUTRAL_BAND_EQ:
        return "BUY"
    elif net_cr < -NEUTRAL_BAND_EQ:
        return "SELL"
    return "NEUTRAL"


def derive_futures_stance(net_oi_change: float) -> str:
    """BUY / SELL / NEUTRAL from change in FII futures net OI."""
    if net_oi_change > NEUTRAL_BAND_FUT:
        return "BUY"
    elif net_oi_change < -NEUTRAL_BAND_FUT:
        return "SELL"
    return "NEUTRAL"


def derive_options_stance(bull_pressure: float, bear_pressure: float) -> str:
    """
    BUY / SELL / NEUTRAL from options directional pressure.
    Bull = call_long + put_short; Bear = put_long + call_short
    """
    net = bull_pressure - bear_pressure
    if net > NEUTRAL_BAND_OPT:
        return "BUY"
    elif net < -NEUTRAL_BAND_OPT:
        return "SELL"
    return "NEUTRAL"


def classify_fii(eq_stance: str, fut_stance: str, opt_stance: str) -> str:
    """Classify the 3-stance combination into a market prediction."""
    key = (eq_stance, fut_stance, opt_stance)
    if key in FII_TABLE:
        return FII_TABLE[key]

    # Handle NEUTRAL in any segment
    non_neutral = [s for s in [eq_stance, fut_stance, opt_stance] if s != "NEUTRAL"]
    if not non_neutral:
        return "NO CLEAR SIGNAL"
    return f"NO CLEAR SIGNAL ({'/'.join(non_neutral)})"


def classify_pcr(pcr: float) -> str:
    """Contrarian PCR classification."""
    if pcr >= PCR_HIGH:
        return "BULLISH"  # Heavy put writing = support
    elif pcr <= PCR_LOW:
        return "BEARISH"  # Heavy call writing = resistance
    return "NEUTRAL"


def classify_vix(vix: float) -> str:
    """VIX band classification."""
    if vix < 12:
        return "complacent"
    elif vix < 18:
        return "normal"
    elif vix < 25:
        return "elevated"
    return "high_fear"


def derive_composite_mood(
    pcr_class: str,
    fii_class: str,
    vix: float,
) -> str:
    """
    Simple majority vote for composite mood.
    VIX > 25 overrides everything to UNRELIABLE.
    """
    if vix > 25:
        return "UNRELIABLE(high-VIX)"

    votes = {"BULLISH": 0, "BEARISH": 0, "NEUTRAL": 0}

    # PCR vote
    if pcr_class == "BULLISH":
        votes["BULLISH"] += 1
    elif pcr_class == "BEARISH":
        votes["BEARISH"] += 1
    else:
        votes["NEUTRAL"] += 1

    # FII vote
    if "BULLISH" in fii_class or "BOTTOM" in fii_class:
        votes["BULLISH"] += 1
    elif "BEARISH" in fii_class:
        votes["BEARISH"] += 1
    else:
        votes["NEUTRAL"] += 1

    if votes["BULLISH"] >= 2:
        return "STRONG BULLISH"
    elif votes["BULLISH"] > votes["BEARISH"]:
        return "LEAN BULLISH"
    elif votes["BEARISH"] >= 2:
        return "STRONG BEARISH"
    elif votes["BEARISH"] > votes["BULLISH"]:
        return "LEAN BEARISH"
    return "NEUTRAL-MIXED"


# ---------------------------------------------------------------------------
# Main pipeline
# ---------------------------------------------------------------------------

def run_pipeline() -> dict[str, Any]:
    """
    Run the full market data pipeline.

    Returns:
        Dict with: fii_result, mood_result, errors
    """
    from data.nse_fetcher import NSEFetcher
    from datetime import datetime

    _ensure_tables()
    nse = NSEFetcher()
    errors = []
    fii_result = None
    mood_result = None
    today_str = date.today().isoformat()
    now_str = datetime.now().isoformat()

    # ─── Step 1: FII/DII Cash Activity ───
    fii_data = nse.get_fii_dii_activity()
    participant_oi = nse.get_participant_oi()

    if fii_data and participant_oi:
        eq_net = fii_data.get("fii_net", 0)
        eq_stance = derive_equity_stance(eq_net)

        # Futures stance (we'd need previous day OI for change — use current net as proxy)
        fut_net = participant_oi.get("fut_net_oi", 0)
        fut_stance = derive_futures_stance(fut_net)

        # Options stance
        bull_pressure = participant_oi.get("opt_call_long", 0) + participant_oi.get("opt_put_short", 0)
        bear_pressure = participant_oi.get("opt_put_long", 0) + participant_oi.get("opt_call_short", 0)
        opt_stance = derive_options_stance(bull_pressure, bear_pressure)

        classification = classify_fii(eq_stance, fut_stance, opt_stance)

        # Store
        conn = sqlite3.connect(str(_DB_PATH))
        conn.execute(
            """INSERT OR REPLACE INTO fii_matrix_daily
               (date, equity_net_cr, futures_net_oi_change, opt_bull_pressure, opt_bear_pressure,
                equity_stance, futures_stance, options_stance, classification, fetched_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (today_str, eq_net, fut_net, bull_pressure, bear_pressure,
             eq_stance, fut_stance, opt_stance, classification, now_str),
        )
        conn.commit()
        conn.close()

        fii_result = {
            "date": today_str,
            "equity_stance": eq_stance,
            "futures_stance": fut_stance,
            "options_stance": opt_stance,
            "classification": classification,
        }
        logger.info(f"FII Matrix: {eq_stance}/{fut_stance}/{opt_stance} → {classification}")
    else:
        if not fii_data:
            errors.append("FII/DII activity fetch failed")
        if not participant_oi:
            errors.append("Participant OI fetch failed")

    # ─── Step 2: Option Chain (PCR, OI levels, Max Pain) — via Kite Connect ───
    option_data = None
    try:
        from data.kite_option_chain import get_option_chain as kite_get_option_chain
        option_data = kite_get_option_chain("NIFTY")
    except Exception as kite_oc_exc:
        logger.warning(f"Kite option chain failed: {kite_oc_exc}")

    # Fallback: try NSE direct API
    if not option_data:
        option_data = nse.get_option_chain("NIFTY")

    # Fallback: try browser-based fetcher
    if not option_data:
        try:
            from data.nse_browser_fetcher import fetch_option_chain
            logger.info("Kite + NSE API failed — trying browser fetch...")
            option_data = fetch_option_chain("NIFTY")
        except Exception as browser_exc:
            logger.warning(f"Browser option chain also failed: {browser_exc}")

    # Also try Kite for participant OI (not available via Kite — skip)
    # Participant OI only comes from NSE; if direct API failed, try browser
    if not participant_oi:
        try:
            from data.nse_browser_fetcher import fetch_participant_oi
            logger.info("Participant OI — trying browser fetch...")
            participant_oi = fetch_participant_oi()
            if participant_oi and fii_data:
                fut_net = participant_oi.get("fut_net_oi", 0)
                fut_stance = derive_futures_stance(fut_net)
                bull_pressure = participant_oi.get("opt_call_long", 0) + participant_oi.get("opt_put_short", 0)
                bear_pressure = participant_oi.get("opt_put_long", 0) + participant_oi.get("opt_call_short", 0)
                opt_stance = derive_options_stance(bull_pressure, bear_pressure)
                eq_stance = fii_result["equity_stance"] if fii_result else "NEUTRAL"
                classification = classify_fii(eq_stance, fut_stance, opt_stance)

                conn = sqlite3.connect(str(_DB_PATH))
                conn.execute(
                    """UPDATE fii_matrix_daily SET futures_net_oi_change=?, opt_bull_pressure=?,
                       opt_bear_pressure=?, futures_stance=?, options_stance=?, classification=?
                       WHERE date=?""",
                    (fut_net, bull_pressure, bear_pressure, fut_stance, opt_stance, classification, today_str),
                )
                conn.commit()
                conn.close()

                if fii_result:
                    fii_result["futures_stance"] = fut_stance
                    fii_result["options_stance"] = opt_stance
                    fii_result["classification"] = classification
                logger.info(f"Updated FII matrix with browser OI: {classification}")
        except Exception as browser_exc:
            logger.warning(f"Browser participant OI failed: {browser_exc}")

    if option_data:
        pcr = option_data.get("pcr_oi", 1.0)
        pcr_class = classify_pcr(pcr)

        # Get VIX for composite mood
        vix = 15.0  # Default
        try:
            from data.kite_handler import KiteHandler
            handler = KiteHandler()
            vix_q = handler.get_quote("INDIA VIX")
            vix = vix_q["ltp"]
        except Exception:
            pass

        vix_class = classify_vix(vix)

        # Composite mood
        fii_class = fii_result["classification"] if fii_result else "NO CLEAR SIGNAL"
        composite = derive_composite_mood(pcr_class, fii_class, vix)

        unreliable = 1 if vix > 25 else 0

        # Store
        conn = sqlite3.connect(str(_DB_PATH))
        conn.execute(
            """INSERT OR REPLACE INTO market_mood_daily
               (date, instrument, session, pcr_oi_weekly, max_put_oi_strike, max_call_oi_strike,
                max_pain, vix, vix_class, composite_mood, unreliable_flag, spot_price,
                total_put_oi, total_call_oi, fetched_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (today_str, "NIFTY", "close", pcr, option_data.get("max_put_oi_strike"),
             option_data.get("max_call_oi_strike"), option_data.get("max_pain"),
             vix, vix_class, composite, unreliable, option_data.get("spot_price"),
             option_data.get("total_put_oi"), option_data.get("total_call_oi"), now_str),
        )
        conn.commit()
        conn.close()

        mood_result = {
            "date": today_str,
            "pcr": pcr,
            "pcr_class": pcr_class,
            "max_put_strike": option_data.get("max_put_oi_strike"),
            "max_call_strike": option_data.get("max_call_oi_strike"),
            "max_pain": option_data.get("max_pain"),
            "vix": vix,
            "composite_mood": composite,
        }
        logger.info(f"Market Mood: PCR={pcr} ({pcr_class}), Composite={composite}")
    else:
        errors.append("Option chain fetch failed")

    return {
        "fii_result": fii_result,
        "mood_result": mood_result,
        "errors": errors,
    }


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    result = run_pipeline()
    print(json.dumps(result, indent=2, default=str))
