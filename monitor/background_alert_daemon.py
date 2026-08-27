"""
Headless Background Alert Daemon — TradeAI v4.0

Runs continuously in the background (headless), independent of the Streamlit UI.
Monitors both:
  1. Open positions in Trading Journal (SL breach, Target 1, Target 2 hit)
  2. Candidate stocks in Watchlist pool (Entry zone proximity, SL breach, Target 1 hit)

Dispatches real-time alerts to Telegram even when the web application is closed
or logged out.
"""

import sys
import time
import logging
from datetime import datetime, time as dt_time
from pathlib import Path

# Ensure project root is in sys.path
sys.path.insert(0, str(Path(__file__).parent.parent))

from data.kite_handler import KiteHandler, normalize_symbol
from journal.journal_db import get_open_trades
from scanner.scan_history import get_sonnet_watchlist
from alerts.telegram_bot import send_message, is_configured
from alerts.event_alerts import format_sl_alert, format_target_alert

log_dir = Path(__file__).parent.parent / "logs"
log_dir.mkdir(exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.FileHandler(log_dir / "background_alert_daemon.log"),
        logging.StreamHandler(),
    ],
)
logger = logging.getLogger("BackgroundAlertDaemon")

# In-memory deduplication set for fired alerts during the market session
_FIRED_ALERTS: set[str] = set()


def is_market_open() -> bool:
    now = datetime.now()
    if now.weekday() >= 5:  # Saturday = 5, Sunday = 6
        return False
    return dt_time(9, 15) <= now.time() <= dt_time(15, 30)


def evaluate_alerts(handler: KiteHandler) -> int:
    """Evaluate price thresholds for open trades and watchlist candidates."""
    sent_count = 0

    # ─── 1. Open Positions (Journal Trades) ───
    try:
        open_trades = get_open_trades()
        for trade in open_trades:
            sym = normalize_symbol(trade["symbol"])
            sl = float(trade["sl"])
            t1 = float(trade["t1"])
            t2 = float(trade.get("t2")) if trade.get("t2") else None
            entry_price = float(trade.get("entry_price", 0))

            try:
                q = handler.get_quote(sym)
                cmp = q["ltp"]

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

        for candidate in watchlist:
            sym = normalize_symbol(candidate["symbol"])
            if sym in open_symbols:
                continue  # Already monitored as open position

            entry = candidate.get("entry")
            sl = candidate.get("sl")
            t1 = candidate.get("t1")

            if not entry or not sl:
                continue

            entry_f = float(entry)
            sl_f = float(sl)
            t1_f = float(t1) if t1 else None

            try:
                q = handler.get_quote(sym)
                cmp = q["ltp"]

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

    return sent_count


def run_daemon(poll_interval: int = 30):
    """Main daemon polling loop."""
    logger.info("Starting Headless Background Alert Daemon (Poll interval: %ds)...", poll_interval)

    if not is_configured():
        logger.error("Telegram bot is not configured in .env. Exiting daemon.")
        return

    try:
        handler = KiteHandler()
        logger.info("KiteHandler initialized successfully for background monitoring.")
    except Exception as exc:
        logger.error("KiteHandler initialization failed: %s. Exiting daemon.", exc)
        return

    last_reset_date = datetime.now().date()

    while True:
        try:
            current_date = datetime.now().date()
            if current_date != last_reset_date:
                # Reset fired alert memory daily at midnight
                _FIRED_ALERTS.clear()
                last_reset_date = current_date
                logger.info("New trading day detected — cleared daily fired alert memory.")

            if is_market_open():
                sent = evaluate_alerts(handler)
                if sent > 0:
                    logger.info("Dispatched %d alert(s) to Telegram.", sent)
            else:
                logger.debug("Outside market hours (9:15 AM - 3:30 PM) — skipping evaluation tick.")

        except Exception as loop_exc:
            logger.error("Unexpected error in alert daemon loop: %s", loop_exc)

        time.sleep(poll_interval)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Headless Background Alert Daemon")
    parser.add_argument("--once", action="store_true", help="Run a single evaluation pass and exit")
    parser.add_argument("--interval", type=int, default=30, help="Polling interval in seconds (default: 30)")
    args = parser.parse_args()

    if args.once:
        logger.info("Running single evaluation pass...")
        if not is_configured():
            logger.warning("Telegram bot or Kite credentials missing — skipping single evaluation pass cleanly.")
            sys.exit(0)
        try:
            h = KiteHandler()
            s = evaluate_alerts(h)
            print(f"Single pass complete: {s} alert(s) sent.")
        except Exception as exc:
            logger.warning("Single evaluation pass skipped cleanly: %s", exc)
            sys.exit(0)
    else:
        run_daemon(poll_interval=args.interval)
