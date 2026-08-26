"""
Kite Connect data handler.

Implements BaseDataHandler using the kiteconnect library.
Handles authentication (login flow + token exchange), historical OHLCV,
live quotes, and token expiry checks.

Credentials are loaded from .env:
    KITE_API_KEY
    KITE_API_SECRET
    KITE_ACCESS_TOKEN
"""

import logging
import os
import webbrowser
from datetime import date, datetime
from typing import Any

import pandas as pd
from dotenv import load_dotenv, set_key
from kiteconnect import KiteConnect

from data.base import BaseDataHandler
from data.errors import KiteAuthError, KiteDataError, KiteRateLimitError

logger = logging.getLogger(__name__)

# Path to the .env file at the workspace root
_ENV_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), ".env")

# Kite Connect instrument exchange prefix for NSE
_NSE_PREFIX = "NSE:"

# Expected OHLCV column names returned by kiteconnect
_OHLCV_COLUMNS = ["date", "open", "high", "low", "close", "volume"]

# Type alias: symbol → instrument_token
_InstrumentCache = dict[str, int]

SYMBOL_MAP = {
    "RBL BANK": "RBLBANK",
    "RBL": "RBLBANK",
    "UJJIVAN": "UJJIVANSFB",
    "UJJIVAN BANK": "UJJIVANSFB",
    "UJJIVAN SFB": "UJJIVANSFB",
    "SOUTH INDIAN BANK": "SOUTHBANK",
    "BHARAT FORGE": "BHARATFORG",
    "INDSWFTLAB": "INDSWFTLAB",
    "BAJAJ AUTO": "BAJAJ-AUTO",
    "TATA MOTORS": "TATAMOTORS",
    "TATA STEEL": "TATASTEEL",
    "LARSEN & TOUBRO": "LT",
    "L&T": "LT",
}


def normalize_symbol(symbol: str) -> str:
    """Normalize trading symbol names to official Zerodha NSE symbols."""
    if not symbol:
        return ""
    clean = str(symbol).strip().upper()
    if clean in SYMBOL_MAP:
        return SYMBOL_MAP[clean]
    return clean


class KiteHandler(BaseDataHandler):
    """
    Kite Connect implementation of BaseDataHandler.

    Usage:
        handler = KiteHandler()
        handler.is_authenticated()          # raises KiteAuthError if not
        df = handler.fetch_ohlcv("RELIANCE", from_date, to_date)
        quote = handler.fetch_quote("RELIANCE")
    """

    def __init__(self) -> None:
        load_dotenv(_ENV_PATH, override=True)
        self._api_key: str = os.getenv("KITE_API_KEY", "")
        self._api_secret: str = os.getenv("KITE_API_SECRET", "")
        self._access_token: str = os.getenv("KITE_ACCESS_TOKEN", "")

        if not self._api_key:
            raise KiteAuthError(
                "KITE_API_KEY is not set. Add it to your .env file."
            )

        self._kite = KiteConnect(api_key=self._api_key)

        if self._access_token:
            self._kite.set_access_token(self._access_token)

        # Instrument token cache: populated lazily on first use or explicitly
        # via warm_instrument_cache(). Shared across all fetch calls on this
        # instance — the full NSE instrument list is downloaded at most once
        # per KiteHandler lifetime.
        self._instrument_cache: _InstrumentCache = {}

    # ------------------------------------------------------------------
    # Authentication
    # ------------------------------------------------------------------

    def login_flow(self) -> str:
        """
        Interactive login flow for Kite Connect.

        Steps:
        1. Generate the Kite login URL and open it in the default browser.
        2. User logs in and is redirected to the redirect URL with a
           request_token in the query string.
        3. User pastes the request_token here.
        4. Exchange request_token for access_token.
        5. Save access_token to .env so subsequent runs skip this step.

        Returns:
            The new access_token string.

        Raises:
            KiteAuthError: If the token exchange fails.
        """
        login_url = self._kite.login_url()
        logger.info("Opening Kite login URL: %s", login_url)
        print(f"\nOpening browser for Kite login...\n{login_url}\n")
        webbrowser.open(login_url)

        request_token = input(
            "Paste the request_token from the redirect URL and press Enter: "
        ).strip()

        if not request_token:
            raise KiteAuthError("No request_token provided. Login aborted.")

        try:
            session = self._kite.generate_session(
                request_token, api_secret=self._api_secret
            )
        except Exception as exc:
            raise KiteAuthError(
                f"Token exchange failed: {exc}"
            ) from exc

        access_token: str = session["access_token"]
        self._access_token = access_token
        self._kite.set_access_token(access_token)

        # Persist to .env so the next run picks it up automatically
        set_key(_ENV_PATH, "KITE_ACCESS_TOKEN", access_token)
        logger.info("Access token saved to .env")
        print("Login successful. Access token saved to .env.")

        return access_token

    def is_authenticated(self) -> bool:
        """
        Verify the current access token by making a lightweight API call.

        Returns:
            True if the token is valid.

        Raises:
            KiteAuthError: If the token is missing or the API rejects it.
        """
        if not self._access_token:
            raise KiteAuthError(
                "KITE_ACCESS_TOKEN is not set. Run login_flow() first."
            )

        try:
            self._kite.profile()
            return True
        except Exception as exc:
            error_msg = str(exc).lower()
            if "token" in error_msg or "auth" in error_msg or "invalid" in error_msg:
                raise KiteAuthError(
                    f"Access token is expired or invalid. Run login_flow() to re-authenticate. Detail: {exc}"
                ) from exc
            # Re-raise unexpected errors as KiteDataError
            raise KiteDataError(f"Unexpected error during auth check: {exc}") from exc

    # ------------------------------------------------------------------
    # Historical data
    # ------------------------------------------------------------------

    def get_historical(
        self,
        symbol: str,
        from_date: date,
        to_date: date,
        interval: str = "day",
    ) -> pd.DataFrame:
        """
        Fetch historical OHLCV candles for an NSE symbol.

        Args:
            symbol:    NSE trading symbol, e.g. "RELIANCE"
            from_date: Start date (inclusive)
            to_date:   End date (inclusive)
            interval:  Candle interval — "day", "60minute", "15minute", etc.

        Returns:
            DataFrame with columns: [date, open, high, low, close, volume]
            Sorted ascending by date.

        Raises:
            KiteAuthError:      If the token is missing or expired.
            KiteDataError:      If the symbol is invalid or the API errors.
            KiteRateLimitError: If the API rate limit is exceeded.
        """
        symbol = normalize_symbol(symbol)
        if not self._access_token:
            raise KiteAuthError(
                "KITE_ACCESS_TOKEN is not set. Run login_flow() first."
            )

        instrument_token = self._resolve_instrument_token(symbol)

        try:
            records = self._kite.historical_data(
                instrument_token=instrument_token,
                from_date=from_date,
                to_date=to_date,
                interval=interval,
            )
        except Exception as exc:
            self._raise_data_error(exc, symbol)

        if not records:
            raise KiteDataError(
                f"No historical data returned for {symbol} between {from_date} and {to_date}.",
                symbol=symbol,
            )

        df = pd.DataFrame(records)
        # Normalise column names — kiteconnect returns lowercase already
        df = df.rename(columns={"date": "date"})
        # Ensure expected columns exist
        for col in _OHLCV_COLUMNS:
            if col not in df.columns:
                raise KiteDataError(
                    f"Missing column '{col}' in historical data for {symbol}.",
                    symbol=symbol,
                )

        df = df[_OHLCV_COLUMNS].copy()
        df["date"] = pd.to_datetime(df["date"])
        df = df.sort_values("date").reset_index(drop=True)

        logger.info(
            "Fetched %d candles for %s (%s to %s, interval=%s)",
            len(df),
            symbol,
            from_date,
            to_date,
            interval,
        )
        return df

    # Alias to satisfy BaseDataHandler interface
    def fetch_ohlcv(
        self,
        symbol: str,
        from_date: date,
        to_date: date,
        interval: str = "day",
    ) -> pd.DataFrame:
        return self.get_historical(symbol, from_date, to_date, interval)

    # ------------------------------------------------------------------
    # Live quote
    # ------------------------------------------------------------------

    def get_quote(self, symbol: str) -> dict[str, Any]:
        """
        Fetch a live quote for an NSE symbol.

        Args:
            symbol: NSE trading symbol, e.g. "RELIANCE"

        Returns:
            Dict with keys: ltp, volume, open, high, low, close
            All numeric values are floats.

        Raises:
            KiteAuthError:      If the token is missing or expired.
            KiteDataError:      If the symbol is invalid or the API errors.
            KiteRateLimitError: If the API rate limit is exceeded.
        """
        symbol = normalize_symbol(symbol)
        if not self._access_token:
            raise KiteAuthError(
                "KITE_ACCESS_TOKEN is not set. Run login_flow() first."
            )

        instrument_key = f"{_NSE_PREFIX}{symbol}"

        try:
            raw = self._kite.quote([instrument_key])
        except Exception as exc:
            self._raise_data_error(exc, symbol)

        if instrument_key not in raw:
            raise KiteDataError(
                f"No quote data returned for {symbol}.",
                symbol=symbol,
            )

        data = raw[instrument_key]
        ohlc = data.get("ohlc", {})

        quote = {
            "ltp": float(data.get("last_price", 0.0)),
            "volume": int(data.get("volume", 0)),
            "open": float(ohlc.get("open", 0.0)),
            "high": float(ohlc.get("high", 0.0)),
            "low": float(ohlc.get("low", 0.0)),
            "close": float(ohlc.get("close", 0.0)),
        }

        logger.info("Quote for %s: LTP=%.2f, volume=%d", symbol, quote["ltp"], quote["volume"])
        return quote

    # Alias to satisfy BaseDataHandler interface
    def fetch_quote(self, symbol: str) -> dict[str, Any]:
        return self.get_quote(symbol)

    # ------------------------------------------------------------------
    # OHLCV with today's candle (solves pre-6:30 PM data lag)
    # ------------------------------------------------------------------

    def get_ohlcv_with_today(
        self,
        symbol: str,
        months: int = 6,
    ) -> pd.DataFrame:
        """
        Fetch historical OHLCV and append today's candle if not already present.

        The Kite historical API returns yesterday as the last candle before
        ~6:30 PM. This method patches that gap by appending a synthetic
        today candle built from the live quote.

        Logic:
            1. Fetch historical OHLCV from (today - months) to today.
            2. Fetch live quote.
            3. If last row date == today → return as-is (post-6:30 PM, already complete).
            4. If last row date != today AND quote["volume"] > 0 → append today's candle.
            5. If quote["volume"] == 0 → market not open yet, return historical as-is.

        Args:
            symbol: NSE trading symbol, e.g. "RELIANCE"
            months: Number of months of history to fetch (default 6).

        Returns:
            DataFrame with columns: [date, open, high, low, close, volume]
            Sorted ascending by date. Today's candle appended when available.

        Raises:
            KiteAuthError / KiteDataError / KiteRateLimitError on API failure.
        """
        from datetime import timedelta

        today = date.today()
        from_date = today - timedelta(days=months * 30)

        df = self.get_historical(symbol, from_date, today)
        quote = self.get_quote(symbol)

        last_date = df["date"].iloc[-1].date()

        if last_date == today:
            # Historical API already includes today (post-6:30 PM)
            logger.debug("%s: today's candle already present in historical data.", symbol)
            return df

        if quote["volume"] == 0:
            logger.warning(
                "Market not open yet for %s — today's candle not appended", symbol
            )
            return df

        # Build today's candle from the live quote
        today_candle = pd.DataFrame([{
            "date":   pd.Timestamp(today),
            "open":   float(quote["open"]),
            "high":   float(quote["high"]),
            "low":    float(quote["low"]),
            "close":  float(quote["ltp"]),
            "volume": int(quote["volume"]),
        }])

        df = pd.concat([df, today_candle], ignore_index=True)
        logger.info(
            "%s: appended today's candle — open=%.2f high=%.2f low=%.2f "
            "close=%.2f volume=%d",
            symbol,
            quote["open"],
            quote["high"],
            quote["low"],
            quote["ltp"],
            quote["volume"],
        )
        return df

    # Alias
    def fetch_ohlcv_with_today(self, symbol: str, months: int = 6) -> pd.DataFrame:
        return self.get_ohlcv_with_today(symbol, months)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def warm_instrument_cache(self) -> int:
        """
        Pre-load the full NSE instrument list into the in-memory cache.

        Call this once before a parallel scan so every subsequent
        _resolve_instrument_token() call is a pure dict lookup with no
        network round-trip.

        Returns:
            Number of NSE instruments loaded into the cache.

        Raises:
            KiteAuthError / KiteDataError / KiteRateLimitError on API failure.
        """
        if self._instrument_cache:
            logger.debug(
                "Instrument cache already warm (%d entries) — skipping download.",
                len(self._instrument_cache),
            )
            return len(self._instrument_cache)

        try:
            instruments = self._kite.instruments("NSE")
        except Exception as exc:
            self._raise_data_error(exc, "NSE")

        self._instrument_cache = {
            inst["tradingsymbol"]: int(inst["instrument_token"])
            for inst in instruments
            if inst.get("exchange") == "NSE"
        }

        logger.info(
            "Instrument cache warmed: %d NSE symbols loaded.",
            len(self._instrument_cache),
        )
        return len(self._instrument_cache)

    def _resolve_instrument_token(self, symbol: str) -> int:
        """
        Return the Kite instrument token for an NSE symbol.

        Uses the in-memory cache if available; downloads the full NSE
        instrument list exactly once per KiteHandler instance if not.

        Raises:
            KiteDataError: If the symbol is not found on NSE.
        """
        symbol = normalize_symbol(symbol)
        # Fast path — cache already populated
        if self._instrument_cache:
            token = self._instrument_cache.get(symbol)
            if token is None:
                raise KiteDataError(
                    f"Symbol '{symbol}' not found on NSE. Check the trading symbol.",
                    symbol=symbol,
                )
            return token

        # Slow path — first call: download and cache the full instrument list
        logger.debug(
            "Instrument cache empty — downloading NSE instrument list for '%s'.",
            symbol,
        )
        self.warm_instrument_cache()

        token = self._instrument_cache.get(symbol)
        if token is None:
            raise KiteDataError(
                f"Symbol '{symbol}' not found on NSE. Check the trading symbol.",
                symbol=symbol,
            )
        return token

    @staticmethod
    def _raise_data_error(exc: Exception, symbol: str) -> None:
        """
        Classify a kiteconnect exception and re-raise the appropriate custom error.
        Never returns — always raises.
        """
        error_msg = str(exc).lower()

        if "rate" in error_msg or "too many" in error_msg or "429" in error_msg:
            raise KiteRateLimitError(
                f"Kite API rate limit exceeded while fetching {symbol}: {exc}"
            ) from exc

        if (
            "token" in error_msg
            or "auth" in error_msg
            or "invalid" in error_msg
            or "403" in error_msg
            or "401" in error_msg
        ):
            raise KiteAuthError(
                f"Authentication error while fetching {symbol}: {exc}"
            ) from exc

        raise KiteDataError(
            f"API error while fetching {symbol}: {exc}",
            symbol=symbol,
        ) from exc
