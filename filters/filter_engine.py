"""
Filter Engine — loads active filters from config and applies them to a
universe of stocks, returning a shortlist of those that pass all filters.

Design rules (from design.md):
  - active_filters list in config.py drives which filters run
  - Adding a new filter = create filters/<name>.py + add name to config.py
  - Disabling a filter = remove its name from config.ACTIVE_FILTERS
  - No code changes needed here to add/remove filters
"""

import importlib
import logging
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

import pandas as pd

import config
from filters.base_filter import BaseFilter

logger = logging.getLogger(__name__)


def _load_filter(module_name: str) -> BaseFilter:
    """
    Dynamically import filters.<module_name> and return an instance of
    the filter class it contains.

    Convention: the filter class name is the CamelCase version of the
    module name, e.g. ema_filter → EMAFilter, rsi_filter → RSIFilter.

    Raises:
        ImportError:   If the module cannot be found.
        AttributeError: If the expected class is not in the module.
    """
    # Build expected class name: ema_filter → EmaFilter → override with known map
    _CLASS_MAP = {
        "ema_filter":    "EMAFilter",
        "rsi_filter":    "RSIFilter",
        "volume_filter": "VolumeFilter",
        "macd_filter":   "MACDFilter",
        # When adding a new filter, add its mapping here.
        # Rule: module_name → ClassName
        # e.g. "bollinger_filter" → "BollingerFilter"
        # e.g. "obv_filter"       → "OBVFilter"
        # If your class name follows simple TitleCase, the fallback handles it.
        # If it has acronyms (EMA, RSI, MACD, OBV), add it explicitly here.
    }

    class_name = _CLASS_MAP.get(
        module_name,
        "".join(word.capitalize() for word in module_name.split("_")),
    )

    module = importlib.import_module(f"filters.{module_name}")
    cls = getattr(module, class_name)
    return cls()


class FilterEngine:
    """
    Runs all active filters against a universe of stocks and returns
    the shortlist that passes every filter.

    Usage:
        engine = FilterEngine()
        shortlist = engine.run(stock_data_map)

    Args:
        active_filters: Override the filter list from config (useful for testing).
        max_workers:    Thread pool size for parallel filtering.
    """

    def __init__(
        self,
        active_filters: list[str] | None = None,
        max_workers: int | None = None,
    ) -> None:
        filter_names = active_filters if active_filters is not None else config.ACTIVE_FILTERS
        self._filters: list[BaseFilter] = []

        for name in filter_names:
            try:
                f = _load_filter(name)
                self._filters.append(f)
                logger.info("Loaded filter: %s", f.name)
            except ModuleNotFoundError:
                logger.warning("Filter module not found: %s — skipping", name)
                continue
            except AttributeError as exc:
                logger.error("Failed to load filter '%s': %s", name, exc)
                raise

        self._max_workers: int = max_workers if max_workers is not None else config.PARALLEL_WORKERS

    @property
    def active_filter_names(self) -> list[str]:
        return [f.name for f in self._filters]

    def _passes_all(self, symbol: str, df: pd.DataFrame) -> bool:
        """Return True if the stock passes every active filter."""
        for f in self._filters:
            try:
                if not f.apply(df):
                    return False
            except Exception as exc:
                logger.warning(
                    "Filter %s raised an exception for %s: %s — treating as FAIL",
                    f.name,
                    symbol,
                    exc,
                )
                return False
        return True

    def run(
        self,
        stock_data: dict[str, pd.DataFrame],
    ) -> dict[str, pd.DataFrame]:
        """
        Apply all active filters to every stock in stock_data.

        Args:
            stock_data: Mapping of symbol → OHLCV DataFrame.
                        Each DataFrame must have columns:
                        [date, open, high, low, close, volume]

        Returns:
            Filtered mapping — only stocks that passed all filters.
            Preserves the original DataFrames (no copy).
        """
        if not self._filters:
            logger.warning("No active filters — returning full universe (%d stocks)", len(stock_data))
            return dict(stock_data)

        start = time.time()
        shortlist: dict[str, pd.DataFrame] = {}

        logger.info(
            "FilterEngine: running %d filter(s) on %d stocks with %d workers",
            len(self._filters),
            len(stock_data),
            self._max_workers,
        )

        with ThreadPoolExecutor(max_workers=self._max_workers) as executor:
            future_to_symbol = {
                executor.submit(self._passes_all, symbol, df): symbol
                for symbol, df in stock_data.items()
            }

            for future in as_completed(future_to_symbol):
                symbol = future_to_symbol[future]
                try:
                    passed = future.result()
                except Exception as exc:
                    logger.error("Unexpected error filtering %s: %s", symbol, exc)
                    passed = False

                if passed:
                    shortlist[symbol] = stock_data[symbol]

        elapsed = time.time() - start
        logger.info(
            "FilterEngine: %d/%d stocks passed in %.1fs",
            len(shortlist),
            len(stock_data),
            elapsed,
        )

        return shortlist
