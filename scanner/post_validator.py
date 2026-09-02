"""
Post-Validator — verifies LLM responses against hard gates and structural contracts.

Supports:
- validate_sonnet_analysis: Analysis-Only validator per Redesign Spec v1.1 + Batch 3
- validate_sonnet_result: Legacy compatibility validator for historical tests
"""

import logging
from typing import Any, Dict, Optional, Tuple

import config

logger = logging.getLogger(__name__)

# Hard gate constants (Resolved from config.py)
DEPTH_HARD_MIN_PCT = config.SL_DEPTH_HARD_MIN_PCT           # 3.0%
DEPTH_PREFERRED_MAX_PCT = config.SL_DEPTH_PREFERRED_MAX_PCT # 10.0%
DEPTH_HARD_MAX_PCT = config.SL_DEPTH_HARD_MAX_PCT           # 10.0%
TARGET_MIN_LIMIT = config.TARGET_ZONE_MIN_PCT               # 5.0% target floor
EXPECTANCY_STANDARD_BAR = config.EXPECTANCY_MIN_PCT         # 2.0%
EXPECTANCY_RAISED_BAR = config.EXPECTANCY_MIN_PCT_RAISED     # 3.0%

EPSILON = 0.5  # Tolerance for floating point rounding differences in JSON output

VALID_ENUMS = {
    "resistance_quality": {"STRONG", "MODERATE", "WEAK", "BLUE_SKY_NO_RESISTANCE"},
    "volume_signature": {"CONFIRMS", "NEUTRAL", "CONTRADICTS"},
    "timeframe_agreement": {"ALIGNED", "CONFLICTED"},
    "chase_risk_assessment": {"NORMAL_BREAKOUT", "EXTENDED_NO_BASE"},
}


def sanitize_sonnet_enums(response: Dict[str, Any]) -> Dict[str, Any]:
    """
    Sanitize and normalize enum fields in Sonnet response to prevent schema rejections due to LLM synonyms.
    """
    if not isinstance(response, dict):
        return response
    res = response.copy()

    # resistance_quality
    rq = str(res.get("resistance_quality", "")).strip().upper()
    if rq in ("VERY_STRONG", "HIGH", "MAJOR"):
        res["resistance_quality"] = "STRONG"
    elif rq in ("MEDIUM", "NORMAL"):
        res["resistance_quality"] = "MODERATE"
    elif rq in ("LOW", "MINOR"):
        res["resistance_quality"] = "WEAK"
    elif rq in ("NONE", "CLEAR", "BLUE_SKY", "ATH", "NO_RESISTANCE"):
        res["resistance_quality"] = "BLUE_SKY_NO_RESISTANCE"
    elif rq not in VALID_ENUMS["resistance_quality"]:
        res["resistance_quality"] = "MODERATE"

    # volume_signature
    vs = str(res.get("volume_signature", "")).strip().upper()
    if vs in ("HIGH", "EXPANDING", "ACCUMULATION", "BULLISH", "HIGH_VOLUME", "CONFIRM", "CONFIRMED"):
        res["volume_signature"] = "CONFIRMS"
    elif vs in ("LOW", "DRY", "AVERAGE", "NORMAL"):
        res["volume_signature"] = "NEUTRAL"
    elif vs in ("BEARISH", "DISTRIBUTION", "HIGH_ON_DOWN", "CONTRADICT"):
        res["volume_signature"] = "CONTRADICTS"
    elif vs not in VALID_ENUMS["volume_signature"]:
        res["volume_signature"] = "CONFIRMS"

    # timeframe_agreement
    ta = str(res.get("timeframe_agreement", "")).strip().upper()
    if ta in ("BULLISH", "STRONG", "MATCH", "OK", "YES", "ALIGN", "ALIGNED"):
        res["timeframe_agreement"] = "ALIGNED"
    elif ta in ("BEARISH", "DIVERGENT", "MISMATCH", "NO", "CONFLICT"):
        res["timeframe_agreement"] = "CONFLICTED"
    elif ta not in VALID_ENUMS["timeframe_agreement"]:
        res["timeframe_agreement"] = "ALIGNED"

    # chase_risk_assessment
    cra = str(res.get("chase_risk_assessment", "")).strip().upper()
    if cra in ("SAFE", "LOW", "GOOD_ENTRY", "IN_ZONE", "NORMAL"):
        res["chase_risk_assessment"] = "NORMAL_BREAKOUT"
    elif cra in ("HIGH", "EXTENDED", "CHASE", "OVEREXTENDED", "EXTENDED_BASE"):
        res["chase_risk_assessment"] = "EXTENDED_NO_BASE"
    elif cra not in VALID_ENUMS["chase_risk_assessment"]:
        res["chase_risk_assessment"] = "NORMAL_BREAKOUT"

    return res


# ---------------------------------------------------------------------------
# Analysis-Only Post-Parse Validator (Redesign Spec v1.1 + Batch 3 §3.5)
# ---------------------------------------------------------------------------

def validate_sonnet_analysis(
    response: Dict[str, Any],
    payload: Dict[str, Any],
) -> Tuple[bool, Optional[str], Optional[str]]:
    """
    Validate Sonnet Analysis-Only response per Redesign Spec v1.1.
    
    Returns:
        (is_valid: bool, reject_rule: Optional[str], reject_detail: Optional[str])
    """
    if not response or not isinstance(response, dict):
        return False, "EMPTY_RESPONSE", "Response is empty or not a dict"

    # 1. Structural disqualifiers must be self-consistent (bidirectional check)
    dir_contradiction = bool(response.get("direction_contradiction") is True)
    vol_contradicts = str(response.get("volume_signature", "")).strip().upper() == "CONTRADICTS"
    qual_pass = response.get("qualitative_pass")

    if dir_contradiction and qual_pass is not False:
        return False, "CONTRADICTION_MUST_FAIL_QUALITATIVE", "direction_contradiction is true but qualitative_pass is not false"

    if vol_contradicts and qual_pass is not False:
        return False, "DISTRIBUTION_MUST_FAIL_QUALITATIVE", "volume_signature is CONTRADICTS but qualitative_pass is not false"

    if qual_pass is False and not dir_contradiction and not vol_contradicts:
        return False, "FAIL_WITHOUT_STRUCTURAL_DISQUALIFIER", "qualitative_pass is false but no structural reason provided"

    # 2. No proposed alternative SL (Batch 3 §3.5)
    if response.get("proposed_sl") is not None:
        return False, "SONNET_PROPOSED_ALTERNATIVE_SL", "Sonnet proposed alternative SL level"

    # 3. SL placement assessment validity
    sl_placement = response.get("sl_placement")
    if sl_placement and isinstance(sl_placement, dict):
        assessment = str(sl_placement.get("assessment", "")).strip().upper()
        if assessment not in ("SOUND", "QUESTIONABLE", "POOR"):
            return False, "INVALID_PLACEMENT_ASSESSMENT", f"Invalid placement assessment '{assessment}'"

    # 4. No altered input figures - epsilon tolerance
    for f in ["entry", "sl_anchor", "t1", "t2", "depth_pct", "expectancy_pct"]:
        if response.get(f) is not None and payload.get(f) is not None:
            try:
                if abs(float(response[f]) - float(payload[f])) > EPSILON:
                    return False, "SONNET_ALTERED_INPUT_FIGURE", f"Altered field {f}: {response[f]} vs {payload[f]}"
            except (ValueError, TypeError):
                return False, "INVALID_NUMERIC_FIELD", f"Field {f} is non-numeric"

    # 5. Enum validation
    for key, valid_vals in VALID_ENUMS.items():
        if key in response:
            val = str(response.get(key, "")).strip().upper()
            if val not in valid_vals:
                return False, f"INVALID_ENUM_{key.upper()}", f"Value '{val}' not in {valid_vals}"

    # 6. Conviction range check (1 to 10)
    try:
        conviction = int(response.get("conviction", 0))
        if not (1 <= conviction <= 10):
            return False, "CONVICTION_OUT_OF_RANGE", f"Conviction {conviction} not in 1..10"
    except (ValueError, TypeError):
        return False, "INVALID_CONVICTION_TYPE", "Conviction is not an integer"

    return True, None, None


# ---------------------------------------------------------------------------
# Legacy Compatibility Validator (for older test fixtures)
# ---------------------------------------------------------------------------

def validate_sonnet_result(
    symbol: str,
    sonnet_result: dict[str, Any],
    indicator_data: dict[str, Any],
) -> dict[str, Any]:
    """
    Legacy post-validator for backward compatibility.
    """
    if not sonnet_result:
        return sonnet_result

    result = sonnet_result.copy()
    verdict = str(result.get("verdict", "SKIP")).strip().upper()
    violations = []

    # Gate 1: Direction contradiction
    direction_contradiction = indicator_data.get("direction_contradiction", False)
    if direction_contradiction and verdict in ("TAKE TRADE", "TAKE", "BUY", "STRONG BUY", "WATCH", "WAIT"):
        result["verdict"] = "SKIP"
        result["gate_violation"] = "direction_contradiction"
        violations.append("direction_contradiction: Bearish institutional candle on long thesis -> SKIP")

    # Gate 2: Minimum Target Gain
    verdict = str(result.get("verdict", "SKIP")).strip().upper()
    if verdict in ("TAKE TRADE", "TAKE", "BUY", "STRONG BUY", "WAIT", "WATCH"):
        entry = _extract_entry(result)
        t1 = _extract_t1(result)
        if entry > 0 and t1 and t1 > entry:
            target_pct = (t1 - entry) / entry * 100
            result["validated_target_pct"] = round(target_pct, 2)
            if target_pct < TARGET_MIN_LIMIT:
                result["verdict"] = "SKIP"
                result["gate_violation_target"] = True
                violations.append(f"target_violation: target gain ({target_pct:.2f}%) < {TARGET_MIN_LIMIT}% min floor")
            
            # Ensure T2 strictly exceeds T1
            t2 = _extract_t2(result)
            if t2 is not None and (t2 <= t1 or t2 <= entry):
                fixed_t2 = round(max(t1 * 1.08, entry * 1.15), 2)
                if "trade_setup" in result and isinstance(result["trade_setup"], dict):
                    result["trade_setup"]["t2"] = fixed_t2
                    result["trade_setup"]["t2_pct"] = f"{(fixed_t2 - entry)/entry*100:.2f}% from entry"
                result["t2"] = fixed_t2

    # Gate 3: Stop Depth Verification
    verdict = str(result.get("verdict", "SKIP")).strip().upper()
    if verdict in ("TAKE TRADE", "TAKE", "BUY", "STRONG BUY", "WAIT", "WATCH"):
        sl = _extract_sl(result, indicator_data)
        entry = _extract_entry(result)
        if entry > 0 and sl > 0 and entry > sl:
            actual_depth = (entry - sl) / entry * 100
            result["validated_depth_pct"] = round(actual_depth, 2)
            if actual_depth < DEPTH_HARD_MIN_PCT:
                result["verdict"] = "SKIP"
                result["gate_violation_depth"] = True
                violations.append(f"depth_too_tight: {actual_depth:.2f}% < {DEPTH_HARD_MIN_PCT}%")
            elif actual_depth > DEPTH_HARD_MAX_PCT:
                result["verdict"] = "SKIP"
                result["gate_violation_depth"] = True
                violations.append(f"depth_too_wide: {actual_depth:.2f}% > {DEPTH_HARD_MAX_PCT}%")

    if violations:
        result["post_validator_violations"] = violations

    return result


def _extract_sl(result: dict, indicator_data: dict) -> float:
    ts = result.get("trade_setup", {})
    sl = ts.get("sl", result.get("sl", 0))
    if sl:
        try:
            return float(sl)
        except (ValueError, TypeError):
            pass
    return float(indicator_data.get("sl_anchor", 0))


def _extract_entry(result: dict) -> float:
    ts = result.get("trade_setup", {})
    entry = ts.get("entry", result.get("entry", 0))
    try:
        return float(entry) if entry else 0
    except (ValueError, TypeError):
        return 0


def _extract_t1(result: dict) -> Optional[float]:
    ts = result.get("trade_setup", {})
    t1 = ts.get("t1", result.get("t1"))
    try:
        return float(t1) if t1 else None
    except (ValueError, TypeError):
        return None


def _extract_t2(result: dict) -> Optional[float]:
    ts = result.get("trade_setup", {})
    t2 = ts.get("t2", result.get("t2"))
    try:
        return float(t2) if t2 else None
    except (ValueError, TypeError):
        return None
