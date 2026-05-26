"""
Volume Filter — today's volume must exceed VOLUME_MULTIPLIER × 20-day average.

The 20-day average is computed on the last 21 rows (rows[-21:-1]) so that
today's volume is not included in its own average.
"""

import logging

import pandas as pd

import config
from filters.base_filter import BaseFilter

logger = logging.getLogger(__name__)

_LOOKBACK = 20   # days for rolling average
_MIN_ROWS = _LOOKBACK + 1  # need at least one day beyond the lookback window


class VolumeFilter(BaseFilter):
    """
    Pass when volume[-1] > VOLUME_MULTIPLIER × mean(volume[-21:-1]).
    """

    def __init__(self, multiplier: float | None = None) -> None:
        self.multiplier: float = (
            multiplier if multiplier is not None else config.VOLUME_MULTIPLIER
        )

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
            volume = df["volume"]

            today_volume = volume.iloc[-1]
            avg_volume = volume.iloc[-(_LOOKBACK + 1) : -1].mean()

            if avg_volume == 0 or pd.isna(avg_volume):
                logger.debug("%s: avg volume is zero/NaN — failing stock", self.name)
                return False

            result = bool(today_volume > self.multiplier * avg_volume)

            logger.debug(
                "%s: today_vol=%d avg_vol=%.0f multiplier=%.1f threshold=%.0f → %s",
                self.name,
                today_volume,
                avg_volume,
                self.multiplier,
                self.multiplier * avg_volume,
                "PASS" if result else "FAIL",
            )
            return result

        except (KeyError, IndexError, TypeError) as exc:
            logger.warning("%s: error applying filter — %s", self.name, exc)
            return False
