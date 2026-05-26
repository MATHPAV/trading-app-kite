"""
EMA Filter — two conditions must both be true:
  1. Latest close price is above the 200-period EMA
  2. EMA-20 is above EMA-50

Uses ewm(span=N, adjust=False).mean() — same formula as TradingView.
"""

import logging

import pandas as pd

from filters.base_filter import BaseFilter

logger = logging.getLogger(__name__)

# Minimum rows needed for EMA-200 to be meaningful
_MIN_ROWS = 200


class EMAFilter(BaseFilter):
    """
    Pass when:
      - close[-1] > EMA(200)[-1]
      - EMA(20)[-1] > EMA(50)[-1]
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

            ema20 = close.ewm(span=20, adjust=False).mean()
            ema50 = close.ewm(span=50, adjust=False).mean()
            ema200 = close.ewm(span=200, adjust=False).mean()

            latest_close = close.iloc[-1]
            latest_ema20 = ema20.iloc[-1]
            latest_ema50 = ema50.iloc[-1]
            latest_ema200 = ema200.iloc[-1]

            price_above_200 = latest_close > latest_ema200
            ema20_above_ema50 = latest_ema20 > latest_ema50

            result = bool(price_above_200 and ema20_above_ema50)

            logger.debug(
                "%s: close=%.2f EMA20=%.2f EMA50=%.2f EMA200=%.2f → %s",
                self.name,
                latest_close,
                latest_ema20,
                latest_ema50,
                latest_ema200,
                "PASS" if result else "FAIL",
            )
            return result

        except (KeyError, IndexError, TypeError) as exc:
            logger.warning("%s: error applying filter — %s", self.name, exc)
            return False
