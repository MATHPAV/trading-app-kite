"""
Post-Validator — validates Sonnet output against hard gates after it returns.

Catches:
- Direction contradiction: TAKE TRADE with OH signal on long track → override to SKIP
- WAIT zone validation: recomputes depth/R:R at worst edge of entry_zone
- Depth/R:R gate violations that Sonnet may have missed
- Logs all overrides for audit

This runs AFTER Sonnet returns, BEFORE results are stored/displayed.
"""

import logging
from typing import Any, Optional

from scanner.sl_calculator import compute_atr

logger = logging.getLogger(__name__)

# Hard gate constants
DEPTH_HARD_LIMIT = 6.0   # 6% hard gate for TAKE TRADE
RR_HARD_LIMIT = 2.0      # R:R minimum for TAKE TRADE
DEPTH_WAIT_LIMIT = 10.0  # 10% = WAIT zone max
TARGET_MIN_LIMIT = 2.5   # 2.5% target gain minimum gate


def validate_sonnet_result(
    symbol: str,
    sonnet_result: dict[str, Any],
    indicator_data: dict[str, Any],
) -> dict[str, Any]:
    """
    Post-validate a Sonnet result against hard gates.

    Rules:
    1. direction_contradiction + TAKE TRADE → override to SKIP
    2. WAIT zone worst-edge must pass depth ≤ 10% and R:R ≥ 2.0
    3. Target gain % < 2.5% → override TAKE TRADE / WAIT to SKIP
    4. TAKE TRADE with depth > 6% or R:R < 2.0 → log gate_violation

    Args:
        symbol: Stock symbol
        sonnet_result: The raw Sonnet output dict
        indicator_data: The indicator data dict with sl_* fields

    Returns:
        The sonnet_result dict, possibly with verdict overridden and
        gate_violation fields added.
    """
    if not sonnet_result:
        return sonnet_result

    result = sonnet_result.copy()
    verdict = result.get("verdict", "SKIP")
    violations = []

    # ─── Gate 1: Direction contradiction ───
    direction_contradiction = indicator_data.get("direction_contradiction", False)
    if direction_contradiction and verdict == "TAKE TRADE":
        result["verdict"] = "SKIP"
        result["gate_violation"] = "direction_contradiction"
        violations.append("direction_contradiction: OH signal on long track → SKIP")
        logger.warning(
            "%s: POST-VALIDATOR override TAKE TRADE → SKIP (direction contradiction)", symbol
        )

    # ─── Gate 2: Minimum Target Gain (2.5% Gate) ───
    if result.get("verdict") in ("TAKE TRADE", "WAIT"):
        entry = _extract_entry(result)
        t1 = _extract_t1(result)
        if entry > 0 and t1 and t1 > entry:
            target_pct = (t1 - entry) / entry * 100
            result["validated_target_pct"] = round(target_pct, 2)
            if target_pct < TARGET_MIN_LIMIT:
                old_v = result["verdict"]
                result["verdict"] = "SKIP"
                result["gate_violation_target"] = True
                violations.append(
                    f"target_violation: target gain ({target_pct:.2f}%) < {TARGET_MIN_LIMIT}% min threshold → SKIP"
                )
                logger.warning(
                    "%s: POST-VALIDATOR override %s → SKIP (target gain %.2f%% < %.1f%%)",
                    symbol, old_v, target_pct, TARGET_MIN_LIMIT
                )

    # Re-fetch verdict after potential Gate 2 override
    verdict = result.get("verdict", "SKIP")

    # ─── Gate 3: WAIT zone validation ───
    if verdict == "WAIT":
        entry_zone = result.get("entry_zone", result.get("trade_setup", {}).get("entry_zone"))

        if entry_zone and isinstance(entry_zone, (list, tuple)) and len(entry_zone) == 2:
            # Validate at WORST edge (highest entry in zone)
            worst_entry = max(float(entry_zone[0]), float(entry_zone[1]))
            sl = _extract_sl(result, indicator_data)

            if worst_entry > 0 and sl > 0 and worst_entry > sl:
                worst_depth = (worst_entry - sl) / worst_entry * 100
                # Get T1 for R:R
                t1 = _extract_t1(result)
                worst_rr = 0
                if t1 and t1 > worst_entry:
                    risk = worst_entry - sl
                    reward = t1 - worst_entry
                    worst_rr = reward / risk if risk > 0 else 0

                # Validate
                if worst_depth > DEPTH_WAIT_LIMIT:
                    result["verdict"] = "SKIP"
                    result["wait_zone_invalid"] = True
                    result["wait_zone_worst_depth"] = round(worst_depth, 2)
                    violations.append(
                        f"wait_zone_invalid: depth at worst edge ({worst_depth:.1f}%) > {DEPTH_WAIT_LIMIT}%"
                    )
                    logger.warning(
                        "%s: POST-VALIDATOR WAIT → SKIP (zone worst depth %.1f%%)", symbol, worst_depth
                    )
                elif worst_rr < RR_HARD_LIMIT and worst_rr > 0:
                    result["wait_zone_rr_warning"] = True
                    result["wait_zone_worst_rr"] = round(worst_rr, 2)
                    violations.append(
                        f"wait_zone_rr_warning: R:R at worst edge ({worst_rr:.2f}) < {RR_HARD_LIMIT}"
                    )

    # ─── Gate 4: TAKE TRADE depth/R:R verification ───
    if result.get("verdict") == "TAKE TRADE":
        sl = _extract_sl(result, indicator_data)
        entry = _extract_entry(result)
        t1 = _extract_t1(result)

        if entry > 0 and sl > 0 and entry > sl:
            actual_depth = (entry - sl) / entry * 100
            result["validated_depth_pct"] = round(actual_depth, 2)

            if actual_depth > DEPTH_HARD_LIMIT:
                result["gate_violation_depth"] = True
                violations.append(
                    f"depth_violation: {actual_depth:.1f}% > {DEPTH_HARD_LIMIT}% hard gate"
                )
                logger.info("%s: TAKE TRADE depth %.1f%% exceeds hard gate (logged, not overridden)", symbol, actual_depth)

        if entry > 0 and sl > 0 and t1 and t1 > entry and entry > sl:
            risk = entry - sl
            reward = t1 - entry
            actual_rr = reward / risk if risk > 0 else 0
            result["validated_rr"] = round(actual_rr, 2)

            if actual_rr < RR_HARD_LIMIT:
                result["gate_violation_rr"] = True
                violations.append(
                    f"rr_violation: {actual_rr:.2f} < {RR_HARD_LIMIT} hard gate"
                )
                logger.info("%s: TAKE TRADE R:R %.2f below hard gate (logged, not overridden)", symbol, actual_rr)

    # ─── Gate 5: PROMOTE SKIP/WATCH → TAKE TRADE when gates pass ───
    # Only promote if: structural T1 (not projected), no direction contradiction,
    # target gain ≥ 2.5%, and depth/R:R both pass hard gates
    if result.get("verdict") in ("SKIP", "WATCH") and not direction_contradiction:
        sl = _extract_sl(result, indicator_data)
        entry = _extract_entry(result)
        t1 = _extract_t1(result)

        # Only promote if T1 is structural (not projected 2R)
        t1_basis = indicator_data.get("sl_t1_basis", "")
        is_structural_t1 = t1_basis and "projected" not in t1_basis

        if entry > 0 and sl > 0 and entry > sl and t1 and t1 > entry and is_structural_t1:
            target_pct = (t1 - entry) / entry * 100
            actual_depth = (entry - sl) / entry * 100
            risk = entry - sl
            reward = t1 - entry
            actual_rr = reward / risk if risk > 0 else 0

            # Strict: depth ≤ 6% AND structural R:R ≥ 2.0 AND target gain ≥ 2.5% → promote
            if actual_depth <= DEPTH_HARD_LIMIT and actual_rr >= RR_HARD_LIMIT and target_pct >= TARGET_MIN_LIMIT:
                old_verdict = result["verdict"]
                result["verdict"] = "TAKE TRADE"
                result["promoted_from"] = old_verdict
                result["promotion_reason"] = f"structural T1, depth {actual_depth:.1f}% ≤ 6%, R:R {actual_rr:.1f} ≥ 2.0 AND target {target_pct:.1f}% ≥ 2.5%"
                violations.append(
                    f"PROMOTED {old_verdict} → TAKE TRADE (depth={actual_depth:.1f}%, R:R={actual_rr:.1f}, target={target_pct:.1f}%, structural T1)"
                )
                logger.info(
                    "%s: POST-VALIDATOR promoted %s → TAKE TRADE (depth=%.1f%%, R:R=%.1f, target=%.1f%%, structural)",
                    symbol, old_verdict, actual_depth, actual_rr, target_pct
                )

    # Record all violations
    if violations:
        result["post_validator_violations"] = violations

    return result


def _extract_sl(result: dict, indicator_data: dict) -> float:
    """Extract SL from Sonnet result or indicator_data."""
    # Try Sonnet's trade_setup first
    ts = result.get("trade_setup", {})
    sl = ts.get("sl", result.get("sl", 0))
    if sl:
        try:
            return float(sl)
        except (ValueError, TypeError):
            pass
    # Fallback to code-computed
    return float(indicator_data.get("sl_anchor", 0))


def _extract_entry(result: dict) -> float:
    """Extract entry from Sonnet result."""
    ts = result.get("trade_setup", {})
    entry = ts.get("entry", result.get("entry", 0))
    try:
        return float(entry) if entry else 0
    except (ValueError, TypeError):
        return 0


def _extract_t1(result: dict) -> Optional[float]:
    """Extract T1 from Sonnet result."""
    ts = result.get("trade_setup", {})
    t1 = ts.get("t1", result.get("t1"))
    try:
        return float(t1) if t1 else None
    except (ValueError, TypeError):
        return None
