"""
Event Alerts — instant rule-based alerts for live market events.

Includes entry zone proximity alerts with direction/volume classification,
SL hit alerts, and target hit alerts.

All alerts have a 30-minute cooldown per symbol.
"""

import logging
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

logger = logging.getLogger(__name__)

COOLDOWN_SECONDS: int = 1800  # 30 minutes

# Module-level cooldown tracking
_cooldowns: dict[str, float] = {}


@dataclass
class EntryAlert:
    """Represents an entry zone proximity alert."""
    symbol: str
    cmp: float
    entry: float
    direction: str          # "Rising" or "Falling"
    price_change_pct: float
    volume_ratio: float
    volume_trend: str       # "Rising" or "Declining"
    signal: str             # "Strong" / "Caution" / "Warning" / "Neutral"
    timestamp: str          # ISO format


def reset_cooldown(symbol: str) -> None:
    """Remove symbol from cooldown tracking."""
    _cooldowns.pop(symbol, None)


def reset_all_cooldowns() -> None:
    """Clear all cooldowns — useful for testing."""
    _cooldowns.clear()


def _is_in_cooldown(symbol: str) -> bool:
    """Check if symbol is still in cooldown."""
    last = _cooldowns.get(symbol)
    if last is None:
        return False
    return (time.time() - last) < COOLDOWN_SECONDS


def _set_cooldown(symbol: str) -> None:
    """Record that an alert was just fired."""
    _cooldowns[symbol] = time.time()


def _classify_signal(direction: str, volume_ratio: float) -> str:
    """Classify signal based on direction and volume ratio."""
    if direction == "Rising" and volume_ratio > 1.2:
        return "Strong"
    elif direction == "Rising" and volume_ratio < 0.8:
        return "Caution"
    elif direction == "Falling" and volume_ratio > 1.2:
        return "Warning"
    elif direction == "Falling" and volume_ratio < 0.8:
        return "Neutral"
    else:
        # Between 0.8 and 1.2 — use direction
        return "Caution" if direction == "Rising" else "Neutral"


# ---------------------------------------------------------------------------
# Entry alert
# ---------------------------------------------------------------------------


def check_entry_alert(
    symbol: str,
    cmp: float,
    entry: float,
    tick_buffer: list[dict],
    avg_volume: float,
    proximity_pct: float = 0.5,
) -> Optional[EntryAlert]:
    """
    Check if CMP is within proximity of entry and classify signal.

    Args:
        symbol:        Trading symbol
        cmp:           Current market price
        entry:         Target entry price
        tick_buffer:   List of dicts with {price, volume, timestamp}
        avg_volume:    20-day average daily volume
        proximity_pct: Alert threshold (default 0.5%)

    Returns:
        EntryAlert if conditions met and not in cooldown, else None.
    """
    # Check proximity
    distance_pct = abs(cmp - entry) / entry * 100
    if distance_pct > proximity_pct:
        return None

    # Check cooldown
    if _is_in_cooldown(symbol):
        return None

    # Calculate direction from tick buffer
    if len(tick_buffer) < 2:
        direction = "Rising"
        price_change_pct = 0.0
    else:
        ref_idx = max(0, len(tick_buffer) - 10)
        price_5_min_ago = tick_buffer[ref_idx]["price"]
        price_change_pct = ((cmp - price_5_min_ago) / price_5_min_ago * 100) if price_5_min_ago else 0.0
        direction = "Rising" if cmp >= price_5_min_ago else "Falling"

    # Calculate volume ratio
    if avg_volume > 0 and tick_buffer:
        recent_ticks = tick_buffer[-10:] if len(tick_buffer) >= 10 else tick_buffer
        recent_volume = sum(t.get("volume", 0) for t in recent_ticks)
        # Normalize: avg_volume is daily, divide by 375 (minutes in trading day) * 10 ticks
        expected_volume = (avg_volume / 375) * len(recent_ticks)
        volume_ratio = recent_volume / expected_volume if expected_volume > 0 else 1.0
    else:
        volume_ratio = 1.0

    volume_trend = "Rising" if volume_ratio > 1.0 else "Declining"

    # Classify signal
    signal = _classify_signal(direction, volume_ratio)

    # Set cooldown
    _set_cooldown(symbol)

    return EntryAlert(
        symbol=symbol,
        cmp=cmp,
        entry=entry,
        direction=direction,
        price_change_pct=round(price_change_pct, 2),
        volume_ratio=round(volume_ratio, 2),
        volume_trend=volume_trend,
        signal=signal,
        timestamp=datetime.now().isoformat(),
    )


# ---------------------------------------------------------------------------
# SL / Target checks
# ---------------------------------------------------------------------------


def check_sl_hit(symbol: str, cmp: float, sl: float) -> bool:
    """Return True if CMP has crossed below SL."""
    return cmp <= sl


def check_target_hit(symbol: str, cmp: float, t1: float, t2: float = None) -> Optional[str]:
    """
    Return "T2" if cmp >= t2, "T1" if cmp >= t1, else None.
    T2 checked first (higher priority).
    """
    if t2 and cmp >= t2:
        return "T2"
    if cmp >= t1:
        return "T1"
    return None


# ---------------------------------------------------------------------------
# Alert formatting
# ---------------------------------------------------------------------------


def format_entry_alert(alert: EntryAlert) -> str:
    """Format entry alert for Telegram (HTML parse mode)."""
    from sector_map import get_sector

    proximity = abs(alert.cmp - alert.entry) / alert.entry * 100
    dir_arrow = "↑" if alert.direction == "Rising" else "↓"
    sign = "+" if alert.price_change_pct >= 0 else ""
    vol_icon = "✅" if alert.volume_trend == "Rising" else "❌"
    sector = get_sector(alert.symbol)

    if alert.signal == "Strong":
        return (
            f"📈 <b>ENTRY ZONE — {alert.symbol}</b> [{sector}]\n"
            f"CMP ₹{alert.cmp:.0f} → Entry ₹{alert.entry:.0f} ({proximity:.2f}% away)\n"
            f"Direction: Rising {dir_arrow} ({sign}{alert.price_change_pct:.2f}% last 5 min)\n"
            f"Volume: {alert.volume_ratio:.1f}x average — rising {vol_icon}\n"
            f"Signal: <b>Strong</b> — breakout likely\n"
            f"Action: Watch for entry"
        )
    elif alert.signal == "Caution":
        return (
            f"⚠️ <b>ENTRY ZONE — {alert.symbol}</b> [{sector}]\n"
            f"CMP ₹{alert.cmp:.0f} → Entry ₹{alert.entry:.0f} ({proximity:.2f}% away)\n"
            f"Direction: {alert.direction} {dir_arrow}\n"
            f"Volume: {alert.volume_ratio:.1f}x average — {alert.volume_trend.lower()} {vol_icon}\n"
            f"Signal: <b>Caution</b> — low conviction breakout\n"
            f"Action: Wait for volume confirmation"
        )
    elif alert.signal == "Warning":
        return (
            f"🔴 <b>ENTRY BREAK — {alert.symbol}</b> [{sector}]\n"
            f"CMP ₹{alert.cmp:.0f} falling through entry ₹{alert.entry:.0f}\n"
            f"Direction: Falling {dir_arrow} ({sign}{alert.price_change_pct:.2f}% last 5 min)\n"
            f"Volume: {alert.volume_ratio:.1f}x average — rising\n"
            f"Signal: <b>Warning</b> — thesis breaking\n"
            f"Action: Do not enter"
        )
    else:  # Neutral
        return (
            f"⚪ <b>ENTRY ZONE — {alert.symbol}</b> [{sector}]\n"
            f"CMP ₹{alert.cmp:.0f} → Entry ₹{alert.entry:.0f} ({proximity:.2f}% away)\n"
            f"Direction: Falling {dir_arrow}\n"
            f"Volume: {alert.volume_ratio:.1f}x average — declining\n"
            f"Signal: <b>Neutral</b> — wait for direction\n"
            f"Action: Monitor closely"
        )


def format_sl_alert(symbol: str, cmp: float, sl: float) -> str:
    """Format SL hit alert for Telegram."""
    from sector_map import get_sector
    sector = get_sector(symbol)
    return (
        f"🔴 <b>SL HIT — {symbol}</b> [{sector}]\n"
        f"CMP ₹{cmp:.0f} crossed below SL ₹{sl:.0f}\n"
        f"<b>Action required now</b>"
    )


def format_target_alert(
    symbol: str,
    cmp: float,
    target_level: str,
    target_price: float,
    next_target: float = None,
    entry_price: float = None,
) -> str:
    """Format target hit alert for Telegram."""
    from sector_map import get_sector
    sector = get_sector(symbol)
    upside_str = ""
    if entry_price and target_price:
        upside_pct = (target_price - entry_price) / entry_price * 100
        upside_str = f" ({upside_pct:.1f}% from entry)"
    next_line = f"\nNext target: ₹{next_target:.0f}" if next_target else ""
    return (
        f"🎯 <b>{target_level} HIT — {symbol}</b> [{sector}]\n"
        f"CMP ₹{cmp:.0f} crossed above {target_level} ₹{target_price:.0f}{upside_str}\n"
        f"Consider booking partial profits{next_line}"
    )
