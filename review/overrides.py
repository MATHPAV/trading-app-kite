"""
Position Review Overrides & GTT Audit Module (Step 3)

Performs daily position management checks on open trade positions in journal:
1. SL Breach Audit: Checks CMP against sl_current and 1.5x mandatory GTT backstop.
2. GTT Order Audit: Verifies GTT orders exist on Kite and match backstop price.

Runs deterministically (no LLM).
"""

import logging
from typing import Dict, Any, List, Optional
from journal.journal_db import get_open_trades

logger = logging.getLogger(__name__)

# Backstop multiplier: 1.5x planned risk
BACKSTOP_MULTIPLIER = 1.5

def compute_gtt_backstop(entry_price: float, sl_anchor: float) -> float:
    """
    Compute 1.5x planned risk mandatory GTT backstop price.
    """
    planned_risk = entry_price - sl_anchor
    if planned_risk <= 0:
        return sl_anchor
    return round(entry_price - (BACKSTOP_MULTIPLIER * planned_risk), 2)

def audit_open_position_sl(trade: Dict[str, Any], cmp: float) -> Dict[str, Any]:
    """
    Audit a single open position against CMP for SL breach and backstop breach.
    """
    entry = float(trade["entry_price"])
    sl_anchor = float(trade.get("sl_current") or trade["sl"])
    backstop_price = compute_gtt_backstop(entry, float(trade["sl"]))
    
    planned_risk = entry - float(trade["sl"])
    current_loss = (entry - cmp) * trade["quantity"]
    planned_loss = planned_risk * trade["quantity"]
    overshoot_ratio = (entry - cmp) / planned_risk if planned_risk > 0 else 1.0

    sl_breached = cmp <= sl_anchor
    backstop_breached = cmp <= backstop_price

    if backstop_breached:
        status_action = "EMERGENCY_EXIT_BACKSTOP"
    elif sl_breached:
        status_action = "ARMED_CASCADE_CHECK"
    else:
        status_action = "INTACT"

    return {
        "id": trade["id"],
        "symbol": trade["symbol"],
        "entry_price": entry,
        "sl_anchor": sl_anchor,
        "backstop_price": backstop_price,
        "cmp": cmp,
        "overshoot_ratio": round(overshoot_ratio, 2),
        "status_action": status_action,
        "sl_breached": sl_breached,
        "backstop_breached": backstop_breached,
    }

def audit_gtt_orders(open_trades: List[Dict[str, Any]], kite_gtt_orders: Optional[List[Dict[str, Any]]] = None) -> List[Dict[str, Any]]:
    """
    Audit open journal positions against Kite active GTT orders.
    
    GTT Statuses:
    - ACTIVE: Matching GTT order found on Kite at backstop_price
    - STALE_LEVEL: GTT order exists but level differs from computed backstop
    - MISSING: No active GTT order found on Kite (high risk)
    """
    gtt_audit_results = []
    
    # Map kite orders by symbol if provided
    gtt_by_symbol = {}
    if kite_gtt_orders:
        for order in kite_gtt_orders:
            sym = order.get("tradingsymbol") or order.get("symbol")
            if sym:
                gtt_by_symbol[sym] = order

    for trade in open_trades:
        symbol = trade["symbol"]
        entry = float(trade["entry_price"])
        sl = float(trade["sl"])
        target_gtt_price = compute_gtt_backstop(entry, sl)

        if not kite_gtt_orders:
            # Operational fallback when Kite GTT API not passed
            gtt_status = "UNKNOWN_NO_KITE_FEED"
        elif symbol in gtt_by_symbol:
            active_trigger = float(gtt_by_symbol[symbol].get("trigger_values", [0])[0])
            if abs(active_trigger - target_gtt_price) <= 0.5:
                gtt_status = "ACTIVE"
            else:
                gtt_status = "STALE_LEVEL"
        else:
            gtt_status = "MISSING"

        gtt_audit_results.append({
            "id": trade["id"],
            "symbol": symbol,
            "required_gtt_backstop": target_gtt_price,
            "gtt_status": gtt_status,
        })

    return gtt_audit_results
