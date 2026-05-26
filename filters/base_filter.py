"""
Abstract base class for all stock filters.

Every filter must implement apply(df) -> bool.
The filter engine calls apply() for each stock's OHLCV DataFrame and
includes the stock in the shortlist only if ALL active filters return True.
"""

from abc import ABC, abstractmethod

import pandas as pd


class BaseFilter(ABC):
    """
    Abstract filter interface.

    Subclasses must implement apply(df) -> bool.

    Convention:
        - df has columns: date, open, high, low, close, volume
        - df is sorted ascending by date (oldest row first)
        - df has at least 200 rows for EMA-200 to be meaningful
        - apply() must never raise — return False on bad data
    """

    @property
    def name(self) -> str:
        """Human-readable filter name used in logs."""
        return self.__class__.__name__

    @abstractmethod
    def apply(self, df: pd.DataFrame) -> bool:
        """
        Evaluate whether a stock passes this filter.

        Args:
            df: OHLCV DataFrame with columns [date, open, high, low, close, volume].
                Sorted ascending by date.

        Returns:
            True  — stock passes this filter, keep in shortlist.
            False — stock fails this filter, exclude from shortlist.
        """
        ...
