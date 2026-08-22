"""
Position Risk Alert Monitor (SL_ENTRY_FRAMEWORK v2.4 Rule 10)

Monitors open positions for adverse moves:
- Triggers when P&L <= -5.0% OR adverse move <= -0.70R.
- Cooldown: Max 1 alert per position per 24 hours.
- Format: PURELY INFORMATIONAL context (current price, SL level, R drawdown).
  Strictly NO exit recommendations, NO panic calls, NO action buttons.
"""

import json
import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

import config
from journal.journal_db import get_open_trades

logger = logging.getLogger(__name__)

_STATE_FILE = Path("data/position_alert_state.json")


def _load_alert_state() -> Dict[str, str]:
    """Load alert timestamps to enforce 24h cooldown."""
    if not _STATE_FILE.exists():
        return {}
    try:
        with open(_STATE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        logger.error("Failed to load alert state: %s", e)
        return {}


def _save_alert_state(state: Dict[str, str]) -> None:
    """Save alert timestamps."""
    _STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(_STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=2)
    except Exception as e:
        logger.error("Failed to save alert state: %s", e)


def check_position_drawdown_alerts(
    live_quotes: Optional[Dict[str, Dict[str, Any]]] = None,
    open_trades: Optional[List[Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    """
    Check all open trades for drawdown alert conditions.

    Args:
        live_quotes: Dict of symbol -> quote info (e.g. {'ltp': 1234.5})
        open_trades: List of open trade dicts from journal_db

    Returns:
        List of generated alert payloads to dispatch via Telegram.
    """
    trades = open_trades if open_trades is not None else get_open_trades()
    quotes = live_quotes or {}
    state = _load_alert_state()
    now = datetime.now()
    cooldown_delta = timedelta(hours=config.ALERT_COOLDOWN_HOURS)

    alerts_to_send = []

    for t in trades:
        sym = t["symbol"]
        entry = float(t["entry_price"])
        sl = float(t.get("sl_current") or t["sl"])
        trade_id = str(t.get("id") or sym)

        quote = quotes.get(sym, {})
        ltp = float(quote.get("ltp") or quote.get("last_price") or quote.get("close") or 0.0)

        if ltp <= 0 or entry <= 0:
            continue

        # Calculate current drawdown % and R drawdown
        pnl_pct = (ltp - entry) / entry * 100.0
        risk_per_share = entry - sl if entry > sl else 0.0
        drawdown_r = (ltp - entry) / risk_per_share if risk_per_share > 0 else 0.0

        # Check alert threshold: loss_pct <= -5.0% OR loss_R <= -0.70R
        is_triggered = (pnl_pct <= config.ALERT_LOSS_PCT) or (drawdown_r <= config.ALERT_LOSS_R)

        if is_triggered:
            # Check cooldown
            last_alert_str = state.get(trade_id)
            if last_alert_str:
                try:
                    last_alert_dt = datetime.fromisoformat(last_alert_str)
                    if now - last_alert_dt < cooldown_delta:
                        logger.info("Position alert for %s suppressed (cooldown active)", sym)
                        continue
                except ValueError:
                    pass

            # Construct purely informational alert message
            message = (
                f"ℹ️ *POSITION DRAWDOWN ALERT: {sym}*\n\n"
                f"• Entry: ₹{entry:.2f}\n"
                f"• Current CMP: ₹{ltp:.2f} ({pnl_pct:+.2f}%)\n"
                f"• Active SL: ₹{sl:.2f} (Dist to SL: {((ltp - sl)/ltp * 100):.2f}%)\n"
                f"• Drawdown: {drawdown_r:.2f}R\n\n"
                f"_Note: Position is approaching stop zone. Structure remains active until stop is hit._"
            )

            alerts_to_send.append({
                "trade_id": trade_id,
                "symbol": sym,
                "entry": entry,
                "cmp": ltp,
                "sl": sl,
                "pnl_pct": round(pnl_pct, 2),
                "drawdown_r": round(drawdown_r, 2),
                "message": message,
            })

            # Update state timestamp
            state[trade_id] = now.isoformat()

    if alerts_to_send:
        _save_alert_state(state)

    return alerts_to_send
