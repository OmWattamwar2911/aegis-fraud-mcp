"""Optional 2-layer PyTorch Geometric GraphSAGE model."""

from __future__ import annotations

from typing import Any

import networkx as nx
import numpy as np

try:
    import torch
    from torch import nn
    from torch_geometric.nn import SAGEConv  # type: ignore[import-not-found]

    HAS_PYG = True
except ImportError:
    HAS_PYG = False


if HAS_PYG:

    class FraudGraphSAGE(nn.Module):  # type: ignore[misc]
        """2-layer GraphSAGE encoder producing node-level fraud-ring probabilities."""

        def __init__(self, in_channels: int = 6, hidden_channels: int = 16) -> None:
            super().__init__()
            self.conv1 = SAGEConv(in_channels, hidden_channels)
            self.conv2 = SAGEConv(hidden_channels, 1)

        def forward(self, x: Any, edge_index: Any) -> Any:
            h = torch.relu(self.conv1(x, edge_index))
            return torch.sigmoid(self.conv2(h, edge_index)).squeeze(-1)


def score_with_graphsage(
    graph: nx.MultiDiGraph,
    node_ids: list[str],
    features: np.ndarray,
    target_entity_id: str,
) -> float:
    """Run deterministic 2-layer GraphSAGE inference when torch_geometric is installed."""
    if not HAS_PYG:
        raise RuntimeError("torch_geometric is not installed; install optional 'gnn' extra.")
    if target_entity_id not in node_ids:
        return 0.0

    torch.manual_seed(42)
    idx_map = {nid: i for i, nid in enumerate(node_ids)}
    edges_src: list[int] = []
    edges_dst: list[int] = []
    for u, v in graph.edges():
        if u in idx_map and v in idx_map:
            edges_src.append(idx_map[u])
            edges_dst.append(idx_map[v])

    if not edges_src:
        edge_index = torch.zeros((2, 0), dtype=torch.long)
    else:
        edge_index = torch.tensor([edges_src, edges_dst], dtype=torch.long)

    x = torch.tensor(features, dtype=torch.float32)
    model = FraudGraphSAGE(in_channels=features.shape[1], hidden_channels=16)
    model.eval()
    with torch.no_grad():
        scores = model(x, edge_index)
    return float(scores[idx_map[target_entity_id]].item())
