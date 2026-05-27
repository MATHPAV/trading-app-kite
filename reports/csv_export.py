"""
CSV Export — export scan results to CSV format.

Includes all stocks with Sonnet values where available, Haiku estimates otherwise.
Columns include Risk Profile and API Cost.
"""

import csv
import logging
from io import StringIO
from typing import Any

logger = logging.getLogger(__name__)

# CSV column definitions — ensures consistent row length
_COLUMNS = [
    "Symbol",
    "Haiku Score",
    "Haiku Verdict",
    "Haiku Pattern",
    "Sonnet Score",
    "Sonnet Summary",
    "Entry",
    "SL",
    "T1",
    "T2",
    "R:R Ratio",
    "Risk Profile",
    "Sector",
    "Market Condition",
    "API Cost (USD)",
]


def _validate_results(haiku_results: Any, sonnet_results: Any) -> tuple[dict, dict]:
    """Validate and sanitise input data."""
    if not isinstance(haiku_results, dict):
        logger.warning("haiku_results is not a dict — using empty dict")
        haiku_results = {}

    if not isinstance(sonnet_results, dict):
        sonnet_results = {}

    # Ensure each value is a dict
    clean_haiku = {str(k): v for k, v in haiku_results.items() if isinstance(v, dict)}
    clean_sonnet = {str(k): v for k, v in sonnet_results.items() if isinstance(v, dict)}

    return clean_haiku, clean_sonnet


def _safe_get(d: dict, key: str, default: str = "") -> str:
    """Safely get a value from a dict, converting to string."""
    val = d.get(key, default)
    if val is None:
        return ""
    return str(val)


def export_to_csv(
    haiku_results: dict[str, dict[str, Any]],
    sonnet_results: dict[str, dict[str, Any]] = None,
    filter_verdict: str = None,
    min_score: float = 0,
    sort_by: str = "score",
) -> str:
    """
    Export scan results to CSV string.

    All stocks included by default — Sonnet values where available, Haiku estimates otherwise.

    Args:
        haiku_results:   {symbol: {verdict, score, pattern, ...}}
        sonnet_results:  {symbol: {entry, sl, t1, t2, risk_profile, ...}}
        filter_verdict:  Optional — "TAKE TRADE", "WAIT", or "SKIP" to filter
        min_score:       Optional — minimum haiku score to include (default 0)
        sort_by:         Sort column — "score" (desc), "symbol" (asc), or "verdict"

    Returns:
        CSV string with consistent column count per row.
    """
    # Issue 1: Validate input
    haiku_results, sonnet_results = _validate_results(haiku_results, sonnet_results or {})

    output = StringIO()
    writer = csv.writer(output)

    # Header — Issue 7: fixed column count
    writer.writerow(_COLUMNS)

    # Build rows
    rows = []
    for symbol in haiku_results.keys():
        haiku = haiku_results[symbol]
        sonnet = sonnet_results.get(symbol, {})

        # Issue 4: Filter by verdict
        verdict = haiku.get("verdict", "SKIP")
        if filter_verdict and verdict != filter_verdict:
            continue

        # Issue 4: Filter by min score
        score = float(haiku.get("score", 0) or 0)
        if score < min_score:
            continue

        # Issue 5: Estimate per-stock cost
        has_sonnet = symbol in sonnet_results
        stock_cost = 0.0005 + (0.008 if has_sonnet else 0)

        # Issue 2 & 7: Ensure all fields present with safe_get
        risk_profile = _safe_get(sonnet, "risk_profile") or _safe_get(haiku, "risk_profile") or ""

        row = [
            symbol,
            _safe_get(haiku, "score"),
            _safe_get(haiku, "verdict"),
            _safe_get(haiku, "pattern"),
            _safe_get(sonnet, "score"),
            _safe_get(sonnet, "summary"),
            _safe_get(sonnet, "entry"),
            _safe_get(sonnet, "sl"),
            _safe_get(sonnet, "t1"),
            _safe_get(sonnet, "t2"),
            _safe_get(sonnet, "rr_ratio"),
            risk_profile,
            _safe_get(sonnet, "sector"),
            _safe_get(sonnet, "market_condition"),
            f"{stock_cost:.4f}",
        ]

        # Issue 7: Ensure row length matches header
        assert len(row) == len(_COLUMNS), f"Row length mismatch: {len(row)} vs {len(_COLUMNS)}"
        rows.append((score, symbol, verdict, row))

    # Issue 4: Sort
    if sort_by == "score":
        rows.sort(key=lambda x: x[0], reverse=True)
    elif sort_by == "verdict":
        verdict_order = {"TAKE TRADE": 0, "WAIT": 1, "SKIP": 2}
        rows.sort(key=lambda x: (verdict_order.get(x[2], 3), -x[0]))
    else:  # default: symbol alphabetical
        rows.sort(key=lambda x: x[1])

    for _, _, _, row in rows:
        writer.writerow(row)

    return output.getvalue()


def save_csv(
    csv_data: str,
    output_path: str = "scan_results.csv",
) -> bool:
    """
    Save CSV string to file.

    Args:
        csv_data:    CSV string from export_to_csv()
        output_path: Where to save

    Returns:
        True on success, False on failure.
    """
    try:
        with open(output_path, "w", encoding="utf-8", newline="") as f:
            f.write(csv_data)
        logger.info("CSV saved: %s", output_path)
        return True
    except Exception as exc:
        logger.error("CSV save failed: %s", exc)
        return False
