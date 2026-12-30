"""Unit tests for NetworkXGraphBuilder."""

from __future__ import annotations

from datetime import datetime

from aegis.graph.networkx_builder import NetworkXGraphBuilder


def test_k_hop_neighbors_returns_ring_cluster(
    graph_builder: NetworkXGraphBuilder,
    base_cutoff: datetime,
) -> None:
    """1-hop and 2-hop queries around acc_ring_001 should recover ring peers."""
    res = graph_builder.get_k_hop_neighbors("acc_ring_001", base_cutoff, k=2)
    node_ids = {n.node_id for n in res.nodes}
    assert "acc_ring_001" in node_ids
    assert "acc_ring_002" in node_ids
    assert "dev_ring_vpn_001" in node_ids


def test_shortest_money_path_finds_ring_cycle(
    graph_builder: NetworkXGraphBuilder,
    base_cutoff: datetime,
) -> None:
    """Shortest money path from acc_ring_001 to acc_ring_004 should exist within 5 hops."""
    res = graph_builder.find_shortest_money_path(
        "acc_ring_001", "acc_ring_004", base_cutoff, max_hops=5
    )
    assert res.path_found is True
    assert res.hops == 3
    assert res.path_nodes == ["acc_ring_001", "acc_ring_002", "acc_ring_003", "acc_ring_004"]
    assert res.total_amount > 0.0


def test_k_hop_neighbors_filters_edge_types(
    graph_builder: NetworkXGraphBuilder,
    base_cutoff: datetime,
) -> None:
    """Filtering by edge_types=['transaction'] must exclude device and merchant nodes."""
    res = graph_builder.get_k_hop_neighbors(
        "acc_ring_001", base_cutoff, k=1, edge_types=["transaction"]
    )
    node_ids = {n.node_id for n in res.nodes}
    assert "dev_ring_vpn_001" not in node_ids
    assert "merch_ring_001" not in node_ids
    assert all(e.edge_type == "transaction" for e in res.edges)
