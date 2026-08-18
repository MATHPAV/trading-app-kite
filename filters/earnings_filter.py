"""
Earnings Proximity Pre-AI Filter (Rule 9 / A3)

Evaluates whether a candidate stock is within an earnings results window (15 trading sessions).

3-State Architecture:
- KNOWN_CLEAR: Date confirmed outside 15-session window -> PASS (True)
- KNOWN_BLOCKED: Date confirmed inside 15-session window -> REJECT (False), logged to filter_rejections
- UNKNOWN: Date unconfirmed -> DEGRADED PATH (True, flag earnings_degraded=True, 50% position size)

4-Level Date Resolution Hierarchy:
1. Exact Board Meeting Intimation date (from API or database)
2. Prior year reporting date ± 10 calendar days (seasonality)
3. SEBI LODR regulatory deadline (45 days post quarter end)
4. UNKNOWN -> Degraded path
"""

import logging
from datetime import date, datetime, timedelta
from typing import Dict, Any, Optional, Tuple
import pandas as pd

from filters.base_filter import BaseFilter
from journal.journal_db import log_filter_rejection

logger = logging.getLogger(__name__)

# SEBI LODR 45-day quarterly reporting deadlines
# Q1 (ends June 30) -> Aug 14
# Q2 (ends Sept 30) -> Nov 14
# Q3 (ends Dec 31) -> Feb 14
# Q4 (ends Mar 31) -> May 30

def get_sebi_lodr_window(ref_date: date) -> Tuple[date, date]:
    """Return the SEBI LODR probable results window for a given reference date."""
    year = ref_date.year
    month = ref_date.month

    if month in (7, 8): # Q1 window (July 1 - Aug 14)
        return date(year, 7, 1), date(year, 8, 14)
    elif month in (10, 11): # Q2 window (Oct 1 - Nov 14)
        return date(year, 10, 1), date(year, 11, 14)
    elif month in (1, 2): # Q3 window (Jan 1 - Feb 14)
        return date(year, 1, 1), date(year, 2, 14)
    elif month in (4, 5): # Q4 window (April 1 - May 30)
        return date(year, 4, 1), date(year, 5, 30)
    else:
        # Off-season
        return date(year, 1, 1), date(year, 1, 1)

class EarningsFilter(BaseFilter):
    """Pre-AI Earnings Proximity Filter."""

    def __init__(
        self,
        blackout_sessions: int = 15,
        exact_dates_map: Optional[Dict[str, str]] = None,
        historical_dates_map: Optional[Dict[str, str]] = None,
    ) -> None:
        self.blackout_sessions = blackout_sessions
        self.exact_dates_map = exact_dates_map or {}
        self.historical_dates_map = historical_dates_map or {}

    def resolve_earnings_state(
        self, symbol: str, current_date: date
    ) -> Tuple[str, Optional[int], str]:
        """
        Resolve earnings state using 4-level hierarchy.

        Returns:
            Tuple of (state, days_to_results, source_level)
            state: 'KNOWN_CLEAR', 'KNOWN_BLOCKED', 'UNKNOWN'
        """
        # Level 1: Exact Board Meeting Intimation
        if symbol in self.exact_dates_map:
            try:
                res_date = pd.to_datetime(self.exact_dates_map[symbol]).date()
                delta_days = (res_date - current_date).days
                # Approximate 15 trading sessions as ~21 calendar days
                if 0 <= delta_days <= (self.blackout_sessions * 1.4):
                    return "KNOWN_BLOCKED", delta_days, "LEVEL_1_EXACT"
                elif delta_days > (self.blackout_sessions * 1.4) or delta_days < 0:
                    return "KNOWN_CLEAR", delta_days, "LEVEL_1_EXACT"
            except Exception:
                pass

        # Level 2: Historical Seasonality (Prior year date ± 10 calendar days)
        if symbol in self.historical_dates_map:
            try:
                hist_date = pd.to_datetime(self.historical_dates_map[symbol]).date()
                # Projected date in current year
                proj_date = hist_date.replace(year=current_date.year)
                window_start = proj_date - timedelta(days=10)
                window_end = proj_date + timedelta(days=10)
                if window_start <= current_date <= window_end:
                    delta_days = (proj_date - current_date).days
                    return "KNOWN_BLOCKED", delta_days, "LEVEL_2_SEASONALITY"
                elif current_date < window_start or current_date > window_end:
                    delta_days = (proj_date - current_date).days
                    return "KNOWN_CLEAR", delta_days, "LEVEL_2_SEASONALITY"
            except Exception:
                pass

        # Level 3: SEBI LODR Regulatory Deadline Window
        w_start, w_end = get_sebi_lodr_window(current_date)
        if w_start <= current_date <= w_end:
            delta_days = (w_end - current_date).days
            return "KNOWN_BLOCKED", delta_days, "LEVEL_3_SEBI_LODR"

        # Level 4: UNKNOWN -> Degraded path
        return "UNKNOWN", None, "LEVEL_4_UNKNOWN"

    def apply(self, df: pd.DataFrame) -> bool:
        """Evaluate if stock passes earnings filter."""
        if df is None or len(df) == 0:
            return False

        symbol = str(df.attrs.get("symbol", "UNKNOWN"))
        last_date_str = str(df["date"].iloc[-1])
        try:
            curr_date = pd.to_datetime(last_date_str).date()
        except Exception:
            curr_date = date.today()

        state, days_to_results, source = self.resolve_earnings_state(symbol, curr_date)

        if state == "KNOWN_BLOCKED":
            logger.warning(
                "Filter REJECT [EARNINGS_PROXIMITY]: symbol=%s days_to_results=%s source=%s",
                symbol, days_to_results, source
            )
            # Audit log to filter_rejections table
            try:
                log_filter_rejection(
                    scan_date=curr_date.isoformat(),
                    symbol=symbol,
                    rule="EARNINGS_PROXIMITY",
                    trigger_value=float(days_to_results) if days_to_results is not None else 0.0,
                    threshold=float(self.blackout_sessions),
                )
            except Exception as e:
                logger.error("Failed to log filter rejection: %s", e)
            return False

        elif state == "UNKNOWN":
            logger.info(
                "Filter DEGRADED [EARNINGS_DATE_UNKNOWN]: symbol=%s. Position size reduced 50%%.",
                symbol
            )
            # Store metadata on df attributes for downstream position sizing
            df.attrs["earnings_degraded"] = True
            return True

        else: # KNOWN_CLEAR
            df.attrs["earnings_degraded"] = False
            return True
