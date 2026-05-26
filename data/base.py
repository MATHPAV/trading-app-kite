"""
Abstract base interface for market data providers.

All concrete data handlers (e.g. KiteHandler) must implement this interface.
This ensures the rest of the app is decoupled from the specific data source.
"""

from abc import ABC, abstractmethod
from datetime import date
from typing import Any

import pandas as pd


class BaseDataHandler(ABC):
    """
    Abstract interface for market data access.

    Concrete implementations must provide:
    - fetch_ohlcv()  — historical OHLCV candles as a DataFrame
    - fetch_quote()  — live quote dict with LTP, volume, OHLC
    - is_authenticated() — token validity check
    """

    @abstractmethod
    def fetch_ohlcv(
        self,
        symbol: str,
        from_date: date,
        to_date: date,
        interval: str = "day",
    ) -> pd.DataFrame:
        """
        Fetch historical OHLCV candles for a given symbol.

        Args:
            symbol:    NSE trading symbol, e.g. "RELIANCE"
            from_date: Start date (inclusive)
            to_date:   End date (inclusive)
            interval:  Candle interval — "day", "60minute", "15minute", etc.

        Returns:
            DataFrame with columns: [date, open, high, low, close, volume]
            Rows are sorted ascending by date.

        Raises:
            KiteAuthError:     If the access token is missing or expired.
            KiteDataError:     If the symbol is invalid or the API returns an error.
            KiteRateLimitError: If the API rate limit is exceeded.
        """
        ...

    @abstractmethod
    def fetch_quote(self, symbol: str) -> dict[str, Any]:
        """
        Fetch a live quote for a given symbol.

        Args:
            symbol: NSE trading symbol, e.g. "RELIANCE"

        Returns:
            Dict with keys: ltp, volume, open, high, low, close
            All numeric values are floats.

        Raises:
            KiteAuthError:     If the access token is missing or expired.
            KiteDataError:     If the symbol is invalid or the API returns an error.
            KiteRateLimitError: If the API rate limit is exceeded.
        """
        ...

    @abstractmethod
    def is_authenticated(self) -> bool:
        """
        Check whether the current access token is valid.

        Returns:
            True if authenticated and token is not expired.

        Raises:
            KiteAuthError: If the token is missing or expired.
        """
        ...
