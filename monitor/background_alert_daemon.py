"""
Headless Background Alert Daemon — TradeAI v4.1 (Resilient & Self-Healing)

Runs continuously in the background (headless), independent of the Streamlit UI.
Monitors:
  1. Open positions in Trading Journal (SL breach, Target 1, Target 2 hit)
  2. Candidate stocks in Watchlist pool (Entry zone proximity, SL breach, Target 1 hit)
  3. Scheduled Mid-Day Position Digests (11:30 AM & 2:00 PM IST)
  4. Token expiry notification (Dispatches single alert on market open if Kite token is expired)

Resilience:
  - NEVER terminates or crashes on KiteAuthError or missing token.
  - Dynamically reloads .env on every polling cycle.
  - Auto-recovers the instant the user logs in and refreshes the token in the UI.
"""

import sys
import os
import time
import logging
import threading
from datetime import datetime, time as dt_time
from pathlib import Path
from typing import Any

# Ensure project root is in sys.path
_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(_ROOT))

# Daemon health & diagnostics singleton
_STATUS_LOCK = threading.Lock()
_DAEMON_STATUS: dict[str, Any] = {
    "is_alive": False,
    "last_poll_time": None,
    "auth_status": "INITIALIZING",
    "alerts_sent_today": 0,
    "open_positions_count": 0,
    "watchlist_count": 0,
    "last_error": None,
}


def get_daemon_status() -> dict[str, Any]:
    """Return a thread-safe snapshot of daemon health and metrics."""
    with _STATUS_LOCK:
        return dict(_DAEMON_STATUS)


# Safe logging setup
logger = logging.getLogger("BackgroundAlertDaemon")
try:
    log_dir = _ROOT / "logs"
    log_dir.mkdir(exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.FileHandler(log_dir / "background_alert_daemon.log"),
            logging.StreamHandler(),
        ],
    )
except Exception:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[logging.StreamHandler()],
    )

from dotenv import load_dotenv
from data.kite_handler import KiteHandler, normalize_symbol
from journal.journal_db import get_open_trades
from scanner.scan_history import get_sonnet_watchlist
from alerts.telegram_bot import send_message, is_configured
from alerts.event_alerts import format_sl_alert, format_target_alert
from utils.time_utils import is_market_open as _is_market_open_ist, get_ist_date, get_ist_now, get_ist_time

# In-memory deduplication set for fired alerts during the market session
_FIRED_ALERTS: set[str] = set()


def is_market_open() -> bool:
    return _is_market_open_ist()


def format_position_digest(open_trades: list[dict[str, Any]], handler: KiteHandler, title: str = "TradeAI Position Digest") -> str:
    """Format an informative Telegram card of all open positions with live quotes."""
    from sector_map import get_sector
    now_str = get_ist_now().strftime("%I:%M %p IST")
    lines = [f"📊 <b>{title}</b> ({now_str})\n{'━' * 32}"]

    total_pnl_pts = 0.0
    for t in open_trades:
        sym = normalize_symbol(t["symbol"])
        entry = float(t.get("entry_price", 0))
        sl = float(t.get("sl", 0))
        t1 = float(t.get("t1", 0))
        sec = get_sector(sym)

        try:
            q = handler.get_quote(sym)
            cmp = float(q["ltp"])
            pnl_pct = ((cmp - entry) / entry * 100) if entry else 0.0
            dist_sl = ((cmp - sl) / cmp * 100) if cmp else 0.0
            dist_t1 = ((t1 - cmp) / t1 * 100) if t1 else 0.0
            total_pnl_pts += (cmp - entry)

            status_icon = "🟢" if pnl_pct >= 0 else "🔴"
            lines.append(
                f"{status_icon} <b>{sym}</b> [{sec}]\n"
                f"   CMP: ₹{cmp:.2f} ({pnl_pct:+.2f}%) │ Entry: ₹{entry:.2f}\n"
                f"   SL: ₹{sl:.2f} ({dist_sl:.1f}% cushion) │ T1: ₹{t1:.2f} ({dist_t1:.1f}% to go)"
            )
        except Exception as q_err:
            lines.append(f"⚪ <b>{sym}</b>: Entry ₹{entry:.2f} │ SL ₹{sl:.2f} (Quote unavailable: {q_err})")

    lines.append(f"{'━' * 32}")
    lines.append("🛡️ <i>Guards Active: Real-time SL & Target breach monitors running.</i>")
    return "\n".join(lines)


def dispatch_position_digest(handler: KiteHandler, slot_label: str = "Mid-Day Digest") -> bool:
    """Dispatches scheduled position digest to Telegram."""
    try:
        open_trades = get_open_trades()
        if not open_trades:
            return False
        msg = format_position_digest(open_trades, handler, title=f"TradeAI {slot_label}")
        return send_message(msg)
    except Exception as exc:
        logger.error("Failed to dispatch position digest: %s", exc)
        return False


def evaluate_alerts(handler: KiteHandler) -> int:
    """Evaluate price thresholds for open trades and watchlist candidates."""
    sent_count = 0

    # ─── 1. Open Positions (Journal Trades) ───
    try:
        open_trades = get_open_trades()
        with _STATUS_LOCK:
            _DAEMON_STATUS["open_positions_count"] = len(open_trades)

        for trade in open_trades:
            sym = normalize_symbol(trade["symbol"])
            sl = float(trade["sl"])
            t1 = float(trade["t1"])
            t2 = float(trade.get("t2")) if trade.get("t2") else None
            entry_price = float(trade.get("entry_price", 0))

            try:
                q = handler.get_quote(sym)
                cmp = float(q["ltp"])

                # Stop-Loss Breach Alert
                if cmp <= sl and f"sl_{sym}" not in _FIRED_ALERTS:
                    msg = format_sl_alert(sym, cmp, sl)
                    if send_message(msg):
                        _FIRED_ALERTS.add(f"sl_{sym}")
                        sent_count += 1
                        logger.info("🚨 Open Position SL Alert dispatched for %s (CMP: ₹%.2f, SL: ₹%.2f)", sym, cmp, sl)

                # Target 1 Approaching Alert (within 1.0% of T1)
                dist_t1_pct = ((t1 - cmp) / t1 * 100) if t1 else 999
                if 0 <= dist_t1_pct <= 1.0 and f"t1_near_{sym}" not in _FIRED_ALERTS:
                    from sector_map import get_sector
                    sector = get_sector(sym)
                    msg = (f"🎯 <b>TARGET 1 APPROACHING — {sym}</b> [{sector}]\n"
                           f"CMP ₹{cmp:.2f} is within {dist_t1_pct:.2f}% of Target 1 ₹{t1:.2f}\n"
                           f"Action: Prepare to book 50% partial profits / trail SL to cost.")
                    if send_message(msg):
                        _FIRED_ALERTS.add(f"t1_near_{sym}")
                        sent_count += 1
                        logger.info("🎯 Target 1 Approaching Alert dispatched for %s", sym)

                # Target 1 Hit Alert
                elif cmp >= t1 and f"t1_{sym}" not in _FIRED_ALERTS:
                    msg = format_target_alert(sym, cmp, "T1", t1, t2, entry_price)
                    if send_message(msg):
                        _FIRED_ALERTS.add(f"t1_{sym}")
                        sent_count += 1
                        logger.info("🎯 Open Position T1 Alert dispatched for %s (CMP: ₹%.2f, T1: ₹%.2f)", sym, cmp, t1)

                # Target 2 Approaching / Hit Alerts
                if t2:
                    dist_t2_pct = ((t2 - cmp) / t2 * 100) if t2 else 999
                    if 0 <= dist_t2_pct <= 1.0 and f"t2_near_{sym}" not in _FIRED_ALERTS:
                        from sector_map import get_sector
                        sector = get_sector(sym)
                        msg = (f"🎯 <b>TARGET 2 APPROACHING — {sym}</b> [{sector}]\n"
                                f"CMP ₹{cmp:.2f} is within {dist_t2_pct:.2f}% of Target 2 ₹{t2:.2f}\n"
                                f"Action: Prepare for final exit.")
                        if send_message(msg):
                            _FIRED_ALERTS.add(f"t2_near_{sym}")
                            sent_count += 1
                            logger.info("🎯 Target 2 Approaching Alert dispatched for %s", sym)

                    elif cmp >= t2 and f"t2_{sym}" not in _FIRED_ALERTS:
                        msg = format_target_alert(sym, cmp, "T2", t2, entry_price=entry_price)
                        if send_message(msg):
                            _FIRED_ALERTS.add(f"t2_{sym}")
                            sent_count += 1
                            logger.info("🎯 Open Position T2 Alert dispatched for %s (CMP: ₹%.2f, T2: ₹%.2f)", sym, cmp, t2)
            except Exception as exc:
                logger.debug("Quote failed for open trade %s: %s", sym, exc)
    except Exception as exc:
        logger.error("Error checking open position alerts: %s", exc)

    # ─── 2. Watchlist Candidate Pool ───
    try:
        open_symbols = {normalize_symbol(t["symbol"]) for t in get_open_trades()}
        watchlist = get_sonnet_watchlist()
        with _STATUS_LOCK:
            _DAEMON_STATUS["watchlist_count"] = len(watchlist)

        for candidate in watchlist:
            sym = normalize_symbol(candidate["symbol"])
            if sym in open_symbols:
                continue

            entry = candidate.get("entry")
            sl = candidate.get("sl")
            t1 = candidate.get("t1")

            if not entry or not sl:
                continue

            try:
                entry_f = float(entry)
                sl_f = float(sl)
                t1_f = float(t1) if t1 else None
            except (ValueError, TypeError):
                continue

            try:
                q = handler.get_quote(sym)
                cmp = float(q["ltp"])

                # Entry Zone Alert (CMP within 0.5% of recommended entry)
                if abs(cmp - entry_f) / entry_f * 100 <= 0.5 and f"wl_entry_{sym}" not in _FIRED_ALERTS:
                    upside_pct = ((t1_f - entry_f) / entry_f * 100) if t1_f else 0
                    msg = (f"📈 <b>ENTRY ZONE ALERT</b> — {sym}\n"
                           f"CMP: ₹{cmp:.2f} → Recommended Entry: ₹{entry_f:.2f}\n"
                           f"T1: ₹{t1_f:.2f} ({upside_pct:.1f}% upside)\n"
                           f"AI Conviction Score: {candidate.get('score', '?')}/10")
                    if send_message(msg):
                        _FIRED_ALERTS.add(f"wl_entry_{sym}")
                        sent_count += 1
                        logger.info("📈 Watchlist Entry Zone Alert dispatched for %s", sym)

                # Watchlist SL Breach Alert (Thesis Invalidated)
                elif cmp <= sl_f and f"wl_sl_{sym}" not in _FIRED_ALERTS:
                    msg = (f"🔴 <b>WATCHLIST SL BREACH</b> — {sym}\n"
                           f"CMP ₹{cmp:.2f} fell below Stop-Loss ₹{sl_f:.2f}\n"
                           f"Trade thesis invalidated — recommend removing from watchlist.")
                    if send_message(msg):
                        _FIRED_ALERTS.add(f"wl_sl_{sym}")
                        sent_count += 1
                        logger.info("🔴 Watchlist SL Alert dispatched for %s", sym)

                # Watchlist Target 1 Hit Alert
                elif t1_f and cmp >= t1_f and f"wl_t1_{sym}" not in _FIRED_ALERTS:
                    upside_pct = ((t1_f - entry_f) / entry_f * 100) if entry_f else 0
                    msg = (f"🎯 <b>WATCHLIST T1 HIT</b> — {sym}\n"
                           f"CMP ₹{cmp:.2f} reached Target ₹{t1_f:.2f} ({upside_pct:.1f}% move from entry)\n"
                           f"Stock reached target without position entry.")
                    if send_message(msg):
                        _FIRED_ALERTS.add(f"wl_t1_{sym}")
                        sent_count += 1
                        logger.info("🎯 Watchlist T1 Alert dispatched for %s", sym)

            except Exception as exc:
                logger.debug("Quote failed for watchlist candidate %s: %s", sym, exc)

    except Exception as exc:
        logger.error("Error checking watchlist alerts: %s", exc)

    # ─── 3. Scheduled Mid-Session Digests (11:30 AM & 2:00 PM IST) ───
    try:
        now_time = get_ist_time()
        today_date = get_ist_date()

        # Slot 1: 11:30 AM - 11:35 AM IST
        if dt_time(11, 30) <= now_time <= dt_time(11, 35):
            slot_key = f"digest_1130_{today_date}"
            if slot_key not in _FIRED_ALERTS:
                if dispatch_position_digest(handler, "11:30 AM Mid-Day Digest"):
                    _FIRED_ALERTS.add(slot_key)
                    sent_count += 1
                    logger.info("📊 11:30 AM Position Digest dispatched to Telegram.")

        # Slot 2: 2:00 PM - 2:05 PM IST
        elif dt_time(14, 0) <= now_time <= dt_time(14, 5):
            slot_key = f"digest_1400_{today_date}"
            if slot_key not in _FIRED_ALERTS:
                if dispatch_position_digest(handler, "2:00 PM Afternoon Digest"):
                    _FIRED_ALERTS.add(slot_key)
                    sent_count += 1
                    logger.info("📊 2:00 PM Position Digest dispatched to Telegram.")
    except Exception as exc:
        logger.error("Error in scheduled digest slot evaluation: %s", exc)

    return sent_count


def run_daemon(poll_interval: int = 30):
    """
    Main resilient daemon loop.
    NEVER exits on KiteAuthError or missing token — continuously polls and recovers dynamically.
    """
    logger.info("Starting Resilient Headless Background Alert Daemon (Poll interval: %ds)...", poll_interval)

    with _STATUS_LOCK:
        _DAEMON_STATUS["is_alive"] = True

    last_reset_date = get_ist_date()
    env_path = _ROOT / ".env"

    while True:
        try:
            current_date = get_ist_date()
            if current_date != last_reset_date:
                _FIRED_ALERTS.clear()
                last_reset_date = current_date
                logger.info("New trading day detected (%s) — cleared daily alert memory.", current_date)

            # 1. Hot-reload .env on every tick
            if env_path.exists():
                load_dotenv(str(env_path), override=True)

            # 2. Verify Telegram configuration
            if not is_configured():
                with _STATUS_LOCK:
                    _DAEMON_STATUS["auth_status"] = "TELEGRAM_NOT_CONFIGURED"
                    _DAEMON_STATUS["last_error"] = "Telegram Bot credentials missing in .env"
                logger.warning("Telegram bot not configured in .env. Sleeping %ds...", poll_interval)
                time.sleep(poll_interval)
                continue

            # 3. Attempt KiteHandler initialization / verification
            handler = None
            try:
                handler = KiteHandler()
                handler.is_authenticated()
                with _STATUS_LOCK:
                    _DAEMON_STATUS["auth_status"] = "AUTHENTICATED_LIVE"
                    _DAEMON_STATUS["last_error"] = None
            except Exception as auth_exc:
                err_msg = str(auth_exc)
                with _STATUS_LOCK:
                    _DAEMON_STATUS["auth_status"] = "WAITING_FOR_KITE_LOGIN"
                    _DAEMON_STATUS["last_error"] = err_msg

                # Proactive Expiry Alert if market is currently live
                if is_market_open():
                    alert_key = f"auth_expiry_alert_{current_date}"
                    if alert_key not in _FIRED_ALERTS:
                        exp_msg = (
                            "⚠️ <b>TradeAI Alert: Kite Session Inactive</b>\n"
                            "Market is open, but Kite access token is unauthenticated or expired.\n"
                            "Please open the TradeAI Terminal and complete your morning login to resume live price tracking."
                        )
                        if send_message(exp_msg):
                            _FIRED_ALERTS.add(alert_key)
                            logger.info("Dispatched morning Kite Token Expiry warning to Telegram.")

                logger.debug("KiteHandler auth waiting: %s. Will retry in %ds.", err_msg, poll_interval)
                time.sleep(poll_interval)
                continue

            # 4. Market hours evaluation
            with _STATUS_LOCK:
                _DAEMON_STATUS["last_poll_time"] = get_ist_now().isoformat()

            if is_market_open():
                sent = evaluate_alerts(handler)
                if sent > 0:
                    with _STATUS_LOCK:
                        _DAEMON_STATUS["alerts_sent_today"] += sent
                    logger.info("Dispatched %d alert(s) to Telegram.", sent)
            else:
                logger.debug("Outside market hours (9:15 AM - 3:30 PM IST) — skipping price checks.")

        except Exception as loop_exc:
            with _STATUS_LOCK:
                _DAEMON_STATUS["last_error"] = str(loop_exc)
            logger.error("Unexpected error in alert daemon loop: %s", loop_exc)

        time.sleep(poll_interval)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Headless Background Alert Daemon")
    parser.add_argument("--once", action="store_true", help="Run a single evaluation pass and exit")
    parser.add_argument("--digest", action="store_true", help="Dispatch an immediate position digest to Telegram")
    parser.add_argument("--interval", type=int, default=30, help="Polling interval in seconds (default: 30)")
    args = parser.parse_args()

    if args.digest:
        if not is_configured():
            print("❌ Telegram bot not configured.")
            sys.exit(1)
        try:
            h = KiteHandler()
            if dispatch_position_digest(h, "Manual Test Digest"):
                print("✅ Position digest dispatched to Telegram.")
            else:
                print("ℹ️ No open positions to digest or dispatch failed.")
        except Exception as e:
            print(f"❌ Digest error: {e}")
            sys.exit(1)
    elif args.once:
        logger.info("Running single evaluation pass...")
        if not is_configured():
            logger.warning("Telegram bot or Kite credentials missing — skipping single evaluation pass.")
            sys.exit(0)
        try:
            h = KiteHandler()
            s = evaluate_alerts(h)
            print(f"Single pass complete: {s} alert(s) sent.")
        except Exception as exc:
            logger.warning("Single evaluation pass completed with note: %s", exc)
            sys.exit(0)
    else:
        run_daemon(poll_interval=args.interval)
