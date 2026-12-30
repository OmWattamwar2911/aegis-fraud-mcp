"""Unit tests for RingScorer heuristic and GraphSAGE dispatch."""

from __future__ import annotations

from datetime import datetime

from aegis.gnn.scorer import RingScorer


def test_ring_scorer_separates_fraud_ring_from_benign(
    ring_scorer: RingScorer,
    base_cutoff: datetime,
) -> None:
    """Fraud ring accounts must score significantly higher than benign accounts."""
    benign = ring_scorer.score_entity("acc_benign_001", base_cutoff)
    ring = ring_scorer.score_entity("acc_ring_001", base_cutoff)

    assert 0.0 <= benign.ring_score < 0.25
    assert ring.ring_score > 0.65
    assert "SHARED_VPN_DEVICE_RING" in ring.hard_rule_hits
    assert "CIRCULAR_MONEY_FLOW" in ring.hard_rule_hits
    assert benign.backend in ("heuristic", "graphsage")
