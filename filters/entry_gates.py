"""
Pre-AI Filter Layer & Entry Gates (SL_ENTRY_FRAMEWORK v2.4 + Batch 1)

Runs deterministically in Python/pandas BEFORE any LLM call (zero token waste, zero hallucination).
Executes cheapest checks first and short-circuits on the first failure.
Logs all rejections to SQLite `filter_rejections` table with `scan_run_id`.
"""

import logging
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Tuple, Union

import config
from journal.journal_db import log_filter_rejection
from sector_map import get_sector

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Gate Result Data Classes
# ---------------------------------------------------------------------------

@dataclass
class GatePass:
    passed: bool = True
    reason: str = "PASSED"
    depth: Optional[float] = None
    expectancy: Optional[float] = None
    expectancy_bar: Optional[float] = None
    t1_source: Optional[str] = None
    quantity: Optional[int] = None
    actual_risk: Optional[float] = None
    size_multiplier: float = 1.0
    flag: Optional[str] = None
    extra: Optional[Dict[str, Any]] = None


@dataclass
class GateReject:
    passed: bool = False
    rule: str = "REJECTED"
    trigger_value: Optional[float] = None
    threshold: Optional[float] = None
    reason: str = ""
    extra: Optional[Dict[str, Any]] = None


GateResult = Union[GatePass, GateReject]


# ---------------------------------------------------------------------------
# Slippage & Liquidity Tier Helper
# ---------------------------------------------------------------------------

_TIER_SLIPPAGE = {
    "LIQUID": config.SLIPPAGE_PCT_LIQUID,  # 0.05%
    "MID": config.SLIPPAGE_PCT_MID,        # 0.20%
    "SMALL": config.SLIPPAGE_PCT_SMALL,    # 0.40%
}

_TIER_RANK = {"LIQUID": 1, "MID": 2, "SMALL": 3}


def resolve_liquidity_tier(
    symbol: str,
    turnover_cr: Optional[float] = None,
    index_name: Optional[str] = None,
) -> str:
    """
    Resolve liquidity tier conservatively taking the higher slippage rank.
    """
    # 1. Tier from index membership
    idx_upper = (index_name or "").upper()
    if "NIFTY 50" in idx_upper or "NIFTY 100" in idx_upper or "LARGECAP" in idx_upper:
        tier_index = "LIQUID"
    elif "MIDCAP" in idx_upper:
        tier_index = "MID"
    elif "SMALLCAP" in idx_upper or "MICROCAP" in idx_upper:
        tier_index = "SMALL"
    else:
        tier_index = "MID"  # Default mid tier if unknown

    # 2. Tier from average daily turnover (if provided)
    if turnover_cr is not None:
        if turnover_cr >= 50.0:
            tier_turnover = "LIQUID"
        elif turnover_cr >= 10.0:
            tier_turnover = "MID"
        else:
            tier_turnover = "SMALL"
    else:
        tier_turnover = tier_index

    # Take the conservative tier (higher rank = higher slippage cost)
    return max(tier_index, tier_turnover, key=lambda t: _TIER_RANK.get(t, 2))


def get_slippage_pct(
    symbol: str,
    live_quote: Optional[Dict[str, Any]] = None,
    turnover_cr: Optional[float] = None,
    index_name: Optional[str] = None,
) -> Tuple[float, str]:
    """
    Estimate round-trip slippage.
    Primary: Observable Bid-Ask spread from live quote.
    Secondary / Fallback: Conservative Liquidity Tier table.
    """
    if live_quote:
        ask = float(live_quote.get("ask") or live_quote.get("sell_price") or 0.0)
        bid = float(live_quote.get("bid") or live_quote.get("buy_price") or 0.0)
        ltp = float(live_quote.get("ltp") or live_quote.get("last_price") or 0.0)

        if ask > bid > 0 and ltp > 0:
            spread_pct = (ask - bid) / ltp * 100.0
            # Observable spread round-trip (half spread each way)
            if 0.01 <= spread_pct <= 2.0:
                return round(spread_pct, 4), "OBSERVED_SPREAD"

    tier = resolve_liquidity_tier(symbol, turnover_cr, index_name)
    return _TIER_SLIPPAGE.get(tier, config.SLIPPAGE_PCT_MID), f"TIER_{tier}"


# ---------------------------------------------------------------------------
# Individual Pre-LLM Gates
# ---------------------------------------------------------------------------

def concurrency_gate(open_positions_count: int) -> GateResult:
    """Check portfolio concurrency cap."""
    if open_positions_count >= config.MAX_CONCURRENT_POSITIONS:
        return GateReject(
            rule="CONCURRENCY_CAP",
            trigger_value=float(open_positions_count),
            threshold=float(config.MAX_CONCURRENT_POSITIONS),
            reason=f"Open positions ({open_positions_count}) >= cap ({config.MAX_CONCURRENT_POSITIONS})",
        )
    return GatePass()


def drawdown_gate(drawdown_pct: float, market_regime: str = "BULLISH") -> GateResult:
    """Check peak / monthly portfolio drawdown halt."""
    regime = (market_regime or "").upper()
    if drawdown_pct <= config.DRAWDOWN_HALT_PCT:
        if regime != "BEARISH":
            return GateReject(
                rule="DRAWDOWN_HALT",
                trigger_value=drawdown_pct,
                threshold=config.DRAWDOWN_HALT_PCT,
                reason=f"Drawdown ({drawdown_pct:.2f}%) <= halt threshold ({config.DRAWDOWN_HALT_PCT:.2f}%) in non-bearish regime",
            )
        # Bearish regime: allows entries but halves position size
        return GatePass(size_multiplier=0.5, flag="DRAWDOWN_BEARISH_HALF_SIZE")
    elif drawdown_pct <= config.DRAWDOWN_WARN_PCT:
        return GatePass(size_multiplier=0.5, flag="DRAWDOWN_WARN_HALF_SIZE")
    return GatePass()


def depth_gate(entry: float, sl_anchor: float) -> GateResult:
    """
    Evaluate stop-loss depth band (Rule 2).
    - < 3.0%: REJECT (Whipsaw noise zone)
    - 6.0% - 10.0%: PREFERRED (Standard Expectancy bar >= 2.0%)
    - 3.0% - 6.0%: ALLOWED (Raised Expectancy bar >= 3.0%)
    - > 10.0%: REJECT (Excessive risk)
    """
    if entry <= 0 or sl_anchor <= 0 or sl_anchor >= entry:
        return GateReject(
            rule="INVALID_SL_GEOMETRY",
            trigger_value=sl_anchor,
            threshold=entry,
            reason=f"SL Anchor ({sl_anchor}) >= Entry ({entry}) or non-positive",
        )

    depth_pct = (entry - sl_anchor) / entry * 100.0

    if depth_pct < config.SLIPPAGE_PCT_LIQUID or depth_pct < config.SL_DEPTH_HARD_MIN_PCT:
        return GateReject(
            rule="DEPTH_TOO_TIGHT",
            trigger_value=round(depth_pct, 2),
            threshold=config.SL_DEPTH_HARD_MIN_PCT,
            reason=f"Stop depth ({depth_pct:.2f}%) < {config.SL_DEPTH_HARD_MIN_PCT}% min threshold (whipsaw zone)",
        )

    if depth_pct > config.SL_DEPTH_HARD_MAX_PCT:
        return GateReject(
            rule="DEPTH_TOO_WIDE",
            trigger_value=round(depth_pct, 2),
            threshold=config.SL_DEPTH_HARD_MAX_PCT,
            reason=f"Stop depth ({depth_pct:.2f}%) > {config.SL_DEPTH_HARD_MAX_PCT}% max threshold (structure not clean)",
        )

    # 6-10% Preferred Band vs 3-6% Allowed Band
    if config.SL_DEPTH_PREFERRED_MIN_PCT <= depth_pct <= config.SL_DEPTH_PREFERRED_MAX_PCT:
        return GatePass(depth=depth_pct, expectancy_bar=config.EXPECTANCY_MIN_PCT)

    # 3-6% Allowed Band -> Raised Expectancy Bar
    return GatePass(depth=depth_pct, expectancy_bar=config.EXPECTANCY_MIN_PCT_RAISED)


def earnings_gate(
    symbol: str,
    days_to_results: Optional[int] = None,
    results_date_status: str = "KNOWN",
) -> GateResult:
    """
    Evaluate 15-session earnings blackout (Stateless Rule 9).
    """
    if results_date_status == "KNOWN" and days_to_results is not None:
        if days_to_results <= config.EARNINGS_BLACKOUT_SESSIONS:
            return GateReject(
                rule="EARNINGS_BLACKOUT",
                trigger_value=float(days_to_results),
                threshold=float(config.EARNINGS_BLACKOUT_SESSIONS),
                reason=f"Earnings in {days_to_results} sessions <= {config.EARNINGS_BLACKOUT_SESSIONS} blackout window",
            )
        return GatePass()

    if results_date_status == "UNKNOWN":
        # Degraded path: half size multiplier
        return GatePass(size_multiplier=0.5, flag="EARNINGS_DATE_UNKNOWN")

    return GatePass()


def expectancy_gate(
    entry: float,
    sl_anchor: float,
    t1: Optional[float],
    t1_source: str,
    expectancy_bar: float,
    symbol: str,
    live_quote: Optional[Dict[str, Any]] = None,
    turnover_cr: Optional[float] = None,
    index_name: Optional[str] = None,
    trailing_wr: Optional[float] = None,
    market_regime: str = "BULLISH",
) -> GateResult:
    """
    Calculate Mathematical Expectancy (Rule 4 — Replaces R:R >= 2.0).
    Expectancy = (WR * Target%) - ((1 - WR) * Stop%) - Cost%
    """
    if entry <= 0 or sl_anchor <= 0 or not t1 or t1 <= entry:
        return GateReject(
            rule="INVALID_TARGET_GEOMETRY",
            trigger_value=t1 or 0.0,
            threshold=entry,
            reason=f"Target T1 ({t1}) <= Entry ({entry}) or missing",
        )

    stop_pct = (entry - sl_anchor) / entry * 100.0
    target_pct = (t1 - entry) / entry * 100.0

    # Target floor check: must be >= 5.0%
    if target_pct < config.TARGET_ZONE_MIN_PCT:
        return GateReject(
            rule="TARGET_BELOW_FLOOR",
            trigger_value=round(target_pct, 2),
            threshold=config.TARGET_ZONE_MIN_PCT,
            reason=f"Target gain ({target_pct:.2f}%) < {config.TARGET_ZONE_MIN_PCT}% minimum floor",
        )

    # Win-rate resolution (Regime-Aware Lower Confidence Bound)
    regime = (market_regime or "").upper()
    if trailing_wr is not None and trailing_wr > 0:
        wr = trailing_wr
    else:
        wr = config.WIN_RATE_FALLBACK
        if regime == "BEARISH":
            wr -= config.WIN_RATE_BEARISH_PENALTY

    # Cost resolution (Observable Spread or Conservative Tier)
    slippage_pct, slip_src = get_slippage_pct(symbol, live_quote, turnover_cr, index_name)
    total_cost_pct = config.REGULATORY_COST_PCT + slippage_pct

    # Adjust expectancy bar if target source is projected (MEASURED_MOVE or ATR_CHANNEL)
    source_type = (t1_source or "STRUCTURAL").upper()
    effective_bar = expectancy_bar
    if source_type in ("MEASURED_MOVE", "ATR_CHANNEL", "ATH_PROJECTION"):
        effective_bar = max(effective_bar, config.EXPECTANCY_MIN_PCT_RAISED)

    # Net Mathematical Expectancy
    expectancy = (wr * target_pct) - ((1.0 - wr) * stop_pct) - total_cost_pct

    if expectancy < effective_bar:
        return GateReject(
            rule="EXPECTANCY_BELOW_BAR",
            trigger_value=round(expectancy, 2),
            threshold=round(effective_bar, 2),
            reason=f"Expectancy ({expectancy:.2f}%) < required bar ({effective_bar:.2f}%) [WR={wr:.3f}, T1={target_pct:.1f}%, SL={stop_pct:.1f}%, Cost={total_cost_pct:.2f}% ({slip_src})]",
            extra={"expectancy": expectancy, "effective_bar": effective_bar, "t1_source": source_type},
        )

    return GatePass(
        expectancy=round(expectancy, 2),
        expectancy_bar=round(effective_bar, 2),
        t1_source=source_type,
        extra={"win_rate_used": wr, "cost_pct": total_cost_pct, "slippage_source": slip_src},
    )


def sizing_gate(
    entry: float,
    sl_anchor: float,
    risk_budget: float = config.RISK_BUDGET_INR,
    max_position_value: float = config.MAX_POSITION_VALUE_INR,
    size_multiplier: float = 1.0,
) -> GateResult:
    """
    Calculate position size & check integer rounding risk deviation (Rule 5).
    """
    if entry <= 0 or sl_anchor <= 0 or sl_anchor >= entry:
        return GateReject(rule="INVALID_SIZING_PRICES", reason="Invalid entry or SL prices")

    effective_budget = risk_budget * size_multiplier
    risk_per_share = entry - sl_anchor

    raw_quantity = effective_budget / risk_per_share
    quantity = int(raw_quantity)

    # Cap by max position value
    max_shares_by_value = int(max_position_value / entry)
    quantity = min(quantity, max_shares_by_value)

    if quantity < 1:
        return GateReject(
            rule="RISK_BUDGET_EXCEEDED_FOR_SINGLE_SHARE",
            trigger_value=risk_per_share,
            threshold=effective_budget,
            reason=f"Single share risk (₹{risk_per_share:.2f}) > allocated risk budget (₹{effective_budget:.2f})",
        )

    actual_risk = quantity * risk_per_share
    min_acceptable_risk = effective_budget * (1.0 - config.MAX_ROUNDING_DEVIATION_PCT / 100.0)

    if actual_risk < min_acceptable_risk and quantity < 5:
        return GateReject(
            rule="ROUNDING_DEVIATION_EXCEEDS_15PCT",
            trigger_value=round(actual_risk, 2),
            threshold=round(min_acceptable_risk, 2),
            reason=f"Actual risk (₹{actual_risk:.2f}) is < 85% of budget (₹{effective_budget:.2f}) due to floor() rounding on qty={quantity}",
        )

    return GatePass(
        quantity=quantity,
        actual_risk=round(actual_risk, 2),
        extra={"nominal_budget": effective_budget, "position_value": round(quantity * entry, 2)},
    )


# ---------------------------------------------------------------------------
# Master Pre-LLM Pipeline Runner
# ---------------------------------------------------------------------------

def run_pre_llm_filter_pipeline(
    candidate: Dict[str, Any],
    scan_run_id: Optional[str] = None,
    scan_date: Optional[str] = None,
    open_positions_count: int = 0,
    portfolio_drawdown_pct: float = 0.0,
    market_regime: str = "BULLISH",
    trailing_wr: Optional[float] = None,
) -> Tuple[bool, Optional[GatePass], Optional[GateReject]]:
    """
    Execute full pre-LLM filter pipeline in strict order.
    Returns: (passed: bool, pass_payload: Optional[GatePass], reject_payload: Optional[GateReject])
    """
    today_str = scan_date or date.today().isoformat()
    run_id = scan_run_id or f"{today_str}T09:15"
    sym = candidate.get("symbol", "UNKNOWN")

    entry = float(candidate.get("entry") or candidate.get("close") or candidate.get("cmp") or 0.0)
    sl_anchor = float(candidate.get("sl_anchor") or candidate.get("sl") or 0.0)
    t1 = float(candidate.get("t1") or 0.0) if candidate.get("t1") else None
    t1_source = candidate.get("t1_source", "STRUCTURAL")

    # 1. Concurrency Gate
    g1 = concurrency_gate(open_positions_count)
    if not g1.passed:
        log_filter_rejection(today_str, sym, g1.rule, g1.trigger_value, g1.threshold, run_id, "PRE_LLM_GATE")
        return False, None, g1

    # 2. Drawdown Gate
    g2 = drawdown_gate(portfolio_drawdown_pct, market_regime)
    if not g2.passed:
        log_filter_rejection(today_str, sym, g2.rule, g2.trigger_value, g2.threshold, run_id, "PRE_LLM_GATE")
        return False, None, g2

    # 3. Depth Gate
    g3 = depth_gate(entry, sl_anchor)
    if not g3.passed:
        log_filter_rejection(today_str, sym, g3.rule, g3.trigger_value, g3.threshold, run_id, "PRE_LLM_GATE")
        return False, None, g3

    # 4. Earnings Gate
    days_results = candidate.get("days_to_results")
    res_status = candidate.get("results_date_status", "KNOWN" if days_results is not None else "UNKNOWN")
    g4 = earnings_gate(sym, days_results, res_status)
    if not g4.passed:
        log_filter_rejection(today_str, sym, g4.rule, g4.trigger_value, g4.threshold, run_id, "PRE_LLM_GATE")
        return False, None, g4

    # 5. Expectancy Gate
    live_quote = candidate.get("live_quote")
    turnover_cr = candidate.get("turnover_cr")
    index_name = candidate.get("index_name")
    g5 = expectancy_gate(
        entry=entry,
        sl_anchor=sl_anchor,
        t1=t1,
        t1_source=t1_source,
        expectancy_bar=g3.expectancy_bar,
        symbol=sym,
        live_quote=live_quote,
        turnover_cr=turnover_cr,
        index_name=index_name,
        trailing_wr=trailing_wr,
        market_regime=market_regime,
    )
    if not g5.passed:
        log_filter_rejection(today_str, sym, g5.rule, g5.trigger_value, g5.threshold, run_id, "PRE_LLM_GATE")
        return False, None, g5

    # 6. Sizing Gate
    size_mult = min(g2.size_multiplier, g4.size_multiplier)
    g6 = sizing_gate(entry, sl_anchor, size_multiplier=size_mult)
    if not g6.passed:
        log_filter_rejection(today_str, sym, g6.rule, g6.trigger_value, g6.threshold, run_id, "PRE_LLM_GATE")
        return False, None, g6

    # Consolidated Success Payload
    success_pass = GatePass(
        depth=g3.depth,
        expectancy=g5.expectancy,
        expectancy_bar=g5.expectancy_bar,
        t1_source=g5.t1_source,
        quantity=g6.quantity,
        actual_risk=g6.actual_risk,
        size_multiplier=size_mult,
        flag=g2.flag or g4.flag,
        extra={"sizing": g6.extra, "expectancy_details": g5.extra},
    )
    return True, success_pass, None


# ---------------------------------------------------------------------------
# Dynamic Next-Day Market Open Revalidation (Task 3)
# ---------------------------------------------------------------------------

def revalidate_at_open(
    candidate: Dict[str, Any],
    open_price: float,
    market_regime: str = "BULLISH",
    trailing_wr: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Dynamically recompute expectancy and depth at actual 9:15 AM market open price.
    Returns: Dict with action 'PROCEED', 'WAIT_FOR_PULLBACK', or 'REJECT'.
    """
    sl = float(candidate.get("sl") or candidate.get("sl_anchor") or 0.0)
    t1 = float(candidate.get("t1") or 0.0)
    planned_entry = float(candidate.get("entry") or candidate.get("close") or open_price)
    sym = candidate.get("symbol", "UNKNOWN")

    if open_price <= 0 or sl <= 0 or sl >= open_price:
        return {"action": "REJECT", "rule": "INVALID_OPEN_PRICES", "reason": "Invalid open price or SL"}

    stop_pct = (open_price - sl) / open_price * 100.0
    target_pct = (t1 - open_price) / open_price * 100.0 if t1 > open_price else 0.0

    # 1. Did the gap widen stop past 10% ceiling?
    if stop_pct > config.SL_DEPTH_HARD_MAX_PCT:
        return {
            "action": "REJECT",
            "rule": "GAP_WIDENED_STOP",
            "stop_pct": round(stop_pct, 2),
            "reason": f"Open at ₹{open_price:.2f} widened stop to {stop_pct:.2f}% > {config.SL_DEPTH_HARD_MAX_PCT}% ceiling",
        }

    # 2. Check revised mathematical expectancy
    regime = (market_regime or "").upper()
    wr = trailing_wr if (trailing_wr is not None and trailing_wr > 0) else config.WIN_RATE_FALLBACK
    if regime == "BEARISH":
        wr -= config.WIN_RATE_BEARISH_PENALTY

    slippage_pct, _ = get_slippage_pct(sym, turnover_cr=candidate.get("turnover_cr"), index_name=candidate.get("index_name"))
    total_cost_pct = config.REGULATORY_COST_PCT + slippage_pct
    exp = (wr * target_pct) - ((1.0 - wr) * stop_pct) - total_cost_pct

    expectancy_bar = float(candidate.get("expectancy_bar") or config.EXPECTANCY_MIN_PCT)

    if exp < expectancy_bar:
        # Expectancy dropped below bar -> wait for pullback to original planned entry zone
        pullback_high = planned_entry * 1.005
        return {
            "action": "WAIT_FOR_PULLBACK",
            "rule": "GAP_REDUCED_EXPECTANCY",
            "revised_expectancy": round(exp, 2),
            "required_bar": expectancy_bar,
            "entry_zone": [round(planned_entry, 2), round(pullback_high, 2)],
            "reason": f"Open at ₹{open_price:.2f} reduced expectancy to {exp:.2f}% < {expectancy_bar:.2f}% bar. Wait for pullback to entry zone.",
        }

    # 3. Passed -> proceed with revised quantity sizing
    revised_sizing = sizing_gate(open_price, sl, size_multiplier=candidate.get("size_multiplier", 1.0))
    if not revised_sizing.passed:
        return {
            "action": "REJECT",
            "rule": revised_sizing.rule,
            "reason": revised_sizing.reason,
        }

    return {
        "action": "PROCEED",
        "entry": open_price,
        "sl": sl,
        "t1": t1,
        "revised_qty": revised_sizing.quantity,
        "revised_actual_risk": revised_sizing.actual_risk,
        "revised_expectancy": round(exp, 2),
        "reason": f"Open price ₹{open_price:.2f} validated with positive expectancy {exp:.2f}%",
    }
