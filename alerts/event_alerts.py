"""
Event-based alerts — SL hit, target hit, and entry zone proximity alerts.

Entry alerts use tick direction + volume analysis to classify signal strength.
All alerts have a 30-minute cooldown per symbol to prevent spam.
"""

import logging
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

# Default proximity threshold: alert when CMP is within this % of entry
ENTRY_PROXIMITY_PCT: float = 0.5

# Cooldown in seconds (30 minutes)
COOLDOWN_SECONDS: int = 30 * 60

# Volume thresholds for signal classification
VOLUME_HIGH_RATIO: float = 1.2
VOLUME_LOW_RATIO: float = 0.8


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------


@dataclass
class EntryAlert:
    """Represents an entry zone proximity alert."""

    symbol: str
    cmp: float
    entry: float
    direction: str          # "Rising" or "Falling"
    price_change_pct: float  # % change over last 10 ticks
    volume_ratio: float     # current volume / avg_volume
    volume_trend: str       # "rising" or "falling"
    signal: str             # "Strong", "Caution", "Warning", "Neutral"
    timestamp: datetime = field(default_factory=datetime.now)


# ---------------------------------------------------------------------------
# Cooldown tracking
# ---------------------------------------------------------------------------

# symbol → last alert timestamp (epoch seconds)
_cooldown_map: dict[str, float] = {}

# SL/target one-shot tracking: symbol → set of fired event types
_fired_events: dict[str, set[str]] = {}


def reset_cooldowns() -> None:
    """Reset all cooldown state — useful for testing."""
    _cooldown_map.clear()
    _fired_events.clear()


def _is_in_cooldown(symbol: str) -> bool:
    """Check if a symbol is still in cooldown."""
    last_fired = _cooldown_map.get(symbol)
    if last_fired is None:
        return False
    return (time.time() - last_fired) < COOLDOWN_SECONDS


def _set_cooldown(symbol: str) -> None:
    """Record that an alert was just fired for this symbol."""
    _cooldown_map[symbol] = time.time()


# ---------------------------------------------------------------------------
# SL / Target alerts (fire once only)
# ---------------------------------------------------------------------------


def check_sl_hit(position: dict, live_price: float) -> bool:
    """
    Return True if CMP has crossed below SL.

    Fires only once per symbol — subsequent calls return False.

    Args:
        position: dict with keys "symbol" and "sl"
        live_price: current market price
    """
    symbol = position["symbol"]
    sl = position["sl"]

    events = _fired_events.setdefault(symbol, set())
    if "sl_hit" in events:
        return False

    if live_price < sl:
        events.add("sl_hit")
        return True
    return False


def check_target_hit(position: dict, live_price: float) -> bool:
    """
    Return True if CMP has crossed above T1 or T2.

    Fires only once per symbol — subsequent calls return False.

    Args:
        position: dict with keys "symbol", "t1", and optionally "t2"
        live_price: current market price
    """
    symbol = position["symbol"]
    t1 = position.get("t1", float("inf"))
    t2 = position.get("t2", float("inf"))

    events = _fired_events.setdefault(symbol, set())
    if "target_hit" in events:
        return False

    if live_price >= t1 or live_price >= t2:
        events.add("target_hit")
        return True
    return False


# ---------------------------------------------------------------------------
# Entry zone alert
# ---------------------------------------------------------------------------


def check_entry_alert(
    symbol: str,
    cmp: float,
    entry: float,
    tick_buffer: list[float],
    avg_volume: float,
    current_volume: Optional[float] = None,
    proximity_pct: float = ENTRY_PROXIMITY_PCT,
) -> Optional[EntryAlert]:
    """
    Check if CMP is within proximity of entry and classify the signal.

    Args:
        symbol:        Trading symbol, e.g. "RELIANCE"
        cmp:           Current market price
        entry:         Target entry price
        tick_buffer:   Last 10 tick prices (oldest first)
        avg_volume:    20-day average volume
        current_volume: Current session volume (defaults to avg_volume if None)
        proximity_pct: Alert threshold as % distance from entry (default 0.5%)

    Returns:
        EntryAlert if conditions met and not in cooldown, else None.
    """
    # 1. Check proximity — within proximity_pct of entry
    distance_pct = abs(cmp - entry) / entry * 100
    if distance_pct > proximity_pct:
        return None

    # 2. Check cooldown
    if _is_in_cooldown(symbol):
        logger.debug("%s: entry alert in cooldown — skipping", symbol)
        return None

    # 3. Calculate direction from tick buffer
    if len(tick_buffer) < 2:
        direction = "Rising"
        price_change_pct = 0.0
    else:
        first = tick_buffer[0]
        last = tick_buffer[-1]
        price_change_pct = ((last - first) / first) * 100 if first != 0 else 0.0
        direction = "Rising" if price_change_pct >= 0 else "Falling"

    # 4. Calculate volume ratio
    vol = current_volume if current_volume is not None else avg_volume
    volume_ratio = vol / avg_volume if avg_volume > 0 else 1.0
    volume_trend = "rising" if volume_ratio >= 1.0 else "falling"

    # 5. Classify signal
    if direction == "Rising" and volume_ratio > VOLUME_HIGH_RATIO:
        signal = "Strong"
    elif direction == "Rising" and volume_ratio < VOLUME_LOW_RATIO:
        signal = "Caution"
    elif direction == "Falling" and volume_ratio > VOLUME_HIGH_RATIO:
        signal = "Warning"
    else:
        signal = "Neutral"

    # 6. Set cooldown and return alert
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
    )


# ---------------------------------------------------------------------------
# Alert formatting
# ---------------------------------------------------------------------------


def format_event_alert(event_type: str, symbol: str, cmp: float, level: float) -> str:
    """Format an SL/target event alert for Telegram."""
    if event_type == "sl_hit":
        return (
            f"🔴 SL HIT — {symbol}\n"
            f"CMP ₹{cmp:.0f} crossed below SL ₹{level:.0f}\n"
            f"Action required now"
        )
    elif event_type == "target_hit":
        return (
            f"🟢 TARGET HIT — {symbol}\n"
            f"CMP ₹{cmp:.0f} crossed above Target ₹{level:.0f}\n"
            f"Consider booking profits"
        )
    return f"⚪ EVENT — {symbol} CMP ₹{cmp:.0f} Level ₹{level:.0f}"


def format_entry_alert(alert: EntryAlert) -> str:
    """Format an entry zone alert for Telegram based on signal strength."""
    proximity = round(abs(alert.cmp - alert.entry) / alert.entry * 100, 2)
    dir_arrow = "↑" if alert.direction == "Rising" else "↓"
    dir_sign = "+" if alert.price_change_pct >= 0 else ""
    vol_icon = "✅" if alert.volume_trend == "rising" else "⚠️"

    if alert.signal == "Strong":
        emoji = "📈"
        label = "ENTRY ZONE"
        signal_text = "Strong — breakout likely"
        action = "Watch for entry"
    elif alert.signal == "Caution":
        emoji = "⚠️"
        label = "ENTRY ZONE"
        signal_text = "Weak — low conviction breakout"
        action = "Wait for volume confirmation"
    elif alert.signal == "Warning":
        emoji = "🔴"
        label = "ENTRY BREAK"
        signal_text = "Thesis breaking — do not enter"
        action = "Remove from watchlist"
    else:  # Neutral
        emoji = "⚪"
        label = "ENTRY ZONE"
        signal_text = "Neutral — wait for direction"
        action = "Monitor closely"

    return (
        f"{emoji} {label} — {alert.symbol}\n"
        f"CMP ₹{alert.cmp:.0f} → Entry ₹{alert.entry:.0f} ({proximity}% away)\n"
        f"Direction: {alert.direction} {dir_arrow} "
        f"({dir_sign}{alert.price_change_pct}% last 5 min)\n"
        f"Volume: {alert.volume_ratio}x average — {alert.volume_trend} {vol_icon}\n"
        f"Signal: {signal_text}\n"
        f"Action: {action}"
    )
