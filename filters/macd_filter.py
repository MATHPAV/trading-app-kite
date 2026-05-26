"""
MACD Filter — MACD line must be above the signal line.

Standard parameters:
  - MACD line  = EMA(12) − EMA(26)
  - Signal line = EMA(9) of MACD line
  - Histogram  = MACD − Signal  (not used for filtering, computed for completeness)

Uses ewm(span=N, adjust=False).mean() — same as TradingView.
"""

import logging

import pandas as pd

from filters.base_filter import BaseFilter

logger = logging.getLogger(__name__)

_MIN_ROWS = 35  # 26 for slow EMA + 9 for signal to stabilise


class MACDFilter(BaseFilter):
    """
    Pass when MACD[-1] > Signal[-1].
    """

    def apply(self, df: pd.DataFrame) -> bool:
        if len(df) < _MIN_ROWS:
            logger.debug(
                "%s: insufficient data (%d rows, need %d) — failing stock",
                self.name,
                len(df),
                _MIN_ROWS,
            )
            return False

        try:
            close = df["close"]

            ema12 = close.ewm(span=12, adjust=False).mean()
            ema26 = close.ewm(span=26, adjust=False).mean()
            macd_line = ema12 - ema26
            signal_line = macd_line.ewm(span=9, adjust=False).mean()

            latest_macd = macd_line.iloc[-1]
            latest_signal = signal_line.iloc[-1]

            result = bool(latest_macd > latest_signal)

            logger.debug(
                "%s: MACD=%.4f Signal=%.4f → %s",
                self.name,
                latest_macd,
                latest_signal,
                "PASS" if result else "FAIL",
            )
            return result

        except (KeyError, IndexError, TypeError) as exc:
            logger.warning("%s: error applying filter — %s", self.name, exc)
            return False
