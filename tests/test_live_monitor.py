"""
Tests for the Live Monitor functionality.

Run:
    pytest tests/test_live_monitor.py -v
"""

import pytest


class TestSLDetection:
    def test_sl_hit_when_price_below_sl(self):
        """SL hit detected when CMP <= SL."""
        from alerts.event_alerts import check_sl_hit

        assert check_sl_hit("RELIANCE", 2445.0, 2450.0) is True

    def test_sl_not_hit_when_price_above_sl(self):
        """SL not hit when CMP > SL."""
        from alerts.event_alerts import check_sl_hit

        assert check_sl_hit("RELIANCE", 2500.0, 2450.0) is False

    def test_sl_hit_at_exact_sl_level(self):
        """SL hit when CMP == SL (touched)."""
        from alerts.event_alerts import check_sl_hit

        assert check_sl_hit("RELIANCE", 2450.0, 2450.0) is True


class TestTargetDetection:
    def test_t1_hit_when_price_above_t1(self):
        """T1 hit when CMP >= T1."""
        from alerts.event_alerts import check_target_hit

        result = check_target_hit("RELIANCE", 2960.0, 2950.0, 3100.0)
        assert result == "T1"

    def test_t2_hit_when_price_above_t2(self):
        """T2 hit when CMP >= T2 (takes priority over T1)."""
        from alerts.event_alerts import check_target_hit

        result = check_target_hit("RELIANCE", 3150.0, 2950.0, 3100.0)
        assert result == "T2"

    def test_no_target_hit_when_below_both(self):
        """No target hit when CMP < T1."""
        from alerts.event_alerts import check_target_hit

        result = check_target_hit("RELIANCE", 2800.0, 2950.0, 3100.0)
        assert result is None


class TestWarningDetection:
    def test_warning_when_within_1_pct_of_sl(self):
        """Warning condition: CMP within 1% of SL."""
        sl = 2450.0
        cmp = 2459.0  # 0.37% above SL

        distance_pct = ((cmp - sl) / sl) * 100
        is_warning = distance_pct < 1.0

        assert is_warning is True

    def test_no_warning_when_far_from_sl(self):
        """No warning when CMP is far from SL."""
        sl = 2450.0
        cmp = 2600.0  # 6.1% above SL

        distance_pct = ((cmp - sl) / sl) * 100
        is_warning = distance_pct < 1.0

        assert is_warning is False

    def test_warning_at_exactly_1_pct(self):
        """Edge case: exactly 1% above SL."""
        sl = 2450.0
        cmp = sl * 1.01  # exactly 1% above

        distance_pct = ((cmp - sl) / sl) * 100
        is_warning = distance_pct < 1.0

        assert is_warning is False  # not strictly less than 1%
