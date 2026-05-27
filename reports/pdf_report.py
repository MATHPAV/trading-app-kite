"""
PDF Report — generate professional scan reports using reportlab.

Includes only Take Trade and Wait stocks.
Sonnet summary shown first, then full details.
"""

import logging
from datetime import datetime
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

logger = logging.getLogger(__name__)

# Max summary length to prevent page overflow
_MAX_SUMMARY_LENGTH = 200


def _validate_results(haiku_results: Any, sonnet_results: Any) -> tuple[dict, dict]:
    """
    Validate and sanitise input data.

    Returns clean dicts — never crashes on bad input.
    """
    if not isinstance(haiku_results, dict):
        logger.warning("haiku_results is not a dict — using empty dict")
        haiku_results = {}

    if not isinstance(sonnet_results, dict):
        logger.warning("sonnet_results is not a dict — using empty dict")
        sonnet_results = {}

    # Ensure each value is a dict
    clean_haiku = {}
    for k, v in haiku_results.items():
        if isinstance(v, dict):
            clean_haiku[str(k)] = v
        else:
            logger.warning("Skipping invalid haiku entry for %s", k)

    clean_sonnet = {}
    for k, v in sonnet_results.items():
        if isinstance(v, dict):
            clean_sonnet[str(k)] = v
        else:
            logger.warning("Skipping invalid sonnet entry for %s", k)

    return clean_haiku, clean_sonnet


def _truncate(text: str, max_len: int = _MAX_SUMMARY_LENGTH) -> str:
    """Truncate text to max_len, adding ellipsis if needed."""
    if not text:
        return ""
    if len(text) <= max_len:
        return text
    return text[:max_len - 3] + "..."


def _estimate_cost(haiku_count: int, sonnet_count: int) -> float:
    """
    Estimate API cost in INR.

    Haiku: ~$0.0005/stock → ~₹0.04/stock
    Sonnet: ~$0.008/stock → ~₹0.67/stock
    """
    usd_cost = (haiku_count * 0.0005) + (sonnet_count * 0.008)
    inr_cost = usd_cost * 84  # approximate USD to INR
    return round(inr_cost, 2)


def generate_pdf(
    haiku_results: dict[str, dict[str, Any]],
    sonnet_results: dict[str, dict[str, Any]],
    output_path: str = "scan_report.pdf",
) -> bool:
    """
    Generate PDF report from scan results.

    Only includes Take Trade and Wait stocks.
    Sonnet summary shown first on each card.

    Args:
        haiku_results:  {symbol: {verdict, score, pattern, ...}}
        sonnet_results: {symbol: {entry, sl, t1, t2, summary, ...}}
        output_path:    Where to save the PDF

    Returns:
        True on success, False on failure.
    """
    # Issue 1: Validate input
    haiku_results, sonnet_results = _validate_results(haiku_results, sonnet_results)

    try:
        doc = SimpleDocTemplate(
            output_path,
            pagesize=letter,
            rightMargin=0.75 * inch,
            leftMargin=0.75 * inch,
            topMargin=0.5 * inch,
            bottomMargin=0.5 * inch,
        )

        story = []
        styles = getSampleStyleSheet()

        title_style = ParagraphStyle(
            "CustomTitle",
            parent=styles["Heading1"],
            fontSize=18,
            textColor=colors.HexColor("#1a1a2e"),
            spaceAfter=0.3 * inch,
            fontName="Helvetica-Bold",
        )

        heading2_style = ParagraphStyle(
            "CustomH2",
            parent=styles["Heading2"],
            fontSize=14,
            textColor=colors.HexColor("#2d3748"),
            spaceAfter=0.15 * inch,
            fontName="Helvetica-Bold",
        )

        body_style = ParagraphStyle(
            "CustomBody",
            parent=styles["Normal"],
            fontSize=9,
            leading=13,
            spaceAfter=6,
        )

        # Issue 6: Use datetime (not just date) for multiple scans/day
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        story.append(Paragraph(f"Trading Scan Report — {timestamp}", title_style))
        story.append(Spacer(1, 0.2 * inch))

        # Summary statistics
        total = len(haiku_results)
        take_trade = [s for s, r in haiku_results.items() if r.get("verdict") == "TAKE TRADE"]
        wait = [s for s, r in haiku_results.items() if r.get("verdict") == "WAIT"]
        skip_count = total - len(take_trade) - len(wait)

        # Issue 5: Cost tracking
        estimated_cost = _estimate_cost(total, len(sonnet_results))

        summary_text = (
            f"<b>Scan Summary</b><br/>"
            f"Total stocks scanned: {total}<br/>"
            f"Take Trade: {len(take_trade)}<br/>"
            f"Wait: {len(wait)}<br/>"
            f"Skip: {skip_count}<br/>"
            f"Estimated API cost: ₹{estimated_cost:.2f}"
        )
        story.append(Paragraph(summary_text, body_style))
        story.append(Spacer(1, 0.3 * inch))

        # TAKE TRADE section
        if take_trade:
            story.append(Paragraph("<b>TAKE TRADE STOCKS</b>", heading2_style))
            story.append(Spacer(1, 0.1 * inch))

            for symbol in take_trade:
                haiku = haiku_results.get(symbol, {})
                sonnet = sonnet_results.get(symbol, haiku)

                score = sonnet.get("score", haiku.get("score", 0))
                stock_text = f"<b>{symbol}</b> — Score: {score}/10<br/>"

                # Issue 3: Truncate long summaries
                summary = _truncate(str(sonnet.get("summary", "")))
                if summary:
                    stock_text += f"<i>{summary}</i><br/>"

                stock_text += f"Pattern: {sonnet.get('pattern', haiku.get('pattern', '—'))}<br/>"

                entry = sonnet.get("entry")
                sl = sonnet.get("sl")
                t1 = sonnet.get("t1")
                if entry and sl and t1:
                    stock_text += f"Entry: ₹{float(entry):.0f} | SL: ₹{float(sl):.0f} | T1: ₹{float(t1):.0f}"
                    t2 = sonnet.get("t2")
                    if t2:
                        stock_text += f" | T2: ₹{float(t2):.0f}"
                    stock_text += "<br/>"

                rr = sonnet.get("rr_ratio")
                if rr:
                    stock_text += f"R:R: {rr}<br/>"

                # Issue 2: Always show risk profile
                risk = sonnet.get("risk_profile", haiku.get("risk_profile", "Not assessed"))
                stock_text += f"Risk Profile: {risk}"

                story.append(Paragraph(stock_text, body_style))
                story.append(Spacer(1, 0.15 * inch))

        # WAIT section
        if wait:
            if take_trade:
                story.append(PageBreak())
            story.append(Paragraph("<b>WAIT STOCKS</b>", heading2_style))
            story.append(Spacer(1, 0.1 * inch))

            table_data = [["Symbol", "Pattern", "Score", "Risk Profile"]]
            for symbol in wait:
                haiku = haiku_results.get(symbol, {})
                sonnet = sonnet_results.get(symbol, haiku)
                pattern = sonnet.get("pattern", haiku.get("pattern", "—"))
                score = sonnet.get("score", haiku.get("score", 0))
                risk = sonnet.get("risk_profile", haiku.get("risk_profile", "—"))
                table_data.append([symbol, str(pattern), str(score), str(risk)])

            wait_table = Table(table_data, colWidths=[1.5 * inch, 2.5 * inch, 1 * inch, 1.5 * inch])
            wait_table.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e2e8f0")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#1a1a2e")),
                ("ALIGN", (0, 0), (-1, -1), "LEFT"),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("BOTTOMPADDING", (0, 0), (-1, 0), 10),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
            ]))
            story.append(wait_table)

        # Footer with cost and timestamp
        story.append(Spacer(1, 0.5 * inch))
        footer_text = (
            f"<i>Generated: {timestamp}<br/>"
            f"API Cost: ₹{estimated_cost:.2f}<br/>"
            f"Disclaimer: This is a software analysis tool, not financial advice. "
            f"All trading decisions are the responsibility of the trader.</i>"
        )
        story.append(Paragraph(footer_text, body_style))

        doc.build(story)
        logger.info("PDF report generated: %s", output_path)
        return True

    except Exception as exc:
        logger.error("PDF generation failed: %s", exc)
        return False
