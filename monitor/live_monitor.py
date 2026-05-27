"""
Live Monitor — real-time market monitoring via KiteTicker WebSocket.

Monitors open positions and entry watchlist for:
  - SL hit events
  - Target hit events
  - Entry zone proximity alerts
"""

import logging
from typing import Any, Optional

from alerts.event_alerts import (
    check_entry_alert,
    check_sl_hit,
    check_target_hit,
    format_entry_alert,
    format_sl_alert,
    format_target_alert,
)
from alerts.telegram_bot import send_message

logger = logging.getLogger(__name__)


class LiveMonitor:
    """
    Live market monitor using KiteTicker WebSocket.

    Monitors a watchlist for SL hits, target hits, and entry zone alerts.
    """

    def __init__(self, kite_handler: Any, watchlist: list[dict[str, Any]]) -> None:
        """
        Args:
            kite_handler: KiteHandler instance (has ._kite for KiteTicker)
            watchlist:    List of dicts with keys:
                          {symbol, instrument_token, entry, sl, t1, t2, avg_volume}
        """
        self._kite_handler = kite_handler
        self._watchlist = {item["symbol"]: item for item in watchlist}
        self._tick_buffers: dict[str, list[dict]] = {
            item["symbol"]: [] for item in watchlist
        }
        self._fired_sl: set[str] = set()
        self._fired_target: set[str] = set()
        self._ticker = None

    def start(self) -> None:
        """Subscribe to instrument tokens and start monitoring."""
        tokens = [item["instrument_token"] for item in self._watchlist.values()]

        if not tokens:
            logger.warning("LiveMonitor: empty watchlist — nothing to monitor")
            return

        try:
            from kiteconnect import KiteTicker

            self._ticker = KiteTicker(
                self._kite_handler._api_key,
                self._kite_handler._access_token,
            )

            def on_ticks(ws, ticks):
                for tick in ticks:
                    self._process_tick(tick)

            def on_connect(ws, response):
                ws.subscribe(tokens)
                ws.set_mode(ws.MODE_FULL, tokens)
                logger.info("LiveMonitor started for %d symbols", len(tokens))

            self._ticker.on_ticks = on_ticks
            self._ticker.on_connect = on_connect
            self._ticker.connect(threaded=True)

        except ImportError:
            logger.error("kiteconnect not available — LiveMonitor cannot start")
        except Exception as exc:
            logger.error("LiveMonitor start failed: %s", exc)

    def stop(self) -> None:
        """Stop the WebSocket connection."""
        if self._ticker:
            try:
                self._ticker.close()
            except Exception:
                pass
            self._ticker = None
            logger.info("LiveMonitor stopped")

    def _process_tick(self, tick: dict[str, Any]) -> None:
        """Process a single tick from KiteTicker."""
        token = tick.get("instrument_token")

        # Find symbol by token
        symbol = None
        for sym, item in self._watchlist.items():
            if item["instrument_token"] == token:
                symbol = sym
                break

        if not symbol:
            return

        item = self._watchlist[symbol]
        cmp = tick.get("last_price", 0)
        volume = tick.get("volume_traded", tick.get("volume", 0))

        # Update tick buffer (keep last 50)
        self._tick_buffers[symbol].append({
            "price": cmp,
            "volume": volume,
            "timestamp": tick.get("exchange_timestamp", ""),
        })
        if len(self._tick_buffers[symbol]) > 50:
            self._tick_buffers[symbol] = self._tick_buffers[symbol][-50:]

        # Check SL hit
        sl = item.get("sl", 0)
        if sl and symbol not in self._fired_sl:
            if check_sl_hit(symbol, cmp, sl):
                msg = format_sl_alert(symbol, cmp, sl)
                send_message(msg)
                self._fired_sl.add(symbol)
                logger.info("%s: SL HIT at ₹%.2f", symbol, cmp)

        # Check target hit
        t1 = item.get("t1", 0)
        t2 = item.get("t2")
        if t1 and symbol not in self._fired_target:
            hit = check_target_hit(symbol, cmp, t1, t2)
            if hit:
                target_price = t2 if hit == "T2" else t1
                next_target = t2 if hit == "T1" and t2 else None
                msg = format_target_alert(symbol, cmp, hit, target_price, next_target)
                send_message(msg)
                self._fired_target.add(symbol)
                logger.info("%s: %s HIT at ₹%.2f", symbol, hit, cmp)

        # Check entry alert
        entry = item.get("entry", 0)
        avg_volume = item.get("avg_volume", 0)
        if entry and avg_volume:
            alert = check_entry_alert(
                symbol=symbol,
                cmp=cmp,
                entry=entry,
                tick_buffer=self._tick_buffers[symbol],
                avg_volume=avg_volume,
            )
            if alert:
                msg = format_entry_alert(alert)
                send_message(msg)


def get_watchlist_from_journal(kite_handler: Any) -> list[dict[str, Any]]:
    """
    Build a watchlist from open journal trades.

    Returns list of dicts ready for LiveMonitor.
    """
    from journal.journal_db import get_open_trades

    open_trades = get_open_trades()
    if not open_trades:
        return []

    kite_handler.warm_instrument_cache()
    watchlist = []

    for trade in open_trades:
        symbol = trade["symbol"]
        try:
            token = kite_handler._resolve_instrument_token(symbol)
        except Exception:
            logger.warning("%s: could not resolve instrument token — skipping", symbol)
            continue

        watchlist.append({
            "symbol": symbol,
            "instrument_token": token,
            "entry": trade.get("entry_price", 0),
            "sl": trade.get("sl", 0),
            "t1": trade.get("t1", 0),
            "t2": trade.get("t2"),
            "avg_volume": 0,  # Will be populated by caller if needed
        })

    return watchlist
