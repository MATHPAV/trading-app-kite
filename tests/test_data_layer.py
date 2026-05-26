"""
Tests for the data layer (Task 1).

Unit tests run without live Kite credentials — all Kite API calls are mocked.
Integration tests require a valid KITE_ACCESS_TOKEN and are skipped by default.

Run unit tests only (default):
    pytest tests/test_data_layer.py -v

Run integration tests (requires live credentials in .env):
    pytest tests/test_data_layer.py -v --integration
"""

import os
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def mock_env(monkeypatch):
    """Inject fake Kite credentials into the environment."""
    monkeypatch.setenv("KITE_API_KEY", "fake_api_key")
    monkeypatch.setenv("KITE_API_SECRET", "fake_api_secret")
    monkeypatch.setenv("KITE_ACCESS_TOKEN", "fake_access_token")


@pytest.fixture()
def mock_kite_connect(mock_env):
    """
    Return a KiteHandler with the underlying KiteConnect object fully mocked.
    The mock is pre-configured with sensible defaults for all API methods.
    """
    with patch("data.kite_handler.KiteConnect") as MockKC:
        mock_kc_instance = MagicMock()
        MockKC.return_value = mock_kc_instance

        # profile() succeeds — token is valid
        mock_kc_instance.profile.return_value = {"user_id": "ZV1234"}

        # instruments() returns a minimal NSE instrument list
        mock_kc_instance.instruments.return_value = [
            {
                "tradingsymbol": "RELIANCE",
                "exchange": "NSE",
                "instrument_token": 738561,
            },
            {
                "tradingsymbol": "INFY",
                "exchange": "NSE",
                "instrument_token": 408065,
            },
            {
                "tradingsymbol": "TCS",
                "exchange": "NSE",
                "instrument_token": 2953217,
            },
        ]

        # historical_data() returns 130 daily candles
        candles = [
            {
                "date": date(2024, 1, 1) + timedelta(days=i),
                "open": 2800.0 + i,
                "high": 2850.0 + i,
                "low": 2750.0 + i,
                "close": 2820.0 + i,
                "volume": 1_000_000 + i * 100,
            }
            for i in range(130)
        ]
        mock_kc_instance.historical_data.return_value = candles

        # quote() returns a live quote
        mock_kc_instance.quote.return_value = {
            "NSE:RELIANCE": {
                "last_price": 2847.50,
                "volume": 3_500_000,
                "ohlc": {
                    "open": 2810.0,
                    "high": 2860.0,
                    "low": 2800.0,
                    "close": 2830.0,
                },
            }
        }

        # Import here so the patch is active during construction
        from data.kite_handler import KiteHandler

        handler = KiteHandler()
        yield handler, mock_kc_instance


# ---------------------------------------------------------------------------
# 1.1 — Custom exceptions
# ---------------------------------------------------------------------------


class TestCustomExceptions:
    def test_kite_auth_error_default_message(self):
        from data.errors import KiteAuthError

        err = KiteAuthError()
        assert "authentication" in str(err).lower() or "auth" in str(err).lower()

    def test_kite_auth_error_custom_message(self):
        from data.errors import KiteAuthError

        err = KiteAuthError("Token expired")
        assert "Token expired" in str(err)

    def test_kite_data_error_includes_symbol(self):
        from data.errors import KiteDataError

        err = KiteDataError("Not found", symbol="RELIANCE")
        assert "RELIANCE" in str(err)

    def test_kite_data_error_no_symbol(self):
        from data.errors import KiteDataError

        err = KiteDataError("Generic error")
        assert "Generic error" in str(err)

    def test_kite_rate_limit_error_default_message(self):
        from data.errors import KiteRateLimitError

        err = KiteRateLimitError()
        assert "rate" in str(err).lower() or "limit" in str(err).lower()

    def test_exceptions_are_exception_subclasses(self):
        from data.errors import KiteAuthError, KiteDataError, KiteRateLimitError

        assert issubclass(KiteAuthError, Exception)
        assert issubclass(KiteDataError, Exception)
        assert issubclass(KiteRateLimitError, Exception)


# ---------------------------------------------------------------------------
# 1.2 — Abstract base interface
# ---------------------------------------------------------------------------


class TestBaseDataHandler:
    def test_cannot_instantiate_abstract_class(self):
        from data.base import BaseDataHandler

        with pytest.raises(TypeError):
            BaseDataHandler()  # type: ignore[abstract]

    def test_concrete_subclass_must_implement_all_methods(self):
        from data.base import BaseDataHandler

        class Incomplete(BaseDataHandler):
            pass  # missing all abstract methods

        with pytest.raises(TypeError):
            Incomplete()  # type: ignore[abstract]

    def test_concrete_subclass_with_all_methods_instantiates(self):
        from data.base import BaseDataHandler

        class Concrete(BaseDataHandler):
            def fetch_ohlcv(self, symbol, from_date, to_date, interval="day"):
                return pd.DataFrame()

            def fetch_quote(self, symbol):
                return {}

            def is_authenticated(self):
                return True

        obj = Concrete()
        assert obj.is_authenticated() is True


# ---------------------------------------------------------------------------
# 1.3 — KiteHandler construction
# ---------------------------------------------------------------------------


class TestKiteHandlerConstruction:
    def test_raises_auth_error_when_api_key_missing(self, monkeypatch):
        monkeypatch.setenv("KITE_API_KEY", "")
        monkeypatch.setenv("KITE_API_SECRET", "")
        monkeypatch.setenv("KITE_ACCESS_TOKEN", "")

        with patch("data.kite_handler.load_dotenv"):  # prevent .env from overriding
            with patch("data.kite_handler.KiteConnect"):
                from data.kite_handler import KiteHandler
                from data.errors import KiteAuthError

                with pytest.raises(KiteAuthError):
                    KiteHandler()

    def test_constructs_successfully_with_valid_env(self, mock_kite_connect):
        handler, _ = mock_kite_connect
        assert handler is not None


# ---------------------------------------------------------------------------
# 1.3 — is_authenticated()
# ---------------------------------------------------------------------------


class TestIsAuthenticated:
    def test_returns_true_when_token_valid(self, mock_kite_connect):
        handler, mock_kc = mock_kite_connect
        assert handler.is_authenticated() is True
        mock_kc.profile.assert_called_once()

    def test_raises_auth_error_when_token_missing(self, mock_env):
        """Token is set to empty string after construction."""
        with patch("data.kite_handler.KiteConnect") as MockKC:
            mock_kc_instance = MagicMock()
            MockKC.return_value = mock_kc_instance
            mock_kc_instance.profile.return_value = {"user_id": "ZV1234"}

            from data.kite_handler import KiteHandler
            from data.errors import KiteAuthError

            handler = KiteHandler()
            handler._access_token = ""  # simulate missing token

            with pytest.raises(KiteAuthError):
                handler.is_authenticated()

    def test_raises_auth_error_when_api_rejects_token(self, mock_kite_connect):
        from data.errors import KiteAuthError

        handler, mock_kc = mock_kite_connect
        mock_kc.profile.side_effect = Exception("Invalid token")

        with pytest.raises(KiteAuthError):
            handler.is_authenticated()

    def test_raises_auth_error_on_expired_token(self, mock_kite_connect):
        from data.errors import KiteAuthError

        handler, mock_kc = mock_kite_connect
        mock_kc.profile.side_effect = Exception("auth token expired")

        with pytest.raises(KiteAuthError):
            handler.is_authenticated()


# ---------------------------------------------------------------------------
# 1.3 — Error classification (_raise_data_error)
# ---------------------------------------------------------------------------


class TestErrorClassification:
    def test_rate_limit_classified(self, mock_kite_connect):
        """A 429 / 'too many requests' error maps to KiteRateLimitError."""
        from data.errors import KiteRateLimitError

        handler, mock_kc = mock_kite_connect
        mock_kc.historical_data.side_effect = Exception("429 Too Many Requests")

        with pytest.raises(KiteRateLimitError):
            handler.get_historical("RELIANCE", date(2024, 1, 1), date(2024, 6, 30))

    def test_auth_error_classified(self, mock_kite_connect):
        """A 403 / token error on a data call maps to KiteAuthError."""
        from data.errors import KiteAuthError

        handler, mock_kc = mock_kite_connect
        mock_kc.historical_data.side_effect = Exception("403 Forbidden: invalid token")

        with pytest.raises(KiteAuthError):
            handler.get_historical("RELIANCE", date(2024, 1, 1), date(2024, 6, 30))

    def test_generic_api_error_classified_as_data_error(self, mock_kite_connect):
        """An unrecognised API error maps to KiteDataError (not auth or rate limit)."""
        from data.errors import KiteDataError

        handler, mock_kc = mock_kite_connect
        mock_kc.historical_data.side_effect = Exception("Internal server error")

        with pytest.raises(KiteDataError):
            handler.get_historical("RELIANCE", date(2024, 1, 1), date(2024, 6, 30))


# ---------------------------------------------------------------------------
# 1.3 — get_historical() / fetch_ohlcv()
# ---------------------------------------------------------------------------


class TestGetHistorical:
    def test_returns_dataframe_with_correct_columns(self, mock_kite_connect):
        handler, _ = mock_kite_connect
        df = handler.get_historical(
            "RELIANCE",
            date(2024, 1, 1),
            date(2024, 6, 30),
        )
        assert isinstance(df, pd.DataFrame)
        assert list(df.columns) == ["date", "open", "high", "low", "close", "volume"]

    def test_returns_130_rows(self, mock_kite_connect):
        handler, _ = mock_kite_connect
        df = handler.get_historical(
            "RELIANCE",
            date(2024, 1, 1),
            date(2024, 6, 30),
        )
        assert len(df) == 130

    def test_shape_satisfies_6_months_requirement(self, mock_kite_connect):
        """6 months of daily data should have 120+ rows and exactly 6 columns."""
        handler, _ = mock_kite_connect
        df = handler.get_historical(
            "RELIANCE",
            date(2024, 1, 1),
            date(2024, 6, 30),
        )
        rows, cols = df.shape
        assert rows >= 120, f"Expected 120+ rows, got {rows}"
        assert cols == 6, f"Expected 6 columns, got {cols}"

    def test_date_column_is_datetime(self, mock_kite_connect):
        handler, _ = mock_kite_connect
        df = handler.get_historical("RELIANCE", date(2024, 1, 1), date(2024, 6, 30))
        assert pd.api.types.is_datetime64_any_dtype(df["date"])

    def test_sorted_ascending_by_date(self, mock_kite_connect):
        handler, _ = mock_kite_connect
        df = handler.get_historical("RELIANCE", date(2024, 1, 1), date(2024, 6, 30))
        assert df["date"].is_monotonic_increasing

    def test_raises_data_error_for_unknown_symbol(self, mock_kite_connect):
        from data.errors import KiteDataError

        handler, mock_kc = mock_kite_connect
        # instruments() returns no match for UNKNOWN
        mock_kc.instruments.return_value = []

        with pytest.raises(KiteDataError):
            handler.get_historical("UNKNOWN", date(2024, 1, 1), date(2024, 6, 30))

    def test_raises_auth_error_when_token_missing(self, mock_kite_connect):
        from data.errors import KiteAuthError

        handler, _ = mock_kite_connect
        handler._access_token = ""

        with pytest.raises(KiteAuthError):
            handler.get_historical("RELIANCE", date(2024, 1, 1), date(2024, 6, 30))

    def test_raises_data_error_when_api_returns_empty(self, mock_kite_connect):
        from data.errors import KiteDataError

        handler, mock_kc = mock_kite_connect
        mock_kc.historical_data.return_value = []

        with pytest.raises(KiteDataError):
            handler.get_historical("RELIANCE", date(2024, 1, 1), date(2024, 6, 30))

    def test_ohlcv_columns_validated(self, mock_kite_connect):
        """Missing column in API response raises KiteDataError."""
        from data.errors import KiteDataError

        handler, mock_kc = mock_kite_connect
        # Return candles that are missing the 'volume' column
        mock_kc.historical_data.return_value = [
            {
                "date": date(2024, 1, 1) + timedelta(days=i),
                "open": 2800.0 + i,
                "high": 2850.0 + i,
                "low": 2750.0 + i,
                "close": 2820.0 + i,
                # 'volume' intentionally omitted
            }
            for i in range(10)
        ]

        with pytest.raises(KiteDataError):
            handler.get_historical("RELIANCE", date(2024, 1, 1), date(2024, 6, 30))

    def test_fetch_ohlcv_alias_works(self, mock_kite_connect):
        """fetch_ohlcv() is the BaseDataHandler interface alias."""
        handler, _ = mock_kite_connect
        df = handler.fetch_ohlcv("RELIANCE", date(2024, 1, 1), date(2024, 6, 30))
        assert isinstance(df, pd.DataFrame)
        assert len(df) == 130


# ---------------------------------------------------------------------------
# 1.3 — get_quote() / fetch_quote()
# ---------------------------------------------------------------------------


class TestGetQuote:
    def test_returns_dict_with_required_keys(self, mock_kite_connect):
        handler, _ = mock_kite_connect
        quote = handler.get_quote("RELIANCE")
        assert isinstance(quote, dict)
        for key in ("ltp", "volume", "open", "high", "low", "close"):
            assert key in quote, f"Missing key: {key}"

    def test_ltp_is_non_zero(self, mock_kite_connect):
        handler, _ = mock_kite_connect
        quote = handler.get_quote("RELIANCE")
        assert quote["ltp"] > 0, "LTP should be non-zero"

    def test_ltp_matches_mock_value(self, mock_kite_connect):
        handler, _ = mock_kite_connect
        quote = handler.get_quote("RELIANCE")
        assert quote["ltp"] == pytest.approx(2847.50)

    def test_volume_is_integer(self, mock_kite_connect):
        handler, _ = mock_kite_connect
        quote = handler.get_quote("RELIANCE")
        assert isinstance(quote["volume"], int)

    def test_ohlc_values_are_floats(self, mock_kite_connect):
        handler, _ = mock_kite_connect
        quote = handler.get_quote("RELIANCE")
        for key in ("open", "high", "low", "close"):
            assert isinstance(quote[key], float), f"{key} should be float"

    def test_raises_data_error_when_symbol_not_in_response(self, mock_kite_connect):
        from data.errors import KiteDataError

        handler, mock_kc = mock_kite_connect
        mock_kc.quote.return_value = {}  # empty response

        with pytest.raises(KiteDataError):
            handler.get_quote("RELIANCE")

    def test_raises_auth_error_when_token_missing(self, mock_kite_connect):
        from data.errors import KiteAuthError

        handler, _ = mock_kite_connect
        handler._access_token = ""

        with pytest.raises(KiteAuthError):
            handler.get_quote("RELIANCE")

    def test_fetch_quote_alias_works(self, mock_kite_connect):
        """fetch_quote() is the BaseDataHandler interface alias."""
        handler, _ = mock_kite_connect
        quote = handler.fetch_quote("RELIANCE")
        assert quote["ltp"] > 0


# ---------------------------------------------------------------------------
# 1.3 — Instrument token cache
# ---------------------------------------------------------------------------


class TestInstrumentCache:
    def test_instruments_called_only_once_for_multiple_fetches(self, mock_kite_connect):
        """
        Fetching OHLCV for 3 different symbols should call instruments() exactly
        once — the second and third calls hit the in-memory cache.
        """
        handler, mock_kc = mock_kite_connect

        # Add extra symbols to the instruments mock
        mock_kc.instruments.return_value = [
            {"tradingsymbol": "RELIANCE", "exchange": "NSE", "instrument_token": 738561},
            {"tradingsymbol": "INFY",     "exchange": "NSE", "instrument_token": 408065},
            {"tradingsymbol": "TCS",      "exchange": "NSE", "instrument_token": 2953217},
        ]

        for symbol in ("RELIANCE", "INFY", "TCS"):
            handler.get_historical(symbol, date(2024, 1, 1), date(2024, 6, 30))

        # instruments() must have been called exactly once regardless of how
        # many symbols were fetched
        mock_kc.instruments.assert_called_once()

    def test_warm_instrument_cache_populates_cache(self, mock_kite_connect):
        handler, mock_kc = mock_kite_connect
        mock_kc.instruments.return_value = [
            {"tradingsymbol": "RELIANCE", "exchange": "NSE", "instrument_token": 738561},
            {"tradingsymbol": "INFY",     "exchange": "NSE", "instrument_token": 408065},
        ]

        count = handler.warm_instrument_cache()

        assert count == 2
        assert handler._instrument_cache["RELIANCE"] == 738561
        assert handler._instrument_cache["INFY"] == 408065

    def test_warm_instrument_cache_is_idempotent(self, mock_kite_connect):
        """Calling warm_instrument_cache() twice must not re-download."""
        handler, mock_kc = mock_kite_connect
        mock_kc.instruments.return_value = [
            {"tradingsymbol": "RELIANCE", "exchange": "NSE", "instrument_token": 738561},
        ]

        handler.warm_instrument_cache()
        handler.warm_instrument_cache()  # second call — should be a no-op

        mock_kc.instruments.assert_called_once()

    def test_cache_hit_skips_instruments_call(self, mock_kite_connect):
        """Pre-populate the cache; instruments() should never be called."""
        handler, mock_kc = mock_kite_connect
        handler._instrument_cache = {"RELIANCE": 738561}

        handler.get_historical("RELIANCE", date(2024, 1, 1), date(2024, 6, 30))

        mock_kc.instruments.assert_not_called()

    def test_raises_data_error_for_symbol_not_in_cache(self, mock_kite_connect):
        from data.errors import KiteDataError

        handler, mock_kc = mock_kite_connect
        # Cache is warm but UNKNOWN is absent
        handler._instrument_cache = {"RELIANCE": 738561}

        with pytest.raises(KiteDataError):
            handler.get_historical("UNKNOWN", date(2024, 1, 1), date(2024, 6, 30))

        mock_kc.instruments.assert_not_called()





class TestParallelFetch:
    def test_10_stocks_fetched_in_parallel_under_15_seconds(self, mock_kite_connect):
        """
        Fetch quotes for 10 stocks in parallel using ThreadPoolExecutor.
        With mocked API calls this should complete well under 15 seconds.
        """
        import time

        handler, mock_kc = mock_kite_connect

        symbols = [
            "RELIANCE", "INFY", "TCS", "HDFCBANK", "ICICIBANK",
            "SBIN", "WIPRO", "AXISBANK", "KOTAKBANK", "LT",
        ]

        # Add all symbols to the instruments mock
        mock_kc.instruments.return_value = [
            {"tradingsymbol": s, "exchange": "NSE", "instrument_token": i + 1}
            for i, s in enumerate(symbols)
        ]

        # Return a valid quote for any symbol
        def make_quote(sym):
            return {
                f"NSE:{sym}": {
                    "last_price": 1000.0,
                    "volume": 500_000,
                    "ohlc": {"open": 990.0, "high": 1010.0, "low": 980.0, "close": 995.0},
                }
            }

        mock_kc.quote.side_effect = lambda keys: make_quote(keys[0].replace("NSE:", ""))

        start = time.time()
        with ThreadPoolExecutor(max_workers=3) as executor:
            futures = [executor.submit(handler.get_quote, sym) for sym in symbols]
            results = [f.result() for f in futures]
        elapsed = time.time() - start

        assert len(results) == 10
        assert all(r["ltp"] > 0 for r in results)
        assert elapsed < 15.0, f"Parallel fetch took {elapsed:.2f}s — expected < 15s"


# ---------------------------------------------------------------------------
# 1.4 — config.py
# ---------------------------------------------------------------------------


class TestConfig:
    def test_parallel_workers_default(self):
        import config

        assert config.PARALLEL_WORKERS == 3

    def test_parallel_workers_is_int(self):
        import config

        assert isinstance(config.PARALLEL_WORKERS, int)

    def test_kite_api_key_loaded_from_env(self, monkeypatch):
        monkeypatch.setenv("KITE_API_KEY", "test_key_123")
        import importlib
        import config
        # Patch load_dotenv BEFORE reload so .env doesn't override monkeypatch
        with patch.object(config, "load_dotenv", return_value=None):
            pass
        # Reload with load_dotenv patched at the dotenv module level
        with patch("dotenv.load_dotenv", return_value=None):
            importlib.reload(config)
        assert config.KITE_API_KEY == "test_key_123"

    def test_kite_api_secret_loaded_from_env(self, monkeypatch):
        monkeypatch.setenv("KITE_API_SECRET", "test_secret_456")
        import importlib
        import config
        with patch("dotenv.load_dotenv", return_value=None):
            importlib.reload(config)
        assert config.KITE_API_SECRET == "test_secret_456"

    def test_active_filters_is_list(self):
        import config

        assert isinstance(config.ACTIVE_FILTERS, list)
        assert len(config.ACTIVE_FILTERS) > 0

    def test_capital_is_correct(self):
        import config

        assert config.CAPITAL == 1_500_000

    def test_max_risk_per_trade(self):
        import config

        assert config.MAX_RISK_PER_TRADE == 15_000

    def test_max_position_value(self):
        import config

        assert config.MAX_POSITION_VALUE == 225_000


# ---------------------------------------------------------------------------
# get_ohlcv_with_today()
# ---------------------------------------------------------------------------


class TestGetOhlcvWithToday:
    """Tests for the today-candle patching logic."""

    def _make_handler_with_mocks(
        self,
        mock_env,
        last_date_is_today: bool,
        quote_volume: int,
    ):
        """
        Build a KiteHandler whose get_historical and get_quote are pre-patched.

        last_date_is_today: whether the last historical candle is today or yesterday
        quote_volume:       volume returned by get_quote (0 = market closed)
        """
        from datetime import date, timedelta
        from unittest.mock import MagicMock, patch

        today = date.today()
        last_hist_date = today if last_date_is_today else today - timedelta(days=1)

        candles = [
            {
                "date": today - timedelta(days=5 - i),
                "open": 2800.0 + i,
                "high": 2850.0 + i,
                "low":  2750.0 + i,
                "close": 2820.0 + i,
                "volume": 1_000_000,
            }
            for i in range(5)
        ]
        # Override the last candle's date
        candles[-1]["date"] = last_hist_date

        with patch("data.kite_handler.KiteConnect") as MockKC:
            mock_kc = MagicMock()
            MockKC.return_value = mock_kc
            mock_kc.profile.return_value = {"user_id": "ZV1234"}
            mock_kc.instruments.return_value = [
                {"tradingsymbol": "RELIANCE", "exchange": "NSE", "instrument_token": 738561}
            ]
            mock_kc.historical_data.return_value = candles
            mock_kc.quote.return_value = {
                "NSE:RELIANCE": {
                    "last_price": 2900.0,
                    "volume": quote_volume,
                    "ohlc": {
                        "open": 2860.0,
                        "high": 2920.0,
                        "low":  2840.0,
                        "close": 2880.0,
                    },
                }
            }

            from data.kite_handler import KiteHandler
            handler = KiteHandler()
            return handler

    def test_today_candle_appended_when_missing(self, mock_env):
        """Last historical row is yesterday + quote has volume → today appended."""
        from datetime import date

        handler = self._make_handler_with_mocks(
            mock_env, last_date_is_today=False, quote_volume=500_000
        )
        df = handler.get_ohlcv_with_today("RELIANCE", months=1)

        assert df["date"].iloc[-1].date() == date.today()
        assert len(df) == 6  # 5 historical + 1 today

    def test_today_candle_not_appended_when_already_present(self, mock_env):
        """Last historical row is already today → no duplicate appended."""
        from datetime import date

        handler = self._make_handler_with_mocks(
            mock_env, last_date_is_today=True, quote_volume=500_000
        )
        df = handler.get_ohlcv_with_today("RELIANCE", months=1)

        # Should still be 5 rows — no extra row added
        assert len(df) == 5
        assert df["date"].iloc[-1].date() == date.today()

    def test_today_candle_not_appended_when_market_closed(self, mock_env):
        """Quote volume == 0 (market not open) → DataFrame unchanged."""
        handler = self._make_handler_with_mocks(
            mock_env, last_date_is_today=False, quote_volume=0
        )
        df = handler.get_ohlcv_with_today("RELIANCE", months=1)

        # Still 5 rows — today not appended
        assert len(df) == 5

    def test_today_candle_uses_ltp_as_close(self, mock_env):
        """The close of the appended today candle must equal quote['ltp']."""
        handler = self._make_handler_with_mocks(
            mock_env, last_date_is_today=False, quote_volume=500_000
        )
        df = handler.get_ohlcv_with_today("RELIANCE", months=1)

        # ltp in mock is 2900.0
        assert df["close"].iloc[-1] == pytest.approx(2900.0)





@pytest.mark.integration
class TestIntegration:
    """
    Live integration tests — require valid KITE_ACCESS_TOKEN in .env.
    Run with: pytest tests/test_data_layer.py -v --integration
    """

    @pytest.fixture(autouse=True)
    def live_handler(self):
        from data.kite_handler import KiteHandler

        self.handler = KiteHandler()

    def test_is_authenticated_with_live_token(self):
        assert self.handler.is_authenticated() is True

    def test_get_historical_reliance_6_months(self):
        to_date = date.today()
        from_date = to_date - timedelta(days=180)
        df = self.handler.get_historical("RELIANCE", from_date, to_date)
        rows, cols = df.shape
        assert rows >= 120, f"Expected 120+ rows, got {rows}"
        assert cols == 6

    def test_get_quote_reliance_non_zero_ltp(self):
        quote = self.handler.get_quote("RELIANCE")
        assert quote["ltp"] > 0, "LTP should be non-zero for RELIANCE"

    def test_10_stocks_parallel_under_15_seconds(self):
        import time

        symbols = [
            "RELIANCE", "INFY", "TCS", "HDFCBANK", "ICICIBANK",
            "SBIN", "WIPRO", "AXISBANK", "KOTAKBANK", "LT",
        ]
        start = time.time()
        with ThreadPoolExecutor(max_workers=3) as executor:
            futures = [executor.submit(self.handler.get_quote, sym) for sym in symbols]
            results = [f.result() for f in futures]
        elapsed = time.time() - start

        assert len(results) == 10
        assert all(r["ltp"] > 0 for r in results)
        assert elapsed < 15.0, f"Parallel fetch took {elapsed:.2f}s"
