"""
Unit tests for Sonnet Analysis-Only Redesign (SONNET_ANALYSIS_ONLY_REDESIGN_1.md v1.1).
Verifies Criteria S1 through S6.
"""

import pytest
from scanner.prompt_builder import build_sonnet_payload, build_sonnet_prompt
from scanner.post_validator import validate_sonnet_analysis
from scanner.sonnet_scanner import assign_verdict, size_for_conviction, merge_sonnet_with_gate_payload


def test_s1_prompt_contains_qualitative_instructions_only():
    """
    S1: Prompt contains structural analysis rules and forbids arithmetic alteration.
    """
    stock_data = {
        "entry": 1000.0,
        "sl_anchor": 940.0,
        "sl_target": 1080.0,
        "sl_depth_pct": 6.0,
        "expectancy": 2.5,
    }
    messages = build_sonnet_prompt(
        symbol="RELIANCE",
        stock_data=stock_data,
        haiku_result={"score": 8},
        rag_chunks=[],
        market_context="BULLISH",
    )
    system_text = messages[0]["content"][0]["text"]
    
    # Must contain structural directives
    assert "QUALITATIVE ANALYSIS ENGINE" in system_text
    assert "All arithmetic" in system_text
    assert "You do NOT compute, restate, or verify arithmetic" in system_text
    assert "NEVER propose an alternative stop-loss level" in system_text
    assert "qualitative_pass" in system_text
    assert "conviction" in system_text


def test_s2_structural_disqualifiers():
    """
    S2: Direction contradiction or Volume CONTRADICTS -> qualitative_pass must be False.
    """
    payload = {"entry": 1000.0, "sl_anchor": 940.0, "t1": 1080.0}
    
    # Case 1: Direction contradiction with qualitative_pass = True -> Validator REJECTS
    resp1 = {
        "qualitative_pass": True,
        "conviction": 8,
        "direction_contradiction": True,
        "volume_signature": "CONFIRMS",
    }
    valid1, rule1, _ = validate_sonnet_analysis(resp1, payload)
    assert valid1 is False
    assert rule1 == "CONTRADICTION_MUST_FAIL_QUALITATIVE"

    # Case 2: Volume signature CONTRADICTS with qualitative_pass = True -> Validator REJECTS
    resp2 = {
        "qualitative_pass": True,
        "conviction": 8,
        "direction_contradiction": False,
        "volume_signature": "CONTRADICTS",
    }
    valid2, rule2, _ = validate_sonnet_analysis(resp2, payload)
    assert valid2 is False
    assert rule2 == "DISTRIBUTION_MUST_FAIL_QUALITATIVE"

    # Case 3: Qualitative pass = False without structural reason -> Validator REJECTS
    resp3 = {
        "qualitative_pass": False,
        "conviction": 3,
        "direction_contradiction": False,
        "volume_signature": "NEUTRAL",
    }
    valid3, rule3, _ = validate_sonnet_analysis(resp3, payload)
    assert valid3 is False
    assert rule3 == "FAIL_WITHOUT_STRUCTURAL_DISQUALIFIER"


def test_s3_assign_verdict_logic():
    """
    S3: Python assigns final verdict deterministically.
    """
    # 1. qualitative_pass == False -> SKIP
    assert assign_verdict({"pullback_required": False}, {"qualitative_pass": False, "conviction": 8}) == "SKIP"
    
    # 2. conviction <= 3 -> SKIP
    assert assign_verdict({"pullback_required": False}, {"qualitative_pass": True, "conviction": 3}) == "SKIP"
    assert assign_verdict({"pullback_required": False}, {"qualitative_pass": True, "conviction": 1}) == "SKIP"

    # 3. pullback_required == True -> WAIT
    assert assign_verdict({"pullback_required": True}, {"qualitative_pass": True, "conviction": 7}) == "WAIT"

    # 4. Standard take trade vs watch
    assert assign_verdict({"pullback_required": False}, {"qualitative_pass": True, "conviction": 8}) == "TAKE TRADE"
    assert assign_verdict({"pullback_required": False}, {"qualitative_pass": True, "conviction": 5}) == "WATCH"


def test_s4_size_for_conviction():
    """
    S4: Conviction mapping to risk size multiplier.
    """
    assert size_for_conviction(10) == 1.0
    assert size_for_conviction(8) == 1.0
    assert size_for_conviction(7) == 1.0
    assert size_for_conviction(6) == 0.5
    assert size_for_conviction(5) == 0.5
    assert size_for_conviction(4) == 0.5
    assert size_for_conviction(3) == 0.0
    assert size_for_conviction(1) == 0.0


def test_s5_merge_sonnet_with_gate_payload():
    """
    S5: Merge produces authoritative prices with Sonnet qualitative thesis & trade_setup.
    """
    gate_payload = {
        "symbol": "TCS",
        "entry": 3500.0,
        "sl_anchor": 3300.0,
        "t1": 3800.0,
        "t2": 4000.0,
        "quantity": 30,
        "depth_pct": 5.71,
        "expectancy_pct": 2.80,
        "size_multiplier": 1.0,
        "sl_anchor_source": "signal_candle_low (3330) - 0.5xATR",
    }
    sonnet_resp = {
        "qualitative_pass": True,
        "conviction": 8,
        "direction_contradiction": False,
        "resistance_quality": "STRONG",
        "volume_signature": "CONFIRMS",
        "timeframe_agreement": "ALIGNED",
        "chase_risk_assessment": "NORMAL_BREAKOUT",
        "context_read": "IT sector leadership intact.",
        "reasoning": "Clean base breakout with declining volume on previous tests.",
        "evidence": {"structure": "Cup and handle", "volume": "2.5x surge"},
    }

    merged = merge_sonnet_with_gate_payload(gate_payload, sonnet_resp, model_id="claude-sonnet-5")

    # Authoritative numbers
    assert merged["verdict"] == "TAKE TRADE"
    assert merged["entry"] == 3500.0
    assert merged["sl"] == 3300.0
    assert merged["t1"] == 3800.0
    assert merged["conviction"] == 8
    assert merged["size_multiplier"] == 1.0

    # Trade setup sub-dict for UI
    ts = merged["trade_setup"]
    assert ts["entry"] == 3500.0
    assert ts["sl"] == 3300.0
    assert ts["t1"] == 3800.0
    assert ts["sl_depth_pct"] == 5.71


def test_s6_validator_enforces_contract():
    """
    S6: Post-validator rejects proposed SL, altered input figures, and invalid enums.
    """
    payload = {"entry": 1000.0, "sl_anchor": 940.0, "t1": 1080.0, "depth_pct": 6.0}

    # 1. Proposed alternative SL -> REJECT
    resp_alt_sl = {
        "qualitative_pass": True,
        "conviction": 8,
        "proposed_sl": 920.0,
    }
    valid, rule, _ = validate_sonnet_analysis(resp_alt_sl, payload)
    assert valid is False
    assert rule == "SONNET_PROPOSED_ALTERNATIVE_SL"

    # 2. Altered entry price -> REJECT
    resp_altered = {
        "qualitative_pass": True,
        "conviction": 8,
        "entry": 1050.0,  # Altered from 1000.0
    }
    valid, rule, _ = validate_sonnet_analysis(resp_altered, payload)
    assert valid is False
    assert rule == "SONNET_ALTERED_INPUT_FIGURE"

    # 3. Invalid Enum -> REJECT
    resp_enum = {
        "qualitative_pass": True,
        "conviction": 8,
        "volume_signature": "SUPER_BULLISH",  # Invalid
    }
    valid, rule, _ = validate_sonnet_analysis(resp_enum, payload)
    assert valid is False
    assert "INVALID_ENUM" in rule

    # 4. Out of range conviction -> REJECT
    resp_conv = {
        "qualitative_pass": True,
        "conviction": 15,  # Out of range 1-10
    }
    valid, rule, _ = validate_sonnet_analysis(resp_conv, payload)
    assert valid is False
    assert rule == "CONVICTION_OUT_OF_RANGE"


def test_s7_t2_strictly_greater_than_t1_in_payload_and_merge():
    """
    S7: Both Sonnet payload builder and merger ensure Target 2 > Target 1 > Entry.
    """
    # 1. build_sonnet_payload with high T1
    stock_data = {
        "entry": 1000.0,
        "sl_anchor": 940.0,
        "sl_target": 1180.0,  # +18% T1
    }
    payload = build_sonnet_payload("TEST", stock_data, {}, "BULLISH")
    assert payload["t1"] == 1180.0
    assert payload["t2"] > payload["t1"]

    # 2. merge_sonnet_with_gate_payload with missing/smaller T2
    gate_payload = {
        "symbol": "TEST",
        "entry": 1000.0,
        "sl_anchor": 940.0,
        "t1": 1180.0,
        "t2": 1120.0,  # Invalid: T2 < T1
    }
    sonnet_resp = {
        "qualitative_pass": True,
        "conviction": 8,
        "direction_contradiction": False,
        "resistance_quality": "STRONG",
        "volume_signature": "CONFIRMS",
        "timeframe_agreement": "ALIGNED",
        "chase_risk_assessment": "NORMAL_BREAKOUT",
        "context_read": "Good setup",
    }
    merged = merge_sonnet_with_gate_payload(gate_payload, sonnet_resp)
    assert merged["t1"] == 1180.0
    assert merged["t2"] > merged["t1"]
    assert merged["trade_setup"]["t2"] > merged["trade_setup"]["t1"]

