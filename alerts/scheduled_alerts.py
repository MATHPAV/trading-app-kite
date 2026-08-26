"""
Scheduled Alerts — morning brief (9 AM) and evening summary (5:30 PM).
"""

import logging
from datetime import date
from typing import Any, Optional

from alerts.telegram_bot import send_message
from sector_map import get_sector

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

        lines.append(f"<b>{symbol}</b> [{get_sector(symbol)}] — {recommendation}")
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

    # Combine sonnet_results and scan_summary so Telegram matches ACT tab 1:1
    merged_results = dict(sonnet_results)
    for sym, r in haiku_results.items():
        if sym not in merged_results and isinstance(r, dict):
            v = str(r.get("verdict", "")).strip().upper()
            if v not in ("SKIP", "REJECT", "NONE"):
                merged_results[sym] = r

    take_trade = []
    wait = []

    for sym, r in merged_results.items():
        v = str(r.get("verdict", "")).strip().upper()
        if v in ("TAKE TRADE", "TAKE", "BUY", "STRONG BUY"):
            take_trade.append(sym)
        elif v in ("WATCH", "WAIT", "HOLD", "SONNET_REVIEW"):
            wait.append(sym)

    pnl_sign = "+" if portfolio_pnl >= 0 else ""
    lines = [
        f"📋 <b>EOD Summary — {date_str}</b>",
        f"Scan: {total} stocks screened | ✅ Take Trade: {len(take_trade)} | ⏳ Wait/Watch: {len(wait)}",
        f"Portfolio P&L: {pnl_sign}₹{portfolio_pnl:,.0f}",
    ]

    if not take_trade and not wait:
        lines.append("\nℹ️ <b>No stocks qualified today after Secondary AI Scanner analysis.</b>")
    else:
        if take_trade:
            lines.append("\n🎯 <b>Take Trade Setups:</b>")
            for sym in take_trade:
                r = merged_results[sym]
                score = r.get("score") or r.get("conviction") or r.get("code_score") or 0
                entry = r.get("entry") or r.get("trade_setup", {}).get("entry") or "—"
                sl = r.get("sl") or r.get("trade_setup", {}).get("sl") or "—"
                t1 = r.get("t1") or r.get("trade_setup", {}).get("t1") or "—"
                sector = get_sector(sym)
                thesis = str(r.get("thesis") or r.get("summary") or "").strip()

                lines.append(f"• <b>{sym}</b> [{sector}] — Score: {score}/10 | Entry: ₹{entry} | SL: ₹{sl} | T1: ₹{t1}")
                if thesis and thesis not in ("None", "NO THESIS", "—"):
                    # Format thesis neatly
                    clean_thesis = thesis.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                    lines.append(f"  💡 <i>{clean_thesis}</i>")
                lines.append("")

        if wait:
            lines.append("⏳ <b>Wait / Watch Setups:</b>")
            for sym in wait[:10]:  # Limit top 10 wait/watch
                r = merged_results[sym]
                pattern = r.get("pattern") or r.get("pattern_setup", {}).get("pattern", "")
                score = r.get("score") or r.get("conviction") or r.get("code_score") or 0
                sector = get_sector(sym)
                thesis = str(r.get("thesis") or r.get("summary") or "").strip()

                clean_pattern = pattern.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;") if pattern else ""
                pattern_str = f" — {clean_pattern}" if clean_pattern else ""
                lines.append(f"• <b>{sym}</b> [{sector}]{pattern_str} (Score: {score}/10)")
                if thesis and thesis not in ("None", "NO THESIS", "—"):
                    clean_thesis = thesis.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                    lines.append(f"  💡 <i>{clean_thesis}</i>")
                lines.append("")

    return "\n".join(lines).strip()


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
