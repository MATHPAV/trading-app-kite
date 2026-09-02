"""
Time Utils — IST timezone helper functions for Streamlit Cloud and local servers.

Streamlit Cloud Linux servers operate in UTC timezone by default.
These functions ensure market hours checks, timestamps, and date boundaries
are always accurately calculated in Indian Standard Time (IST, UTC+5:30).
"""

from datetime import datetime, timezone, timedelta, time as dt_time

IST = timezone(timedelta(hours=5, minutes=30))


def get_ist_now() -> datetime:
    """Return current datetime in Indian Standard Time (IST)."""
    return datetime.now(IST)


def get_ist_time() -> dt_time:
    """Return current time of day in Indian Standard Time (IST)."""
    return datetime.now(IST).time()


def get_ist_date():
    """Return current date in Indian Standard Time (IST)."""
    return datetime.now(IST).date()


def is_market_open() -> bool:
    """
    Return True if current IST time is between 9:15 AM and 3:30 PM IST on Mon-Fri.
    Works accurately regardless of server host timezone (UTC or local).
    """
    now_ist = datetime.now(IST)
    if now_ist.weekday() >= 5:  # Saturday (5) or Sunday (6)
        return False
    return dt_time(9, 15) <= now_ist.time() <= dt_time(15, 30)
