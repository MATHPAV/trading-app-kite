"""
RSI Filter — RSI(14) must be between RSI_MIN and RSI_MAX (from config).

Uses Wilder smoothing: ewm(alpha=1/14, min_periods=14, adjust=False)
— same formula as TradingView.
"""

import logging

import pandas as pd

import config
from filters.base_filter import BaseFilter

logger = logging.getLogger(__name__)

_RSI_PERIOD = 14
_MIN_ROWS = _RSI_PERIOD + 1  # need at least one delta


class RSIFilter(BaseFilter):
    """
    Pass when RSI_MIN <= RSI(14) <= RSI_MAX.

    Thresholds are read from config at instantiation time so that
    changing config.py takes effect without restarting.
    """

    def __init__(
        self,
        min_rsi: float | None = None,
        max_rsi: float | None = None,
    ) -> None:
        self.min_rsi: float = min_rsi if min_rsi is not None else config.RSI_MIN
        self.max_rsi: float = max_rsi if max_rsi is not None else config.RSI_MAX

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
            delta = close.diff()

            gain = delta.clip(lower=0)
            loss = (-delta).clip(lower=0)

            avg_gain = gain.ewm(
                alpha=1 / _RSI_PERIOD,
                min_periods=_RSI_PERIOD,
                adjust=False,
            ).mean()
            avg_loss = loss.ewm(
                alpha=1 / _RSI_PERIOD,
                min_periods=_RSI_PERIOD,
                adjust=False,
            ).mean()

            # Avoid division by zero — if avg_loss is 0, RSI is 100
            rs = avg_gain / avg_loss.replace(0, float("nan"))
            rsi = 100 - (100 / (1 + rs))

            latest_rsi = rsi.iloc[-1]

            if pd.isna(latest_rsi):
                logger.debug("%s: RSI is NaN — failing stock", self.name)
                return False

            result = bool(self.min_rsi <= latest_rsi <= self.max_rsi)

            logger.debug(
                "%s: RSI=%.2f (min=%.1f max=%.1f) → %s",
                self.name,
                latest_rsi,
                self.min_rsi,
                self.max_rsi,
                "PASS" if result else "FAIL",
            )
            return result

        except (KeyError, IndexError, TypeError) as exc:
            logger.warning("%s: error applying filter — %s", self.name, exc)
            return False
