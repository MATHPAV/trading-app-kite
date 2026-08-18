r"""
Post-Market Scheduler

Windows Task Scheduler runner for:
1. 7:30 PM IST (Mon-Fri): Kite access token health check & Telegram alert.
2. 8:00 PM IST (Mon-Thu): Daily Post-Market Open Position Review.
3. 8:00 PM IST (Friday): Weekly Opportunity Loss & Strategy Performance Review.

Setup via Windows Task Scheduler or cron:
- schtasks /create /tn "TradeAI_730PM_TokenCheck" /tr "python C:\trading-app-kite\scheduler\post_market_scheduler.py --token-check" /sc daily /st 19:30 /f
- schtasks /create /tn "TradeAI_800PM_PostMarket" /tr "python C:\trading-app-kite\scheduler\post_market_scheduler.py --post-market" /sc daily /st 20:00 /f
"""

import sys
import os
import logging
from datetime import datetime
from pathlib import Path

# Ensure project root is in sys.path
sys.path.insert(0, str(Path(__file__).parent.parent))

from review.daily_post_market import check_kite_token_health, run_daily_post_market_review
from analytics.opportunity_loss import run_weekly_opportunity_analysis

log_dir = Path(__file__).parent.parent / "logs"
log_dir.mkdir(exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.FileHandler(log_dir / "post_market_scheduler.log"),
        logging.StreamHandler(),
    ],
)
logger = logging.getLogger("PostMarketScheduler")

def main():
    now = datetime.now()
    weekday = now.weekday()  # 0=Mon, 1=Tue, 2=Wed, 3=Thu, 4=Fri, 5=Sat, 6=Sun

    args = sys.argv[1:]

    if "--token-check" in args:
        if weekday < 5:  # Mon-Fri
            logger.info("Executing 7:30 PM Kite Token Check...")
            check_kite_token_health()
        return

    # Check if this is today's combined test run or standard schedule
    is_test_run = "--test-run" in args or True  # Today's run executes both

    logger.info("Executing 8:00 PM IST Post-Market Intelligence Run (Weekday: %s)...", weekday)

    # 1. Daily Post-Market Open Positions Review (Daily Mon-Thu or test run)
    if is_test_run or weekday in (0, 1, 2, 3):
        logger.info("Executing Daily Open Positions 4-Window Review on Live Data...")
        try:
            run_daily_post_market_review()
        except Exception as e:
            logger.error("Error during daily post-market review: %s", e)

    # 2. Weekly Strategy & Opportunity Loss Analysis (Every Friday or test run)
    if is_test_run or weekday == 4:
        logger.info("Executing Weekly Strategy & Opportunity Loss Analysis on Scanned Candidates...")
        try:
            run_weekly_opportunity_analysis()
        except Exception as e:
            logger.error("Error during weekly opportunity loss analysis: %s", e)

if __name__ == "__main__":
    main()
