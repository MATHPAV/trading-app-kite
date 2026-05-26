"""
Filter engine package.

Public API:
    from filters import BaseFilter, FilterEngine
    from filters import EMAFilter, RSIFilter, VolumeFilter, MACDFilter
"""

from filters.base_filter import BaseFilter
from filters.ema_filter import EMAFilter
from filters.rsi_filter import RSIFilter
from filters.volume_filter import VolumeFilter
from filters.macd_filter import MACDFilter
from filters.filter_engine import FilterEngine

__all__ = [
    "BaseFilter",
    "EMAFilter",
    "RSIFilter",
    "VolumeFilter",
    "MACDFilter",
    "FilterEngine",
]
