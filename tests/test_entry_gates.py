"""
Unit tests for Pre-AI Filter Layer & Entry Gates (Batch 1 + SL_ENTRY_FRAMEWORK v2.4).
"""

import pytest
import sqlite3
from pathlib import Path

import config
from filters.entry_gates import (
    concurrency_gate,
    drawdown_gate,
    depth_gate,
    earnings_gate,
    expectancy_gate,
    sizing_gate,
    revalidate_at_open,
    run_pre_llm_filter_pipeline,
    resolve_liquidity_tier,
    get_slippage_pct,
)
from scanner.post_validator import validate_sonnet_result
from synthesis.knowledge_synthesizer import synthesize_knowledge
from alerts.position_alerts import check_position_drawdown_alerts


class TestLiquidityTierAndSlippage:
    def test_liquidity_tier_resolution(self):
        # Index based
        assert resolve_liquidity_tier("RELIANCE", index_name="NIFTY 50") == "LIQUID"
        assert resolve_liquidity_tier("POLYCAB", index_name="NIFTY MIDCAP 100") == "MID"
        assert resolve_liquidity_tier("KEC", index_name="NIFTY SMALLCAP 250") == "SMALL"

        # Turnover based override to more conservative tier
        assert resolve_liquidity_tier("ABC", turnover_cr=5.0, index_name="NIFTY 50") == "SMALL"
        assert resolve_liquidity_tier("XYZ", turnover_cr=100.0, index_name="NIFTY SMALLCAP") == "SMALL"

    def test_slippage_calculation_observable_spread(self):
        live_quote = {"bid": 99.8, "ask": 100.2, "ltp": 100.0}
        slip, src = get_slippage_pct("TEST", live_quote=live_quote)
        assert src == "OBSERVED_SPREAD"
        assert pytest.approx(slip, 0.01) == 0.40

    def test_slippage_calculation_tier_fallback(self):
        slip, src = get_slippage_pct("TEST", index_name="NIFTY 50")
        assert src == "TIER_LIQUID"
        assert slip == config.SLIPPAGE_PCT_LIQUID


class TestPreLLMGates:
    def test_concurrency_gate(self):
        assert concurrency_gate(4).passed is True
        res = concurrency_gate(5)
        assert res.passed is False
        assert res.rule == "CONCURRENCY_CAP"

    def test_drawdown_gate(self):
        assert drawdown_gate(-1.0, "BULLISH").passed is True
        # Warn zone
        warn_res = drawdown_gate(-2.5, "BULLISH")
        assert warn_res.passed is True
        assert warn_res.size_multiplier == 0.5
        # Halt in Bullish
        halt_res = drawdown_gate(-3.5, "BULLISH")
        assert halt_res.passed is False
        assert halt_res.rule == "DRAWDOWN_HALT"
        # Bearish allows half size at halt
        bearish_res = drawdown_gate(-3.5, "BEARISH")
        assert bearish_res.passed is True
        assert bearish_res.size_multiplier == 0.5

    def test_depth_gate_bands(self):
        # < 3% whipsaw reject
        res_tight = depth_gate(100.0, 98.0)  # 2.0% depth
        assert res_tight.passed is False
        assert res_tight.rule == "DEPTH_TOO_TIGHT"

        # 3% - 6% allowed with raised bar
        res_allowed = depth_gate(100.0, 95.5)  # 4.5% depth
        assert res_allowed.passed is True
        assert res_allowed.expectancy_bar == config.EXPECTANCY_MIN_PCT_RAISED

        # 6% - 10% preferred with standard bar
        res_pref = depth_gate(100.0, 92.5)  # 7.5% depth
        assert res_pref.passed is True
        assert res_pref.expectancy_bar == config.EXPECTANCY_MIN_PCT

        # > 10% wide reject
        res_wide = depth_gate(100.0, 88.0)  # 12.0% depth
        assert res_wide.passed is False
        assert res_wide.rule == "DEPTH_TOO_WIDE"

    def test_earnings_gate(self):
        assert earnings_gate("TCS", days_to_results=20).passed is True
        res_blackout = earnings_gate("TCS", days_to_results=10)
        assert res_blackout.passed is False
        assert res_blackout.rule == "EARNINGS_BLACKOUT"

        res_unknown = earnings_gate("TCS", results_date_status="UNKNOWN")
        assert res_unknown.passed is True
        assert res_unknown.size_multiplier == 0.5

    def test_expectancy_gate(self):
        # Candidate with entry=100, SL=92 (8% stop), T1=115 (15% target), STRUCTURAL
        # wr = 0.599, stop=8%, target=15%, cost=0.44%
        # exp = (0.599 * 15) - (0.401 * 8) - 0.44 = 8.985 - 3.208 - 0.44 = +5.337%
        res = expectancy_gate(
            entry=100.0,
            sl_anchor=92.0,
            t1=115.0,
            t1_source="STRUCTURAL",
            expectancy_bar=2.0,
            symbol="TEST_SYM",
            index_name="NIFTY MIDCAP 100",
        )
        assert res.passed is True
        assert res.expectancy >= 2.0

        # Sub-par target: T1=103 (3% target < 5% floor)
        res_floor = expectancy_gate(
            entry=100.0,
            sl_anchor=92.0,
            t1=103.0,
            t1_source="STRUCTURAL",
            expectancy_bar=2.0,
            symbol="TEST_SYM",
        )
        assert res_floor.passed is False
        assert res_floor.rule == "TARGET_BELOW_FLOOR"

    def test_sizing_gate(self):
        # Entry 1000, SL 920 -> risk/share = 80
        # Budget = 6000 -> raw_qty = 75
        res = sizing_gate(entry=1000.0, sl_anchor=920.0, risk_budget=6000.0)
        assert res.passed is True
        assert res.quantity == 75
        assert res.actual_risk == 6000.0


class TestDynamicOpenRevalidation:
    def test_revalidate_at_open_favorable(self):
        cand = {
            "symbol": "ABC",
            "entry": 100.0,
            "sl": 92.0,
            "t1": 115.0,
            "expectancy_bar": 2.0,
        }
        # Flat open at 100.0
        res = revalidate_at_open(cand, open_price=100.0)
        assert res["action"] == "PROCEED"
        assert res["revised_qty"] > 0

    def test_revalidate_at_open_gap_up_pullback(self):
        cand = {
            "symbol": "ABC",
            "entry": 100.0,
            "sl": 94.0,  # 6% stop originally, T1 = 107 (7% target)
            "t1": 107.0,
            "expectancy_bar": 2.0,
        }
        # Big gap up to 104.0 (stop becomes 9.6%, target becomes 2.88%)
        res = revalidate_at_open(cand, open_price=104.0)
        assert res["action"] == "WAIT_FOR_PULLBACK"
        assert "entry_zone" in res

    def test_revalidate_at_open_gap_widened_stop_reject(self):
        cand = {
            "symbol": "ABC",
            "entry": 100.0,
            "sl": 91.0,  # 9% stop originally
            "t1": 115.0,
            "expectancy_bar": 2.0,
        }
        # Huge gap up to 105.0 -> stop becomes (105 - 91)/105 = 13.33% > 10.0% max ceiling
        res = revalidate_at_open(cand, open_price=105.0)
        assert res["action"] == "REJECT"
        assert res["rule"] == "GAP_WIDENED_STOP"


class TestPostValidatorBatch1:
    def test_direction_contradiction_override(self):
        sonnet_res = {"verdict": "TAKE TRADE", "trade_setup": {"entry": 100, "sl": 92, "t1": 115}}
        ind_data = {"direction_contradiction": True}
        val = validate_sonnet_result("TEST", sonnet_res, ind_data)
        assert val["verdict"] == "SKIP"
        assert val["gate_violation"] == "direction_contradiction"

    def test_target_floor_override(self):
        sonnet_res = {"verdict": "TAKE TRADE", "trade_setup": {"entry": 100, "sl": 94, "t1": 104}}  # 4% gain < 5% floor
        ind_data = {"direction_contradiction": False}
        val = validate_sonnet_result("TEST", sonnet_res, ind_data)
        assert val["verdict"] == "SKIP"
        assert val["gate_violation_target"] is True


class TestKnowledgeSynthesisCleanData:
    def test_synthesis_runs_cleanly(self, tmp_path):
        edge_file = tmp_path / "personal_edge.md"
        res = synthesize_knowledge(edge_path=edge_file)
        assert res["status"] == "SUCCESS"
        assert res["total_clean"] >= 0
        assert edge_file.exists()
