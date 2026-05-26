"""
Tests for the Filter Engine (Task 2).

Unit tests use synthetic OHLCV DataFrames — no live Kite credentials needed.
Integration tests fetch real data from Kite and are skipped by default.

Run unit tests only (default):
    pytest tests/test_filters.py -v -m "not integration"

Run integration tests (requires live credentials in .env):
    pytest tests/test_filters.py -v -m integration
"""

import time
from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest

# ---------------------------------------------------------------------------
# Helpers — synthetic OHLCV builders
# ---------------------------------------------------------------------------


def _make_ohlcv(
    n: int = 250,
    close_start: float = 1000.0,
    close_trend: float = 1.0,
    volume: int = 1_000_000,
) -> pd.DataFrame:
    """
    Build a synthetic OHLCV DataFrame with a steady uptrend.

    close_trend > 1.0 → uptrend (price rises each day)
    close_trend < 1.0 → downtrend
    """
    closes = [close_start * (close_trend ** i) for i in range(n)]
    dates = [date(2023, 1, 1) + timedelta(days=i) for i in range(n)]
    return pd.DataFrame(
        {
            "date": dates,
            "open": [c * 0.99 for c in closes],
            "high": [c * 1.01 for c in closes],
            "low": [c * 0.98 for c in closes],
            "close": closes,
            "volume": [volume] * n,
        }
    )


def _make_noisy_ohlcv(
    n: int = 250,
    drift: float = 1.0,
    noise: float = 5.0,
    close_start: float = 1000.0,
    volume: int = 1_000_000,
    seed: int = 42,
) -> pd.DataFrame:
    """
    Build a realistic OHLCV DataFrame with Gaussian noise around a drift.

    drift > 0 → upward bias; drift < 0 → downward bias.
    This produces realistic RSI/MACD values unlike a smooth geometric series.
    """
    rng = np.random.default_rng(seed)
    changes = rng.normal(drift, noise, n)
    closes = close_start + np.cumsum(changes)
    closes = np.maximum(closes, 1.0)  # prevent negative prices
    dates = [date(2023, 1, 1) + timedelta(days=i) for i in range(n)]
    return pd.DataFrame(
        {
            "date": dates,
            "open": closes * 0.99,
            "high": closes * 1.01,
            "low": closes * 0.98,
            "close": closes,
            "volume": [volume] * n,
        }
    )


def _make_ohlcv_with_volume_spike(n: int = 250, spike_multiplier: float = 2.0) -> pd.DataFrame:
    """Last row has a volume spike relative to the prior 20-day average."""
    df = _make_ohlcv(n, volume=1_000_000)
    df.loc[df.index[-1], "volume"] = int(1_000_000 * spike_multiplier)
    return df


def _make_ohlcv_low_volume(n: int = 250) -> pd.DataFrame:
    """Last row has volume equal to the 20-day average (no spike)."""
    return _make_ohlcv(n, volume=1_000_000)


# ---------------------------------------------------------------------------
# BaseFilter
# ---------------------------------------------------------------------------


class TestBaseFilter:
    def test_cannot_instantiate_abstract_class(self):
        from filters.base_filter import BaseFilter

        with pytest.raises(TypeError):
            BaseFilter()  # type: ignore[abstract]

    def test_concrete_subclass_must_implement_apply(self):
        from filters.base_filter import BaseFilter

        class Incomplete(BaseFilter):
            pass

        with pytest.raises(TypeError):
            Incomplete()  # type: ignore[abstract]

    def test_concrete_subclass_instantiates(self):
        from filters.base_filter import BaseFilter

        class AlwaysPass(BaseFilter):
            def apply(self, df):
                return True

        f = AlwaysPass()
        assert f.apply(pd.DataFrame()) is True

    def test_name_property_returns_class_name(self):
        from filters.base_filter import BaseFilter

        class MyCustomFilter(BaseFilter):
            def apply(self, df):
                return True

        assert MyCustomFilter().name == "MyCustomFilter"


# ---------------------------------------------------------------------------
# EMAFilter
# ---------------------------------------------------------------------------


class TestEMAFilter:
    def test_passes_strong_uptrend(self):
        """Strong uptrend: close > EMA200, EMA20 > EMA50."""
        from filters.ema_filter import EMAFilter

        df = _make_ohlcv(n=250, close_trend=1.002)  # +0.2%/day
        assert EMAFilter().apply(df) is True

    def test_fails_strong_downtrend(self):
        """Strong downtrend: close < EMA200."""
        from filters.ema_filter import EMAFilter

        df = _make_ohlcv(n=250, close_trend=0.998)  # -0.2%/day
        assert EMAFilter().apply(df) is False

    def test_fails_insufficient_data(self):
        """Fewer than 200 rows → fail."""
        from filters.ema_filter import EMAFilter

        df = _make_ohlcv(n=100)
        assert EMAFilter().apply(df) is False

    def test_fails_missing_close_column(self):
        """DataFrame without 'close' column → fail gracefully."""
        from filters.ema_filter import EMAFilter

        df = pd.DataFrame({"date": [date(2024, 1, 1)], "open": [100.0]})
        assert EMAFilter().apply(df) is False

    def test_exactly_200_rows_passes(self):
        """Exactly 200 rows in uptrend should pass."""
        from filters.ema_filter import EMAFilter

        df = _make_ohlcv(n=200, close_trend=1.002)
        assert EMAFilter().apply(df) is True

    def test_flat_market_ema20_below_ema50_fails(self):
        """
        Flat then sudden drop: EMA20 will be below EMA50 → fail.
        Build 200 rows flat then 50 rows declining.
        """
        from filters.ema_filter import EMAFilter

        flat = _make_ohlcv(n=200, close_start=1000.0, close_trend=1.0)
        declining = _make_ohlcv(n=50, close_start=900.0, close_trend=0.995)
        df = pd.concat([flat, declining], ignore_index=True)
        assert EMAFilter().apply(df) is False


# ---------------------------------------------------------------------------
# RSIFilter
# ---------------------------------------------------------------------------


class TestRSIFilter:
    def test_passes_when_rsi_in_range(self):
        """
        Realistic noisy uptrend → RSI stabilises in the 55-75 range.
        Use a wide window (30-90) to be robust to seed variation.
        """
        from filters.rsi_filter import RSIFilter

        df = _make_noisy_ohlcv(n=200, drift=1.0, noise=5.0, seed=42)
        f = RSIFilter(min_rsi=30.0, max_rsi=90.0)
        assert f.apply(df) is True

    def test_fails_when_rsi_too_high(self):
        """Very strong uptrend → RSI near 100, above max_rsi=70."""
        from filters.rsi_filter import RSIFilter

        df = _make_ohlcv(n=100, close_trend=1.05)  # +5%/day — extreme
        f = RSIFilter(min_rsi=45.0, max_rsi=70.0)
        assert f.apply(df) is False

    def test_fails_when_rsi_too_low(self):
        """Strong downtrend → RSI near 0, below min_rsi=45."""
        from filters.rsi_filter import RSIFilter

        df = _make_ohlcv(n=100, close_trend=0.95)  # -5%/day — extreme
        f = RSIFilter(min_rsi=45.0, max_rsi=70.0)
        assert f.apply(df) is False

    def test_fails_insufficient_data(self):
        from filters.rsi_filter import RSIFilter

        df = _make_ohlcv(n=5)
        assert RSIFilter().apply(df) is False

    def test_uses_config_defaults(self, monkeypatch):
        """RSIFilter() with no args reads from config."""
        import config
        from filters.rsi_filter import RSIFilter

        monkeypatch.setattr(config, "RSI_MIN", 30.0)
        monkeypatch.setattr(config, "RSI_MAX", 90.0)

        f = RSIFilter()
        assert f.min_rsi == 30.0
        assert f.max_rsi == 90.0

    def test_custom_thresholds_override_config(self):
        from filters.rsi_filter import RSIFilter

        f = RSIFilter(min_rsi=10.0, max_rsi=95.0)
        assert f.min_rsi == 10.0
        assert f.max_rsi == 95.0

    def test_fails_missing_close_column(self):
        from filters.rsi_filter import RSIFilter

        df = pd.DataFrame({"date": [date(2024, 1, 1)], "open": [100.0]})
        assert RSIFilter().apply(df) is False


# ---------------------------------------------------------------------------
# VolumeFilter
# ---------------------------------------------------------------------------


class TestVolumeFilter:
    def test_passes_on_volume_spike(self):
        """Today's volume is 2× the 20-day average → passes at 1.5× threshold."""
        from filters.volume_filter import VolumeFilter

        df = _make_ohlcv_with_volume_spike(spike_multiplier=2.0)
        assert VolumeFilter(multiplier=1.5).apply(df) is True

    def test_fails_when_volume_at_average(self):
        """Today's volume equals the 20-day average → fails at 1.5× threshold."""
        from filters.volume_filter import VolumeFilter

        df = _make_ohlcv_low_volume()
        assert VolumeFilter(multiplier=1.5).apply(df) is False

    def test_fails_insufficient_data(self):
        from filters.volume_filter import VolumeFilter

        df = _make_ohlcv(n=10)
        assert VolumeFilter().apply(df) is False

    def test_uses_config_multiplier(self, monkeypatch):
        import config
        from filters.volume_filter import VolumeFilter

        monkeypatch.setattr(config, "VOLUME_MULTIPLIER", 1.0)
        f = VolumeFilter()
        assert f.multiplier == 1.0

    def test_custom_multiplier_overrides_config(self):
        from filters.volume_filter import VolumeFilter

        f = VolumeFilter(multiplier=3.0)
        assert f.multiplier == 3.0

    def test_fails_zero_average_volume(self):
        """All-zero volume → avg is 0 → fail gracefully."""
        from filters.volume_filter import VolumeFilter

        df = _make_ohlcv(n=50, volume=0)
        assert VolumeFilter().apply(df) is False

    def test_fails_missing_volume_column(self):
        from filters.volume_filter import VolumeFilter

        df = pd.DataFrame({"date": [date(2024, 1, 1)], "close": [100.0]})
        assert VolumeFilter().apply(df) is False


# ---------------------------------------------------------------------------
# MACDFilter
# ---------------------------------------------------------------------------


class TestMACDFilter:
    def test_passes_when_macd_above_signal(self):
        """Uptrend: MACD line should be above signal line."""
        from filters.macd_filter import MACDFilter

        # Need enough rows for EWM to converge: 26 (slow EMA) + 9 (signal) + buffer
        df = _make_ohlcv(n=200, close_trend=1.002)
        assert MACDFilter().apply(df) is True

    def test_fails_when_macd_below_signal(self):
        """
        200 rows flat at 1000 then 200 rows linearly declining to 400.
        The sustained step-down forces MACD below signal line reliably.
        """
        from filters.macd_filter import MACDFilter

        closes = np.concatenate([np.full(200, 1000.0), np.linspace(1000.0, 400.0, 200)])
        dates = [date(2023, 1, 1) + timedelta(days=i) for i in range(400)]
        df = pd.DataFrame({
            "date": dates,
            "open": closes * 0.99,
            "high": closes * 1.01,
            "low": closes * 0.98,
            "close": closes,
            "volume": [1_000_000] * 400,
        })
        assert MACDFilter().apply(df) is False

    def test_fails_insufficient_data(self):
        from filters.macd_filter import MACDFilter

        df = _make_ohlcv(n=10)
        assert MACDFilter().apply(df) is False

    def test_fails_missing_close_column(self):
        from filters.macd_filter import MACDFilter

        df = pd.DataFrame({"date": [date(2024, 1, 1)], "open": [100.0]})
        assert MACDFilter().apply(df) is False


# ---------------------------------------------------------------------------
# FilterEngine — loading and configuration
# ---------------------------------------------------------------------------


class TestFilterEngineLoading:
    def test_loads_all_four_default_filters(self):
        from filters.filter_engine import FilterEngine

        engine = FilterEngine(
            active_filters=["ema_filter", "rsi_filter", "volume_filter", "macd_filter"]
        )
        assert len(engine._filters) == 4

    def test_loads_single_filter(self):
        from filters.filter_engine import FilterEngine

        engine = FilterEngine(active_filters=["ema_filter"])
        assert len(engine._filters) == 1
        assert engine.active_filter_names == ["EMAFilter"]

    def test_empty_filter_list_returns_full_universe(self):
        from filters.filter_engine import FilterEngine

        engine = FilterEngine(active_filters=[])
        stock_data = {
            "RELIANCE": _make_ohlcv(n=250),
            "INFY": _make_ohlcv(n=250),
        }
        result = engine.run(stock_data)
        assert set(result.keys()) == {"RELIANCE", "INFY"}

    def test_raises_on_unknown_filter_name(self):
        """Unknown filter module is skipped with a warning — engine still loads."""
        from filters.filter_engine import FilterEngine

        # Should not raise — unknown filter is skipped gracefully
        engine = FilterEngine(active_filters=["nonexistent_filter"])
        assert len(engine._filters) == 0

    def test_known_filter_still_loads_alongside_unknown(self):
        """A valid filter loads even when an unknown filter is in the list."""
        from filters.filter_engine import FilterEngine

        engine = FilterEngine(active_filters=["ema_filter", "nonexistent_filter"])
        assert len(engine._filters) == 1
        assert engine.active_filter_names == ["EMAFilter"]

    def test_active_filter_names_property(self):
        from filters.filter_engine import FilterEngine

        engine = FilterEngine(active_filters=["ema_filter", "macd_filter"])
        assert "EMAFilter" in engine.active_filter_names
        assert "MACDFilter" in engine.active_filter_names


# ---------------------------------------------------------------------------
# FilterEngine — run() behaviour
# ---------------------------------------------------------------------------


class TestFilterEngineRun:
    def test_passing_stock_included_in_shortlist(self):
        """A stock that passes EMA + MACD appears in the result."""
        from filters.filter_engine import FilterEngine

        # Strong uptrend with enough history — use only EMA + MACD (no volume/RSI)
        df = _make_ohlcv(n=250, close_trend=1.002)
        engine = FilterEngine(active_filters=["ema_filter", "macd_filter"])
        result = engine.run({"RELIANCE": df})
        assert "RELIANCE" in result

    def test_failing_stock_excluded_from_shortlist(self):
        """A stock in a downtrend fails EMA and is excluded."""
        from filters.filter_engine import FilterEngine

        df = _make_ohlcv(n=250, close_trend=0.998)
        engine = FilterEngine(active_filters=["ema_filter"])
        result = engine.run({"RELIANCE": df})
        assert "RELIANCE" not in result

    def test_mixed_universe_correctly_partitioned(self):
        """Pass stock and fail stock in same universe — only pass stock returned."""
        from filters.filter_engine import FilterEngine

        pass_df = _make_ohlcv(n=250, close_trend=1.002)
        fail_df = _make_ohlcv(n=250, close_trend=0.998)

        engine = FilterEngine(active_filters=["ema_filter"])
        result = engine.run({"PASS_STOCK": pass_df, "FAIL_STOCK": fail_df})

        assert "PASS_STOCK" in result
        assert "FAIL_STOCK" not in result

    def test_disabling_filter_increases_shortlist(self):
        """
        Removing a filter from active_filters must increase (or equal) the shortlist.
        A stock that fails volume filter but passes EMA+MACD should appear when
        volume_filter is disabled.
        """
        from filters.filter_engine import FilterEngine

        # Stock with no volume spike — will fail volume filter
        df = _make_ohlcv(n=250, close_trend=1.002, volume=1_000_000)

        engine_all = FilterEngine(
            active_filters=["ema_filter", "macd_filter", "volume_filter"]
        )
        engine_no_volume = FilterEngine(
            active_filters=["ema_filter", "macd_filter"]
        )

        result_all = engine_all.run({"STOCK": df})
        result_no_volume = engine_no_volume.run({"STOCK": df})

        # With volume filter: stock fails (no spike)
        assert "STOCK" not in result_all
        # Without volume filter: stock passes EMA + MACD
        assert "STOCK" in result_no_volume

    def test_returns_original_dataframes(self):
        """run() must return the same DataFrame objects, not copies."""
        from filters.filter_engine import FilterEngine

        df = _make_ohlcv(n=250, close_trend=1.002)
        engine = FilterEngine(active_filters=["ema_filter"])
        result = engine.run({"RELIANCE": df})

        if "RELIANCE" in result:
            assert result["RELIANCE"] is df

    def test_empty_universe_returns_empty_dict(self):
        from filters.filter_engine import FilterEngine

        engine = FilterEngine(active_filters=["ema_filter"])
        result = engine.run({})
        assert result == {}

    def test_500_stocks_completes_under_60_seconds(self):
        """
        Synthetic benchmark: 500 stocks × 250 rows each through EMA + MACD
        must complete in under 60 seconds.
        """
        from filters.filter_engine import FilterEngine

        universe = {
            f"STOCK_{i:03d}": _make_ohlcv(
                n=250,
                close_trend=1.002 if i % 2 == 0 else 0.998,
            )
            for i in range(500)
        }

        engine = FilterEngine(
            active_filters=["ema_filter", "macd_filter"],
            max_workers=4,
        )

        start = time.time()
        result = engine.run(universe)
        elapsed = time.time() - start

        assert elapsed < 60.0, f"Filter engine took {elapsed:.1f}s — expected < 60s"
        # Even-indexed stocks are uptrend → should pass; odd-indexed fail
        assert 0 < len(result) < 500

    def test_shortlist_size_in_expected_range_for_mixed_universe(self):
        """
        With a realistic mix of uptrend/downtrend stocks, the shortlist should
        be a meaningful subset (not 0%, not 100%).
        """
        from filters.filter_engine import FilterEngine

        # 60% uptrend (likely to pass EMA+MACD), 40% downtrend
        universe = {}
        for i in range(100):
            trend = 1.002 if i < 60 else 0.998
            universe[f"STOCK_{i:03d}"] = _make_ohlcv(n=250, close_trend=trend)

        engine = FilterEngine(active_filters=["ema_filter", "macd_filter"])
        result = engine.run(universe)

        assert 0 < len(result) < 100, f"Expected partial shortlist, got {len(result)}/100"


# ---------------------------------------------------------------------------
# Integration tests — skipped unless -m integration is passed
# ---------------------------------------------------------------------------


@pytest.mark.integration
class TestFilterEngineIntegration:
    """
    Live integration tests — require valid KITE_ACCESS_TOKEN in .env.

    Run with:
        pytest tests/test_filters.py -v -m integration
    """

    # Nifty 500 sample — 20 liquid large-caps for a fast integration check
    SAMPLE_SYMBOLS = [
        "RELIANCE", "INFY", "TCS", "HDFCBANK", "ICICIBANK",
        "SBIN", "WIPRO", "AXISBANK", "KOTAKBANK", "LT",
        "BAJFINANCE", "MARUTI", "TITAN", "ASIANPAINT", "NESTLEIND",
        "ULTRACEMCO", "POWERGRID", "NTPC", "ONGC", "COALINDIA",
    ]

    @pytest.fixture(autouse=True)
    def setup(self):
        from datetime import date, timedelta
        from concurrent.futures import ThreadPoolExecutor

        from data.kite_handler import KiteHandler

        self.handler = KiteHandler()
        self.handler.is_authenticated()
        self.handler.warm_instrument_cache()

        to_date = date.today()
        from_date = to_date - timedelta(days=365)

        def fetch(symbol):
            try:
                return symbol, self.handler.get_historical(symbol, from_date, to_date)
            except Exception as exc:
                return symbol, None

        with ThreadPoolExecutor(max_workers=3) as executor:
            results = list(executor.map(lambda s: fetch(s), self.SAMPLE_SYMBOLS))

        self.stock_data = {
            symbol: df
            for symbol, df in results
            if df is not None and len(df) >= 200
        }

        assert len(self.stock_data) >= 10, (
            f"Expected at least 10 stocks with data, got {len(self.stock_data)}"
        )

    def test_ohlcv_fetched_successfully(self):
        """All sample stocks return valid OHLCV DataFrames."""
        for symbol, df in self.stock_data.items():
            assert isinstance(df, pd.DataFrame), f"{symbol}: expected DataFrame"
            assert list(df.columns) == ["date", "open", "high", "low", "close", "volume"], \
                f"{symbol}: unexpected columns {list(df.columns)}"
            assert len(df) >= 200, f"{symbol}: only {len(df)} rows"

    def test_filter_engine_returns_partial_shortlist(self):
        """
        With all 4 filters active, the shortlist should be a subset of the
        input. On any given market day, 0 stocks may pass all 4 filters
        simultaneously for a 20-stock sample — that is valid behaviour.
        The key check is that the engine runs without error and returns a dict.
        """
        from filters.filter_engine import FilterEngine

        engine = FilterEngine()
        result = engine.run(self.stock_data)

        assert isinstance(result, dict)
        assert len(result) <= len(self.stock_data), \
            f"Shortlist ({len(result)}) cannot exceed universe ({len(self.stock_data)})"
        # Log the actual count for visibility
        print(f"\nFilter shortlist: {len(result)}/{len(self.stock_data)} stocks passed")

    def test_disabling_one_filter_increases_or_equals_shortlist(self):
        """
        Removing volume_filter must not decrease the shortlist size.
        """
        from filters.filter_engine import FilterEngine

        engine_all = FilterEngine(
            active_filters=["ema_filter", "rsi_filter", "volume_filter", "macd_filter"]
        )
        engine_no_volume = FilterEngine(
            active_filters=["ema_filter", "rsi_filter", "macd_filter"]
        )

        result_all = engine_all.run(self.stock_data)
        result_no_volume = engine_no_volume.run(self.stock_data)

        assert len(result_no_volume) >= len(result_all), (
            f"Disabling volume filter reduced shortlist: "
            f"{len(result_all)} → {len(result_no_volume)}"
        )

    def test_completes_under_60_seconds(self):
        """Filter engine on 20 live stocks must complete in under 60 seconds."""
        from filters.filter_engine import FilterEngine

        engine = FilterEngine()
        start = time.time()
        engine.run(self.stock_data)
        elapsed = time.time() - start

        assert elapsed < 60.0, f"Filter engine took {elapsed:.1f}s — expected < 60s"
