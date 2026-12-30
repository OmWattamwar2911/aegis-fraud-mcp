"""Temporal node feature extraction for GraphSAGE and heuristic scoring."""

from __future__ import annotations

from datetime import datetime

import networkx as nx
import numpy as np


def extract_node_features(
    graph: nx.MultiDiGraph,
    as_of_timestamp: datetime,
    disputed_txn_ids: set[str],
) -> tuple[list[str], np.ndarray]:
    """Extract an (N, 6) float32 feature matrix from a temporal graph.

    Features per node:
    0: log1p(in_degree)
    1: log1p(out_degree)
    2: log1p(total_txn_volume)
    3: vpn_edge_ratio
    4: dispute_ratio
    5: is_unverified_or_high_risk (0.0 or 1.0)
    """
    node_ids = sorted(graph.nodes())
    if not node_ids:
        return [], np.zeros((0, 6), dtype=np.float32)

    features = np.zeros((len(node_ids), 6), dtype=np.float32)
    for idx, nid in enumerate(node_ids):
        attrs = graph.nodes[nid]
        in_edges = list(graph.in_edges(nid, data=True))
        out_edges = list(graph.out_edges(nid, data=True))
        all_edges = in_edges + out_edges

        total_vol = sum(
            float(d.get("amount") or 0.0)
            for _, _, d in all_edges
            if d.get("edge_type") == "transaction"
        )
        vpn_links = sum(
            1
            for _, v, d in out_edges
            if d.get("edge_type") == "uses_device" and graph.nodes[v].get("is_vpn", False)
        )
        device_links = sum(
            1 for _, _, d in out_edges if d.get("edge_type") == "uses_device"
        )
        txn_edges = [d for _, _, d in all_edges if d.get("edge_type") == "transaction"]
        disputed_count = sum(
            1 for d in txn_edges if d.get("txn_id") in disputed_txn_ids
        )

        is_risky = 1.0 if (
            attrs.get("kyc_tier") == "unverified"
            or attrs.get("risk_tier") in ("high", "critical")
            or attrs.get("is_vpn", False)
        ) else 0.0

        features[idx, 0] = float(np.log1p(len(in_edges)))
        features[idx, 1] = float(np.log1p(len(out_edges)))
        features[idx, 2] = float(np.log1p(total_vol))
        features[idx, 3] = float(vpn_links / device_links) if device_links > 0 else 0.0
        features[idx, 4] = float(disputed_count / len(txn_edges)) if txn_edges else 0.0
        features[idx, 5] = is_risky

    return node_ids, features
