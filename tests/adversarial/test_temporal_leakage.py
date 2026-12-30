"""Adversarial temporal leakage tests across SQL, Graph, and GNN layers."""

from __future__ import annotations

from datetime import datetime, timedelta

from aegis.gnn.scorer import RingScorer
from aegis.graph.networkx_builder import NetworkXGraphBuilder
from aegis.storage.sqlite_repo import SQLiteRepository


def test_exact_boundary_and_future_entities_excluded(
    repo: SQLiteRepository,
    graph_builder: NetworkXGraphBuilder,
    base_cutoff: datetime,
) -> None:
    """Entities/txns with timestamp >= as_of_timestamp MUST NOT appear in SQL or graph."""
    accounts = {a.account_id for a in repo.get_accounts_before(base_cutoff)}
    merchants = {m.merchant_id for m in repo.get_merchants_before(base_cutoff)}
    devices = {d.device_id for d in repo.get_devices_before(base_cutoff)}
    txns = repo.get_transactions_before(base_cutoff)
    disputes = repo.get_disputes_before(base_cutoff)

    assert "acc_future_001" not in accounts
    assert "merch_future_001" not in merchants
    assert "dev_future_001" not in devices
    assert all(t.timestamp < base_cutoff for t in txns)
    assert all(d.dispute_date < base_cutoff for d in disputes)

    graph = graph_builder.build_temporal_graph(base_cutoff)
    assert "acc_future_001" not in graph
    assert "merch_future_001" not in graph
    assert "dev_future_001" not in graph
    for _, _, data in graph.edges(data=True):
        assert data["timestamp"] < base_cutoff


def test_future_events_appear_only_after_cutoff_advances(
    repo: SQLiteRepository,
    graph_builder: NetworkXGraphBuilder,
    base_cutoff: datetime,
) -> None:
    """Advancing as_of_timestamp past future events makes them visible."""
    after_future = base_cutoff + timedelta(days=10)
    accounts = {a.account_id for a in repo.get_accounts_before(after_future)}
    assert "acc_future_001" in accounts

    graph = graph_builder.build_temporal_graph(after_future)
    assert "acc_future_001" in graph
    assert "merch_future_001" in graph


def test_gnn_score_does_not_leak_future_disputes(
    ring_scorer: RingScorer,
    base_cutoff: datetime,
) -> None:
    """Scoring acc_future_001 at base_cutoff must return 0.0 (node does not exist yet)."""
    res = ring_scorer.score_entity("acc_future_001", base_cutoff)
    assert res.ring_score == 0.0
    assert res.hard_rule_hits == []
    assert res.top_contributing_neighbors == []
