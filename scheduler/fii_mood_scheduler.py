"""
FII & Market Mood Scheduler — runs daily at 7:30 PM IST via Windows Task Scheduler.

This script is designed to be called by Windows Task Scheduler.
It fetches FII positioning + option chain data from NSE and stores to SQLite.

Setup (run once in elevated PowerShell):
    schtasks /create /tn "TradeAI_FII_Mood" /tr "python C:\trading-app-kite\scheduler\fii_mood_scheduler.py" /sc daily /st 19:30 /f

To verify:
    schtasks /query /tn "TradeAI_FII_Mood"

To delete:
    schtasks /delete /tn "TradeAI_FII_Mood" /f
"""

import sys
import logging
from datetime import datetime, time as dt_time
from pathlib import Path

# Add project root to path
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_PROJECT_ROOT))

from dotenv import load_dotenv
load_dotenv(_PROJECT_ROOT / ".env", override=True)

# Configure logging
log_path = _PROJECT_ROOT / "logs"
log_path.mkdir(exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.FileHandler(log_path / "fii_mood_scheduler.log"),
        logging.StreamHandler(),
    ],
)
logger = logging.getLogger(__name__)


def is_trading_day() -> bool:
    """Check if today is a trading day (Mon-Fri, not a known holiday)."""
    today = datetime.now()
    # Skip weekends
    if today.weekday() >= 5:  # Saturday=5, Sunday=6
        logger.info("Weekend — skipping")
        return False
    # TODO: add NSE holiday calendar check
    return True


def main():
    """Run the FII + Market Mood pipeline."""
    logger.info("=" * 60)
    logger.info("FII & Market Mood Scheduler — starting")
    logger.info(f"Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S IST')}")
    logger.info("=" * 60)

    if not is_trading_day():
        logger.info("Not a trading day — exiting")
        return

    try:
        from data.market_data_pipeline import run_pipeline

        result = run_pipeline()

        # Log results
        if result.get("fii_result"):
            fii = result["fii_result"]
            logger.info(
                f"FII Matrix: {fii['equity_stance']}/{fii['futures_stance']}/{fii['options_stance']} "
                f"→ {fii['classification']}"
            )
        else:
            logger.warning("FII data fetch FAILED")

        if result.get("mood_result"):
            mood = result["mood_result"]
            logger.info(
                f"Market Mood: PCR={mood['pcr']}, MaxPain={mood['max_pain']}, "
                f"Composite={mood['composite_mood']}"
            )
        else:
            logger.warning("Market Mood fetch FAILED")

        if result.get("errors"):
            for err in result["errors"]:
                logger.error(f"Pipeline error: {err}")

        # Send Telegram notification
        try:
            from alerts.telegram_bot import send_message, is_configured
            if is_configured():
                fii_res = result.get("fii_result") or {}
                mood_res = result.get("mood_result") or {}
                fii_cls = fii_res.get("classification", "UNAVAILABLE")
                mood_cls = mood_res.get("composite_mood", "UNAVAILABLE")
                pcr = mood_res.get("pcr", "—")

                msg = (
                    f"📊 <b>EOD Market Data — {datetime.now().strftime('%d %b %Y')}</b>\n\n"
                    f"<b>FII Positioning:</b> {fii_cls}\n"
                    f"<b>Market Mood:</b> {mood_cls}\n"
                    f"<b>PCR:</b> {pcr}\n"
                )

                if mood_res:
                    msg += (
                        f"<b>Support (Max Put OI):</b> {mood_res.get('max_put_strike', '—')}\n"
                        f"<b>Resistance (Max Call OI):</b> {mood_res.get('max_call_strike', '—')}\n"
                        f"<b>Max Pain:</b> {mood_res.get('max_pain', '—')}\n"
                    )

                if result.get("errors"):
                    msg += f"\n⚠️ <i>Warnings: {', '.join(result['errors'])}</i>"

                send_message(msg)
                logger.info("Telegram notification sent")
        except Exception as tg_err:
            logger.warning(f"Telegram notification failed: {tg_err}")

    except Exception as e:
        logger.error(f"Pipeline crashed: {e}", exc_info=True)

    logger.info("Scheduler run complete")


if __name__ == "__main__":
    main()
