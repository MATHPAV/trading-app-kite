"""
Scheduled Alerts — morning brief (9 AM) and evening summary (5:30 PM).
"""

import logging
from datetime import date
from typing import Any, Optional

from alerts.telegram_bot import send_message

logger = logging.getLogger(__name__)


def format_morning_brief(
    intelligence_results: list[dict[str, Any]],
    date_str: Optional[str] = None,
) -> str:
    """
    Format morning brief from journal intelligence results.

    Returns formatted HTML string for Telegram.
    """
    if date_str is None:
        date_str = date.today().strftime("%d %b %Y")

    if not intelligence_results:
        return f"📊 <b>Morning Brief — {date_str}</b>\nNo open positions."

    lines = [f"📊 <b>Morning Brief — {date_str}</b>\n"]

    for result in intelligence_results:
        symbol = result.get("symbol", "?")
        recommendation = result.get("recommendation", "Hold")
        cmp = result.get("cmp", 0)
        reason = result.get("reason", "")
        sl_approaching = result.get("sl_approaching", False)
        target_approaching = result.get("target_approaching", False)

        entry_line = ""
        if "entry_price" in result:
            entry_line = f" | Entry ₹{result['entry_price']:.0f}"

        sl_line = ""
        if "updated_sl" in result and result["updated_sl"]:
            sl_line = f" | SL ₹{result['updated_sl']:.0f}"

        lines.append(f"<b>{symbol}</b> — {recommendation}")
        if cmp:
            lines.append(f"CMP ₹{cmp:.0f}{entry_line}{sl_line}")
        if reason:
            lines.append(reason)
        if sl_approaching:
            lines.append("⚠️ SL approaching!")
        if target_approaching:
            lines.append("🎯 Target approaching!")
        lines.append("")

    return "\n".join(lines).strip()


def format_evening_summary(
    haiku_results: dict[str, dict[str, Any]],
    sonnet_results: dict[str, dict[str, Any]],
    portfolio_pnl: float = 0.0,
    date_str: Optional[str] = None,
) -> str:
    """
    Format evening summary from scan results.

    Returns formatted HTML string for Telegram.
    """
    if date_str is None:
        date_str = date.today().strftime("%d %b %Y")

    total = len(haiku_results)
    take_trade = [s for s, r in haiku_results.items() if r.get("verdict") == "TAKE TRADE"]
    wait = [s for s, r in haiku_results.items() if r.get("verdict") == "WAIT"]

    pnl_sign = "+" if portfolio_pnl >= 0 else ""
    lines = [
        f"📋 <b>EOD Summary — {date_str}</b>",
        f"Scan: {total} stocks | ✅ Take Trade: {len(take_trade)} | ⏳ Wait: {len(wait)}",
        f"Portfolio P&L: {pnl_sign}₹{portfolio_pnl:,.0f}",
    ]

    if take_trade:
        lines.append("\n<b>Take Trade:</b>")
        for sym in take_trade:
            r = sonnet_results.get(sym, haiku_results.get(sym, {}))
            pattern = r.get("pattern", "")
            score = r.get("score", 0)
            lines.append(f"• {sym} — {pattern} | Score: {score}/10")

    if wait:
        lines.append("\n<b>Wait:</b>")
        for sym in wait:
            r = sonnet_results.get(sym, haiku_results.get(sym, {}))
            pattern = r.get("pattern", "")
            lines.append(f"• {sym} — {pattern}")

    return "\n".join(lines)


def send_morning_brief(intelligence_results: list[dict[str, Any]]) -> bool:
    """Format and send morning brief via Telegram."""
    text = format_morning_brief(intelligence_results)
    return send_message(text)


def send_evening_summary(
    haiku_results: dict[str, dict[str, Any]],
    sonnet_results: dict[str, dict[str, Any]],
    portfolio_pnl: float = 0.0,
) -> bool:
    """Format and send evening summary via Telegram."""
    text = format_evening_summary(haiku_results, sonnet_results, portfolio_pnl)
    return send_message(text)
