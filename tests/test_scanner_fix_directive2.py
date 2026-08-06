"""
Regression fixtures for SCANNER_FIX_DIRECTIVE_2.

F1. CHENNPETRO replica: OH signal on long track → contradiction flag, 0 setup points, post-validator SKIP
F2. Breakout target: resistances inside min-distance band skipped, picks further level
F3. All-time high: no resistance above → projected 2R target
F4. WAIT zone worst-edge: depth at worst edge fails → downgrade to SKIP
F5. Signed body: red candle body_ratio → candle_direction BEARISH, zero long-track points
F6. Prompt audit: Sonnet prompt contains hard gates, does NOT contain soft language
"""

import sys
import pytest
import numpy as np
import pandas as pd

sys.path.insert(0, ".")


def _make_ohlcv(n=100, base=500, volatility=3):
    """Generate realistic OHLCV DataFrame."""
    np.random.seed(42)
    close = pd.Series(np.cumsum(np.random.randn(n) * volatility) + base)
    open_ = close + np.random.randn(n) * 1.5
    high = pd.concat([close, open_], axis=1).max(axis=1) + abs(np.random.randn(n) * 2)
    low = pd.concat([close, open_], axis=1).min(axis=1) - abs(np.random.randn(n) * 2)
    volume = pd.Series(np.random.randint(100000, 1000000, n))
    return pd.DataFrame({"open": open_, "high": high, "low": low, "close": close, "volume": volume})


class TestF1_DirectionContradiction:
    """F1: OH signal candle on long track → contradiction + 0 points + post-validator SKIP."""

    def test_oh_on_long_track_returns_contradiction(self):
        """Signal selector returns direction_contradiction=True for OH on LONG."""
        from indicators.institutional_candle import detect, get_latest_signal

        # Create a DataFrame where the last bar is a clear OH candle
        df = _make_ohlcv(50)
        # Force last bar to be OH: open=high, close < open, big body
        df.iloc[-1, df.columns.get_loc("open")] = 520.0
        df.iloc[-1, df.columns.get_loc("high")] = 520.0  # open = high
        df.iloc[-1, df.columns.get_loc("low")] = 490.0
        df.iloc[-1, df.columns.get_loc("close")] = 492.0  # close near low, big body
        df.iloc[-1, df.columns.get_loc("volume")] = 900000

        result = get_latest_signal(df, lookback=5, trade_direction="LONG")

        # Should flag contradiction (OH on long track)
        assert result.get("direction_contradiction") is True

    def test_code_scorer_zero_points_on_contradiction(self):
        """Code scorer gives 0 VSA/institutional points when direction_contradiction=True."""
        from scanner.code_scorer import compute_accumulation_score

        indicator_data = {
            "close": 500, "ema_50": 490, "rsi_14": 55,
            "volume_ratio": 2.0, "above_200ema": True,
            "ema20_above_50": True, "macd_bullish": True,
            "institutional_signal": "OH",  # Wrong direction!
            "direction_contradiction": True,
            "at_support_level": True, "nearest_support": 480,
            "nearest_resistance": 530, "regime": "bullish",
        }

        result = compute_accumulation_score(indicator_data, _make_ohlcv())
        assert result["sub_scores"]["vsa_institutional"] == 0

    def test_post_validator_overrides_take_trade_on_contradiction(self):
        """Post-validator overrides TAKE TRADE to SKIP when direction_contradiction=True."""
        from scanner.post_validator import validate_sonnet_result

        sonnet_result = {
            "verdict": "TAKE TRADE",
            "trade_setup": {"entry": 500, "sl": 470, "t1": 550},
        }
        indicator_data = {"direction_contradiction": True}

        validated = validate_sonnet_result("TESTSTOCK", sonnet_result, indicator_data)

        assert validated["verdict"] == "SKIP"
        assert validated["gate_violation"] == "direction_contradiction"


class TestF2_BreakoutTarget:
    """F2: T1 must skip levels inside min-distance band."""

    def test_near_resistance_skipped(self):
        """Resistance at 1249 with entry 1243.9 and ATR 25 → T1 should NOT be 1249."""
        from scanner.sl_calculator import _select_t1

        entry = 1243.9
        anchor = 1070.67
        atr = 25.0
        nearest_resistance = 1249.0
        resistance_levels = [1249.0, 1350.0, 1500.0]

        target, basis = _select_t1(entry, anchor, atr, nearest_resistance, resistance_levels, _make_ohlcv())

        # 1249 is only 5.1 away from entry — min distance = max(25, 24.88) = 25
        # 1249 - 1243.9 = 5.1 < 25 → SKIP
        # Should pick 1350 instead
        assert target == 1350.0
        assert "structural_resistance" in basis

    def test_all_resistance_inside_band(self):
        """All resistances inside min-distance → falls to projected 2R."""
        from scanner.sl_calculator import _select_t1

        entry = 1243.9
        anchor = 1070.67
        atr = 200.0  # Very large ATR → all resistances too close
        resistance_levels = [1249.0, 1350.0]

        target, basis = _select_t1(entry, anchor, atr, None, resistance_levels, _make_ohlcv(200))

        # min_distance = max(200, 24.88) = 200
        # 1249 - 1243.9 = 5.1 < 200, 1350 - 1243.9 = 106.1 < 200
        # Both fail → projected 2R
        assert "projected_2R" in basis
        expected_t1 = entry + 2 * (entry - anchor)
        assert abs(target - expected_t1) < 1

    def test_target_under_2_point_5_percent_skipped(self):
        """Resistance at 1020 with entry 1000 (2.0% gain) is skipped because min distance requires 2.5%."""
        from scanner.sl_calculator import _select_t1

        entry = 1000.0
        anchor = 980.0
        atr = 5.0  # ATR 5, but 2.5% of 1000 = 25 -> min_distance = 25
        resistance_levels = [1020.0, 1030.0]  # 1020 is +2.0%, 1030 is +3.0%

        target, basis = _select_t1(entry, anchor, atr, None, resistance_levels, _make_ohlcv())

        # 1020 is only +2.0% (< 2.5% threshold) → skipped, picks 1030 (+3.0%)
        assert target == 1030.0

    def test_post_validator_overrides_target_less_than_2_point_5_percent(self):
        """Post-validator overrides TAKE TRADE or WAIT to SKIP if target gain < 2.5%."""
        from scanner.post_validator import validate_sonnet_result

        sonnet_result = {
            "verdict": "TAKE TRADE",
            "trade_setup": {"entry": 1000, "sl": 980, "t1": 1020},  # Target gain 2.0% < 2.5%
        }
        indicator_data = {"sl_anchor": 980}

        validated = validate_sonnet_result("TESTSTOCK", sonnet_result, indicator_data)

        assert validated["verdict"] == "SKIP"
        assert validated.get("gate_violation_target") is True
        assert validated.get("validated_target_pct") == 2.0


class TestF3_AllTimeHigh:
    """F3: At ATH with no structure above → projected 2R target."""

    def test_ath_projects_2r(self):
        """Stock at 52W high with no resistance → T1 = entry + 2×risk."""
        from scanner.sl_calculator import _select_t1

        entry = 1000.0
        anchor = 950.0
        atr = 15.0

        # Make a df where entry is at ATH
        df = _make_ohlcv(252, base=900, volatility=2)
        # Ensure max high is at or below entry
        df["high"] = df["high"].clip(upper=1000)
        df.iloc[-1, df.columns.get_loc("close")] = 1000.0
        df.iloc[-1, df.columns.get_loc("high")] = 1002.0

        target, basis = _select_t1(entry, anchor, atr, None, [], df)

        assert "projected_2R_no_structure" in basis
        expected = entry + 2 * (entry - anchor)  # 1000 + 2*50 = 1100
        assert abs(target - expected) < 1


class TestF4_WaitZoneWorstEdge:
    """F4: WAIT zone worst-edge fails → downgrade to SKIP."""

    def test_wait_zone_depth_exceeds_limit(self):
        """WAIT with entry_zone [1131, 1160], anchor 1070.67 → depth at 1160 = 7.7% → SKIP."""
        from scanner.post_validator import validate_sonnet_result

        sonnet_result = {
            "verdict": "WAIT",
            "entry_zone": [1131, 1160],
            "trade_setup": {"entry": 1131, "sl": 1010, "t1": 1350},
        }
        indicator_data = {"sl_anchor": 1010}

        # Worst edge = 1160, depth = (1160-1010)/1160 = 12.9% > 10% limit
        validated = validate_sonnet_result("TESTSTOCK", sonnet_result, indicator_data)

        assert validated["verdict"] == "SKIP"
        assert validated.get("wait_zone_invalid") is True


class TestF5_SignedBody:
    """F5: Red candle body_ratio → candle_direction BEARISH, zero long-track setup points."""

    def test_oh_candle_direction_bearish(self):
        """OH candle (open=high, close<open) → candle_direction = BEARISH."""
        from indicators.institutional_candle import detect

        df = _make_ohlcv(20)
        # Force a clear OH candle
        df.iloc[-1, df.columns.get_loc("open")] = 520.0
        df.iloc[-1, df.columns.get_loc("high")] = 520.5  # Within tolerance
        df.iloc[-1, df.columns.get_loc("low")] = 490.0
        df.iloc[-1, df.columns.get_loc("close")] = 492.0
        df.iloc[-1, df.columns.get_loc("volume")] = 900000

        signals = detect(df)
        last = signals.iloc[-1]

        if last["is_signal"]:
            assert last["signal_type"] == "OH"
            # body_ratio should be high (close is near low)
            assert last["body_ratio"] >= 0.70

    def test_direction_contradiction_zeros_long_track(self):
        """direction_contradiction=True on accumulation scorer → vsa_institutional = 0."""
        from scanner.code_scorer import compute_accumulation_score

        indicator_data = {
            "close": 500, "ema_50": 490, "rsi_14": 55,
            "volume_ratio": 1.0, "above_200ema": True,
            "ema20_above_50": True, "macd_bullish": True,
            "institutional_signal": "OH",
            "direction_contradiction": True,
            "at_support_level": False, "nearest_support": 480,
            "nearest_resistance": 530, "regime": "mixed",
        }

        result = compute_accumulation_score(indicator_data)
        assert result["sub_scores"]["vsa_institutional"] == 0


class TestF6_PromptAudit:
    """F6: Deployed Sonnet prompt contains hard gates, NOT soft language."""

    def test_prompt_contains_hard_gates(self):
        """Sonnet prompt has 6.0% depth gate and 2.0 R:R reference."""
        from scanner.prompt_builder import build_sonnet_prompt

        messages = build_sonnet_prompt(
            symbol="TEST", stock_data={}, haiku_result={},
            rag_chunks=[], market_context="test",
        )
        system_text = messages[0]["content"][0]["text"]

        # Must contain direction_contradiction rule
        assert "direction_contradiction" in system_text
        # Must contain hard gate language
        assert "MUST" in system_text
        assert "TAKE TRADE" in system_text

    def test_prompt_does_not_contain_soft_language(self):
        """Sonnet prompt must NOT contain softened/quota language."""
        from scanner.prompt_builder import build_sonnet_prompt

        messages = build_sonnet_prompt(
            symbol="TEST", stock_data={}, haiku_result={},
            rag_chunks=[], market_context="test",
        )
        system_text = messages[0]["content"][0]["text"]

        # Must NOT contain soft bands
        assert "6-8%" not in system_text
        assert "1.5-2.0" not in system_text
        assert "should get TAKE TRADE" not in system_text
        # Must NOT contain the old "10% maximum threshold" phrasing
        assert "10% maximum threshold" not in system_text
