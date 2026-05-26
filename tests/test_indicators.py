"""
Tests for the Indicators module (Task 3).

Unit tests use synthetic data with pre-calculated expected values.
Integration tests fetch live RELIANCE data via KiteHandler.

Run unit tests only (default):
    pytest tests/test_indicators.py -v -m "not integration"

Run integration tests (requires live credentials in .env):
    pytest tests/test_indicators.py -v -m integration
"""

from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_close(values: list[float]) -> pd.Series:
    return pd.Series(values, dtype=float)


def _make_volume(values: list[float]) -> pd.Series:
    return pd.Series(values, dtype=float)


def _rising(n: int = 50, start: float = 100.0, step: float = 1.0) -> pd.Series:
    """Strictly rising close prices."""
    return _make_close([start + i * step for i in range(n)])


def _falling(n: int = 50, start: float = 150.0, step: float = 1.0) -> pd.Series:
    """Strictly falling close prices."""
    return _make_close([start - i * step for i in range(n)])


def _flat(n: int = 50, value: float = 100.0) -> pd.Series:
    """Constant close prices."""
    return _make_close([value] * n)


# ---------------------------------------------------------------------------
# EMA
# ---------------------------------------------------------------------------


class TestEMA:
    def test_returns_series_same_length(self):
        from indicators import ema

        close = _rising(50)
        result = ema.calculate(close, period=9)
        assert isinstance(result, pd.Series)
        assert len(result) == 50

    def test_name_includes_period(self):
        from indicators import ema

        result = ema.calculate(_rising(50), period=20)
        assert result.name == "EMA_20"

    def test_first_value_equals_first_close(self):
        """EMA with adjust=False: first value = first close price."""
        from indicators import ema

        close = _rising(50)
        result = ema.calculate(close, period=9)
        assert result.iloc[0] == pytest.approx(close.iloc[0])

    def test_uptrend_ema_below_price(self):
        """In a rising market, EMA lags — it should be below the latest close."""
        from indicators import ema

        close = _rising(200, step=1.0)
        result = ema.calculate(close, period=20)
        assert result.iloc[-1] < close.iloc[-1]

    def test_downtrend_ema_above_price(self):
        """In a falling market, EMA lags — it should be above the latest close."""
        from indicators import ema

        close = _falling(200, step=1.0)
        result = ema.calculate(close, period=20)
        assert result.iloc[-1] > close.iloc[-1]

    def test_flat_price_ema_equals_price(self):
        """Constant price → EMA converges to that price."""
        from indicators import ema

        close = _flat(100, value=500.0)
        result = ema.calculate(close, period=20)
        assert result.iloc[-1] == pytest.approx(500.0)

    def test_no_nan_in_output_for_sufficient_data(self):
        """ewm with adjust=False produces values from row 0 — no NaN expected."""
        from indicators import ema

        close = _rising(200)
        result = ema.calculate(close, period=50)
        assert not result.isna().any()

    def test_no_inf_in_output(self):
        from indicators import ema

        close = _rising(100)
        result = ema.calculate(close, period=20)
        assert not result.isin([float("inf"), float("-inf")]).any()

    def test_empty_series_returns_empty(self):
        from indicators import ema

        result = ema.calculate(pd.Series(dtype=float), period=9)
        assert result.empty

    def test_raises_on_non_series_input(self):
        from indicators import ema

        with pytest.raises(TypeError):
            ema.calculate([1, 2, 3], period=9)  # type: ignore

    def test_raises_on_invalid_period(self):
        from indicators import ema

        with pytest.raises(ValueError):
            ema.calculate(_rising(50), period=0)

    def test_known_value_period_3(self):
        """
        Manual EMA(3) with adjust=False:
        alpha = 2/(3+1) = 0.5
        prices: 10, 11, 12, 13
        ema[0] = 10
        ema[1] = 0.5*11 + 0.5*10 = 10.5
        ema[2] = 0.5*12 + 0.5*10.5 = 11.25
        ema[3] = 0.5*13 + 0.5*11.25 = 12.125
        """
        from indicators import ema

        close = _make_close([10.0, 11.0, 12.0, 13.0])
        result = ema.calculate(close, period=3)
        assert result.iloc[3] == pytest.approx(12.125, rel=1e-6)

    def test_ema_200_period_supported(self):
        from indicators import ema

        close = _rising(300)
        result = ema.calculate(close, period=200)
        assert len(result) == 300
        assert not result.isna().any()


# ---------------------------------------------------------------------------
# RSI
# ---------------------------------------------------------------------------


class TestRSI:
    def test_returns_series_same_length(self):
        from indicators import rsi

        close = _rising(100)
        result = rsi.calculate(close)
        assert isinstance(result, pd.Series)
        assert len(result) == 100

    def test_name_is_rsi(self):
        from indicators import rsi

        result = rsi.calculate(_rising(50))
        assert result.name == "RSI"

    def test_first_period_rows_are_nan(self):
        """First 14 rows (period) should be NaN — not enough data for warmup."""
        from indicators import rsi

        close = _rising(100)
        result = rsi.calculate(close, period=14)
        assert result.iloc[:14].isna().all()

    def test_values_in_0_to_100_range(self):
        """All non-NaN RSI values must be in [0, 100]."""
        from indicators import rsi

        import numpy as np
        rng = np.random.default_rng(42)
        close = pd.Series(1000 + np.cumsum(rng.normal(0, 5, 200)))
        result = rsi.calculate(close)
        valid = result.dropna()
        assert (valid >= 0).all() and (valid <= 100).all()

    def test_all_rising_prices_rsi_is_100(self):
        """Strictly rising prices → no losses → RSI = 100."""
        from indicators import rsi

        close = _rising(100, step=1.0)
        result = rsi.calculate(close)
        valid = result.dropna()
        assert (valid.values >= 99.99).all()

    def test_all_falling_prices_rsi_is_0(self):
        """Strictly falling prices → no gains → RSI = 0."""
        from indicators import rsi

        close = _falling(100, step=1.0)
        result = rsi.calculate(close)
        valid = result.dropna()
        assert (valid.values <= 0.01).all()

    def test_flat_prices_rsi_is_nan_after_warmup(self):
        """
        Flat prices → delta = 0 → avg_gain = avg_loss = 0.
        RSI is undefined for flat prices — values should be NaN or 100.
        """
        from indicators import rsi

        close = _flat(100)
        result = rsi.calculate(close)
        valid = result.dropna()
        # Either all NaN (undefined) or all 100 (no-loss case) — both acceptable
        assert valid.empty or (valid >= 99.0).all()

    def test_no_inf_in_output(self):
        from indicators import rsi

        close = _rising(100)
        result = rsi.calculate(close)
        assert not result.isin([float("inf"), float("-inf")]).any()

    def test_empty_series_returns_empty(self):
        from indicators import rsi

        result = rsi.calculate(pd.Series(dtype=float))
        assert result.empty

    def test_raises_on_non_series_input(self):
        from indicators import rsi

        with pytest.raises(TypeError):
            rsi.calculate([1, 2, 3])  # type: ignore

    def test_raises_on_invalid_period(self):
        from indicators import rsi

        with pytest.raises(ValueError):
            rsi.calculate(_rising(50), period=0)

    def test_single_row_returns_nan(self):
        from indicators import rsi

        result = rsi.calculate(_make_close([100.0]))
        assert result.isna().all()


# ---------------------------------------------------------------------------
# MACD
# ---------------------------------------------------------------------------


class TestMACD:
    def test_returns_dict_with_three_keys(self):
        from indicators import macd

        result = macd.calculate(_rising(100))
        assert set(result.keys()) == {"macd", "signal", "histogram"}

    def test_all_values_are_series(self):
        from indicators import macd

        result = macd.calculate(_rising(100))
        for key in ("macd", "signal", "histogram"):
            assert isinstance(result[key], pd.Series), f"{key} should be pd.Series"

    def test_series_names(self):
        from indicators import macd

        result = macd.calculate(_rising(100))
        assert result["macd"].name == "MACD"
        assert result["signal"].name == "MACD_Signal"
        assert result["histogram"].name == "MACD_Hist"

    def test_histogram_equals_macd_minus_signal(self):
        """histogram = macd - signal by definition."""
        from indicators import macd

        close = _rising(100)
        result = macd.calculate(close)
        expected = result["macd"] - result["signal"]
        pd.testing.assert_series_equal(
            result["histogram"].dropna(),
            expected.dropna(),
            check_names=False,
        )

    def test_uptrend_macd_positive(self):
        """In a sustained uptrend, fast EMA > slow EMA → MACD > 0."""
        from indicators import macd

        close = _rising(200, step=1.0)
        result = macd.calculate(close)
        assert result["macd"].iloc[-1] > 0

    def test_downtrend_macd_negative(self):
        """In a sustained downtrend, fast EMA < slow EMA → MACD < 0."""
        from indicators import macd

        close = _falling(200, step=1.0)
        result = macd.calculate(close)
        assert result["macd"].iloc[-1] < 0

    def test_no_inf_in_output(self):
        from indicators import macd

        result = macd.calculate(_rising(100))
        for key in ("macd", "signal", "histogram"):
            assert not result[key].isin([float("inf"), float("-inf")]).any()

    def test_empty_series_returns_empty_dict(self):
        from indicators import macd

        result = macd.calculate(pd.Series(dtype=float))
        for key in ("macd", "signal", "histogram"):
            assert result[key].empty

    def test_raises_on_non_series_input(self):
        from indicators import macd

        with pytest.raises(TypeError):
            macd.calculate([1, 2, 3])  # type: ignore

    def test_raises_when_fast_gte_slow(self):
        from indicators import macd

        with pytest.raises(ValueError):
            macd.calculate(_rising(100), fast=26, slow=12)

    def test_raises_on_invalid_period(self):
        from indicators import macd

        with pytest.raises(ValueError):
            macd.calculate(_rising(100), fast=0, slow=26, signal=9)

    def test_same_length_as_input(self):
        from indicators import macd

        close = _rising(150)
        result = macd.calculate(close)
        assert len(result["macd"]) == 150


# ---------------------------------------------------------------------------
# Bollinger Bands
# ---------------------------------------------------------------------------


class TestBollinger:
    def test_returns_dict_with_three_keys(self):
        from indicators import bollinger

        result = bollinger.calculate(_rising(50))
        assert set(result.keys()) == {"upper", "mid", "lower"}

    def test_all_values_are_series(self):
        from indicators import bollinger

        result = bollinger.calculate(_rising(50))
        for key in ("upper", "mid", "lower"):
            assert isinstance(result[key], pd.Series)

    def test_series_names(self):
        from indicators import bollinger

        result = bollinger.calculate(_rising(50))
        assert result["upper"].name == "BB_Upper"
        assert result["mid"].name == "BB_Mid"
        assert result["lower"].name == "BB_Lower"

    def test_first_period_minus_1_rows_are_nan(self):
        """First 19 rows (period-1) should be NaN for period=20."""
        from indicators import bollinger

        close = _rising(100)
        result = bollinger.calculate(close, period=20)
        assert result["mid"].iloc[:19].isna().all()
        assert not pd.isna(result["mid"].iloc[19])

    def test_upper_above_mid_above_lower(self):
        """upper > mid > lower for all non-NaN rows."""
        from indicators import bollinger

        import numpy as np
        rng = np.random.default_rng(0)
        close = pd.Series(1000 + np.cumsum(rng.normal(0, 5, 100)))
        result = bollinger.calculate(close, period=20)
        valid_idx = result["mid"].dropna().index
        assert (result["upper"][valid_idx] > result["mid"][valid_idx]).all()
        assert (result["mid"][valid_idx] > result["lower"][valid_idx]).all()

    def test_mid_equals_sma(self):
        """Mid band must equal the simple rolling mean."""
        from indicators import bollinger

        close = _rising(100)
        result = bollinger.calculate(close, period=20)
        expected_mid = close.rolling(20).mean()
        pd.testing.assert_series_equal(
            result["mid"].dropna(),
            expected_mid.dropna(),
            check_names=False,
        )

    def test_flat_price_bands_are_equal(self):
        """Constant price → std = 0 → upper = mid = lower."""
        from indicators import bollinger

        close = _flat(50, value=200.0)
        result = bollinger.calculate(close, period=20)
        valid_idx = result["mid"].dropna().index
        assert result["upper"][valid_idx].apply(lambda x: abs(x - 200.0) < 1e-6).all()
        assert result["lower"][valid_idx].apply(lambda x: abs(x - 200.0) < 1e-6).all()

    def test_no_inf_in_output(self):
        from indicators import bollinger

        result = bollinger.calculate(_rising(100))
        for key in ("upper", "mid", "lower"):
            assert not result[key].isin([float("inf"), float("-inf")]).any()

    def test_empty_series_returns_empty_dict(self):
        from indicators import bollinger

        result = bollinger.calculate(pd.Series(dtype=float))
        for key in ("upper", "mid", "lower"):
            assert result[key].empty

    def test_raises_on_non_series_input(self):
        from indicators import bollinger

        with pytest.raises(TypeError):
            bollinger.calculate([1, 2, 3])  # type: ignore

    def test_raises_on_invalid_period(self):
        from indicators import bollinger

        with pytest.raises(ValueError):
            bollinger.calculate(_rising(50), period=0)

    def test_raises_on_invalid_std_dev(self):
        from indicators import bollinger

        with pytest.raises(ValueError):
            bollinger.calculate(_rising(50), std_dev=0)

    def test_known_value_period_3(self):
        """
        prices: 10, 11, 12, 13, 14
        SMA(3) at index 4 = (12+13+14)/3 = 13.0
        std(ddof=1) at index 4 = std([12,13,14]) = 1.0
        upper = 13 + 2*1 = 15.0
        lower = 13 - 2*1 = 11.0
        """
        from indicators import bollinger

        close = _make_close([10.0, 11.0, 12.0, 13.0, 14.0])
        result = bollinger.calculate(close, period=3, std_dev=2.0)
        assert result["mid"].iloc[4] == pytest.approx(13.0)
        assert result["upper"].iloc[4] == pytest.approx(15.0)
        assert result["lower"].iloc[4] == pytest.approx(11.0)


# ---------------------------------------------------------------------------
# OBV
# ---------------------------------------------------------------------------


class TestOBV:
    def test_returns_series_same_length(self):
        from indicators import obv

        close = _rising(50)
        volume = _make_volume([1_000_000.0] * 50)
        result = obv.calculate(close, volume)
        assert isinstance(result, pd.Series)
        assert len(result) == 50

    def test_name_is_obv(self):
        from indicators import obv

        result = obv.calculate(_rising(10), _make_volume([1e6] * 10))
        assert result.name == "OBV"

    def test_rising_price_obv_increases(self):
        """Strictly rising prices → OBV should be monotonically increasing."""
        from indicators import obv

        close = _rising(50, step=1.0)
        volume = _make_volume([1_000_000.0] * 50)
        result = obv.calculate(close, volume)
        assert result.is_monotonic_increasing

    def test_falling_price_obv_decreases(self):
        """Strictly falling prices → OBV should be monotonically decreasing."""
        from indicators import obv

        close = _falling(50, step=1.0)
        volume = _make_volume([1_000_000.0] * 50)
        result = obv.calculate(close, volume)
        assert result.is_monotonic_decreasing

    def test_flat_price_obv_stays_constant_after_first(self):
        """Flat prices → direction = 0 → OBV stays at volume[0]."""
        from indicators import obv

        close = _flat(10, value=100.0)
        volume = _make_volume([500_000.0] * 10)
        result = obv.calculate(close, volume)
        # After first bar, all additions are 0 * volume = 0
        assert (result == result.iloc[0]).all()

    def test_unchanged_bar_does_not_change_obv(self):
        """
        When price is unchanged on a bar, OBV must not change on that bar.
        np.sign(0) == 0, so the volume contribution is 0.

        Sequence: up, unchanged, up
        prices:  100, 101, 101, 102
        volumes: 1000, 2000, 3000, 4000
        obv[0] = 1000
        obv[1] = 1000 + 2000 = 3000   (price up)
        obv[2] = 3000 + 0    = 3000   (price unchanged → no change)
        obv[3] = 3000 + 4000 = 7000   (price up)
        """
        from indicators import obv

        close = _make_close([100.0, 101.0, 101.0, 102.0])
        volume = _make_volume([1000.0, 2000.0, 3000.0, 4000.0])
        result = obv.calculate(close, volume)
        assert result.iloc[1] == pytest.approx(3000.0)   # up bar adds volume
        assert result.iloc[2] == pytest.approx(3000.0)   # unchanged bar — OBV frozen
        assert result.iloc[3] == pytest.approx(7000.0)   # up bar adds volume again

    def test_no_nan_in_output(self):
        """OBV should never produce NaN for valid inputs."""
        from indicators import obv

        close = _rising(100)
        volume = _make_volume([1_000_000.0] * 100)
        result = obv.calculate(close, volume)
        assert not result.isna().any()

    def test_no_inf_in_output(self):
        from indicators import obv

        close = _rising(100)
        volume = _make_volume([1_000_000.0] * 100)
        result = obv.calculate(close, volume)
        assert not result.isin([float("inf"), float("-inf")]).any()

    def test_known_values(self):
        """
        prices:  100, 101, 100, 102
        volumes: 1000, 2000, 3000, 4000
        obv[0] = 1000
        obv[1] = 1000 + 2000 = 3000   (price up)
        obv[2] = 3000 - 3000 = 0      (price down)
        obv[3] = 0 + 4000 = 4000      (price up)
        """
        from indicators import obv

        close = _make_close([100.0, 101.0, 100.0, 102.0])
        volume = _make_volume([1000.0, 2000.0, 3000.0, 4000.0])
        result = obv.calculate(close, volume)
        assert result.iloc[0] == pytest.approx(1000.0)
        assert result.iloc[1] == pytest.approx(3000.0)
        assert result.iloc[2] == pytest.approx(0.0)
        assert result.iloc[3] == pytest.approx(4000.0)

    def test_single_row(self):
        from indicators import obv

        result = obv.calculate(_make_close([100.0]), _make_volume([5000.0]))
        assert len(result) == 1
        assert result.iloc[0] == pytest.approx(5000.0)

    def test_empty_series_returns_empty(self):
        from indicators import obv

        result = obv.calculate(pd.Series(dtype=float), pd.Series(dtype=float))
        assert result.empty

    def test_raises_on_non_series_close(self):
        from indicators import obv

        with pytest.raises(TypeError):
            obv.calculate([1, 2, 3], _make_volume([1e6] * 3))  # type: ignore

    def test_raises_on_non_series_volume(self):
        from indicators import obv

        with pytest.raises(TypeError):
            obv.calculate(_rising(3), [1e6, 1e6, 1e6])  # type: ignore

    def test_raises_on_length_mismatch(self):
        from indicators import obv

        with pytest.raises(ValueError):
            obv.calculate(_rising(10), _make_volume([1e6] * 5))


# ---------------------------------------------------------------------------
# VMA
# ---------------------------------------------------------------------------


class TestVMA:
    def test_returns_series_same_length(self):
        from indicators import vma

        volume = _make_volume([1_000_000.0] * 50)
        result = vma.calculate(volume)
        assert isinstance(result, pd.Series)
        assert len(result) == 50

    def test_name_includes_period(self):
        from indicators import vma

        result = vma.calculate(_make_volume([1e6] * 50), period=20)
        assert result.name == "VMA_20"

    def test_first_period_minus_1_rows_are_nan(self):
        """First 19 rows (period-1) should be NaN for period=20."""
        from indicators import vma

        volume = _make_volume([1_000_000.0] * 100)
        result = vma.calculate(volume, period=20)
        assert result.iloc[:19].isna().all()
        assert not pd.isna(result.iloc[19])

    def test_constant_volume_vma_equals_volume(self):
        """Constant volume → rolling mean = that constant."""
        from indicators import vma

        volume = _make_volume([500_000.0] * 50)
        result = vma.calculate(volume, period=20)
        valid = result.dropna()
        assert valid.apply(lambda x: abs(x - 500_000.0) < 1.0).all()

    def test_no_inf_in_output(self):
        from indicators import vma

        volume = _make_volume([1_000_000.0] * 100)
        result = vma.calculate(volume, period=20)
        assert not result.isin([float("inf"), float("-inf")]).any()

    def test_empty_series_returns_empty(self):
        from indicators import vma

        result = vma.calculate(pd.Series(dtype=float))
        assert result.empty

    def test_raises_on_non_series_input(self):
        from indicators import vma

        with pytest.raises(TypeError):
            vma.calculate([1_000_000] * 50)  # type: ignore

    def test_raises_on_invalid_period(self):
        from indicators import vma

        with pytest.raises(ValueError):
            vma.calculate(_make_volume([1e6] * 50), period=0)

    def test_known_value(self):
        """VMA(3) of [1,2,3,4,5] at index 4 = (3+4+5)/3 = 4.0"""
        from indicators import vma

        volume = _make_volume([1.0, 2.0, 3.0, 4.0, 5.0])
        result = vma.calculate(volume, period=3)
        assert result.iloc[4] == pytest.approx(4.0)


# ---------------------------------------------------------------------------
# Integration tests
# ---------------------------------------------------------------------------


@pytest.mark.integration
class TestIndicatorsIntegration:
    """
    Live integration tests — fetch RELIANCE OHLCV from Kite and verify
    all indicators produce valid output.

    Run with:
        pytest tests/test_indicators.py -v -m integration
    """

    @pytest.fixture(autouse=True)
    def fetch_reliance(self):
        from datetime import date, timedelta
        from data.kite_handler import KiteHandler

        handler = KiteHandler()
        handler.is_authenticated()

        to_date = date.today()
        from_date = to_date - timedelta(days=365)
        df = handler.get_historical("RELIANCE", from_date, to_date)

        assert len(df) >= 200, f"Expected 200+ rows, got {len(df)}"

        self.close = df["close"].reset_index(drop=True)
        self.volume = df["volume"].reset_index(drop=True)

    def test_ema_no_nan_in_last_50_rows(self):
        from indicators import ema

        for period in (9, 20, 50, 200):
            result = ema.calculate(self.close, period=period)
            assert not result.iloc[-50:].isna().any(), \
                f"EMA({period}) has NaN in last 50 rows"

    def test_rsi_no_nan_in_last_50_rows(self):
        from indicators import rsi

        result = rsi.calculate(self.close)
        assert not result.iloc[-50:].isna().any()

    def test_rsi_values_between_0_and_100(self):
        from indicators import rsi

        result = rsi.calculate(self.close)
        valid = result.dropna()
        assert (valid >= 0).all() and (valid <= 100).all()

    def test_macd_no_nan_in_last_50_rows(self):
        from indicators import macd

        result = macd.calculate(self.close)
        for key in ("macd", "signal", "histogram"):
            assert not result[key].iloc[-50:].isna().any(), \
                f"MACD {key} has NaN in last 50 rows"

    def test_bollinger_no_nan_in_last_50_rows(self):
        from indicators import bollinger

        result = bollinger.calculate(self.close)
        for key in ("upper", "mid", "lower"):
            assert not result[key].iloc[-50:].isna().any(), \
                f"Bollinger {key} has NaN in last 50 rows"

    def test_obv_no_nan(self):
        from indicators import obv

        result = obv.calculate(self.close, self.volume)
        assert not result.isna().any()

    def test_vma_no_nan_in_last_50_rows(self):
        from indicators import vma

        result = vma.calculate(self.volume)
        assert not result.iloc[-50:].isna().any()

    def test_no_inf_in_any_indicator(self):
        from indicators import ema, rsi, macd, bollinger, obv, vma

        checks = [
            ema.calculate(self.close, 20),
            rsi.calculate(self.close),
            obv.calculate(self.close, self.volume),
            vma.calculate(self.volume),
        ]
        for s in checks:
            assert not s.isin([float("inf"), float("-inf")]).any()

        for result in (macd.calculate(self.close), bollinger.calculate(self.close)):
            for s in result.values():
                assert not s.isin([float("inf"), float("-inf")]).any()
