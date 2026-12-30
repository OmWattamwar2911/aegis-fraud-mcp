"""Deterministic graph-centrality + hard-rule heuristic fallback scorer."""

from __future__ import annotations

import networkx as nx
import numpy as np


def score_with_heuristic(
    graph: nx.MultiDiGraph,
    node_ids: list[str],
    features: np.ndarray,
    target_entity_id: str,
) -> tuple[float, list[str], list[str]]:
    """Compute a deterministic [0.0, 1.0] ring score, hard rule hits, and top neighbors."""
    if target_entity_id not in graph or target_entity_id not in node_ids:
        return 0.0, [], []

    idx = node_ids.index(target_entity_id)
    feat = features[idx]
    vpn_ratio = float(feat[3])
    dispute_ratio = float(feat[4])
    is_risky = float(feat[5])

    hard_rule_hits: list[str] = []

    # Check shared VPN device neighbors
    shared_vpn_accounts: set[str] = set()
    for _, v, data in graph.out_edges(target_entity_id, data=True):
        if data.get("edge_type") == "uses_device" and graph.nodes[v].get("is_vpn", False):
            for u, _, in_data in graph.in_edges(v, data=True):
                if in_data.get("edge_type") == "uses_device" and u != target_entity_id:
                    shared_vpn_accounts.add(u)
    if shared_vpn_accounts:
        hard_rule_hits.append("SHARED_VPN_DEVICE_RING")

    # Check 2-to-6 hop cycle in transaction edges
    tx_graph = nx.DiGraph(
        (u, v) for u, v, d in graph.edges(data=True) if d.get("edge_type") == "transaction"
    )
    in_cycle = False
    if target_entity_id in tx_graph:
        for nbr in tx_graph.successors(target_entity_id):
            if nx.has_path(tx_graph, nbr, target_entity_id):
                in_cycle = True
                break
    if in_cycle:
        hard_rule_hits.append("CIRCULAR_MONEY_FLOW")

    if dispute_ratio >= 0.35:
        hard_rule_hits.append("HIGH_DISPUTE_RATIO")

    # Centrality signal
    undirected = nx.Graph(graph)
    deg_centrality = nx.degree_centrality(undirected).get(target_entity_id, 0.0)

    raw_score = (
        0.10 * min(deg_centrality * 2.0, 1.0)
        + 0.25 * vpn_ratio
        + 0.30 * min(dispute_ratio * 2.0, 1.0)
        + 0.15 * is_risky
        + (0.25 if "CIRCULAR_MONEY_FLOW" in hard_rule_hits else 0.0)
        + (0.20 if "SHARED_VPN_DEVICE_RING" in hard_rule_hits else 0.0)
        + (0.25 if "HIGH_DISPUTE_RATIO" in hard_rule_hits else 0.0)
    )
    clamped = round(max(0.0, min(1.0, raw_score)), 4)

    neighbors = sorted(
        (set(graph.successors(target_entity_id)) | set(graph.predecessors(target_entity_id)))
        - {target_entity_id}
    )[:5]
    return clamped, hard_rule_hits, neighbors
