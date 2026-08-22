"""
Unit tests for M3 Knowledge Synthesis 6-Gate Qualification Firewall and Proposal Persistence.
"""

import pytest
from synthesis.knowledge_synthesizer import qualifies_proposal
from journal.journal_db import create_kb_proposal, get_active_kb_proposals, update_kb_proposal_status


class TestSixGateQualificationFirewall:
    def test_all_six_gates_pass(self):
        bucket = {
            "weighted_n": 30.0,
            "persistence_weeks": 6,
            "contamination_pct": 10.0,
            "effect_pts": 15.0,
            "distinct_regimes_count": 2,
            "direction_stable": True,
        }
        passed, reasons = qualifies_proposal(bucket)
        assert passed is True
        assert len(reasons) == 0

    def test_gate_weighted_n_fail(self):
        bucket = {
            "weighted_n": 18.0,  # < 25
            "persistence_weeks": 6,
            "contamination_pct": 10.0,
            "effect_pts": 15.0,
            "distinct_regimes_count": 2,
            "direction_stable": True,
        }
        passed, reasons = qualifies_proposal(bucket)
        assert passed is False
        assert any("weighted_n" in r for r in reasons)

    def test_gate_persistence_weeks_fail(self):
        bucket = {
            "weighted_n": 35.0,
            "persistence_weeks": 2,  # < 4
            "contamination_pct": 10.0,
            "effect_pts": 15.0,
            "distinct_regimes_count": 2,
            "direction_stable": True,
        }
        passed, reasons = qualifies_proposal(bucket)
        assert passed is False
        assert any("persistence_weeks" in r for r in reasons)

    def test_gate_contamination_fail(self):
        bucket = {
            "weighted_n": 35.0,
            "persistence_weeks": 5,
            "contamination_pct": 35.0,  # >= 30%
            "effect_pts": 15.0,
            "distinct_regimes_count": 2,
            "direction_stable": True,
        }
        passed, reasons = qualifies_proposal(bucket)
        assert passed is False
        assert any("contamination" in r for r in reasons)


class TestProposalPersistenceAndRejectionMemory:
    def test_proposal_rejection_memory_suppression(self):
        import uuid
        test_hash = f"test_hash_{uuid.uuid4().hex[:8]}"
        prop = {
            "proposal_hash": test_hash,

            "target_section": "Section C",
            "dimension": "test_dim = 1",
            "weighted_n": 26.0,
            "raw_t1_count": 5,
            "persistence_weeks": 4,
            "regimes": "BULLISH (n=20)",
            "contamination_pct": 5.0,
            "effect_pts": 12.0,
            "classification": "WIN 15 / LOSS 5",
            "proposal_text": "Test rule proposal text",
        }
        # 1. Create proposal
        is_new, p_id, status = create_kb_proposal(prop)
        assert is_new is True
        assert status == "PENDING"

        # 2. Reject proposal
        update_kb_proposal_status(p_id, "REJECTED")

        # 3. Try to re-propose with same weighted_n (< 25% growth)
        prop_same = dict(prop)
        prop_same["weighted_n"] = 28.0  # (28-26)/26 = 7.7% growth < 25%
        is_new2, p_id2, status2 = create_kb_proposal(prop_same)
        assert is_new2 is False
        assert status2 == "SUPPRESSED"

        # 4. Re-propose with >= 25% growth -> resurrected
        prop_grow = dict(prop)
        prop_grow["weighted_n"] = 35.0  # (35-26)/26 = 34.6% growth >= 25%
        is_new3, p_id3, status3 = create_kb_proposal(prop_grow)
        assert is_new3 is True
