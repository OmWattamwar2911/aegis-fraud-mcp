"""Graph backend protocol for swappable NetworkX / Neo4j implementations."""

from __future__ import annotations

from datetime import datetime
from typing import Protocol, runtime_checkable

import networkx as nx

from aegis.contracts.mcp import KHopNeighborsOutput, ShortestPathOutput


@runtime_checkable
class GraphBackend(Protocol):
    """Temporal graph query interface."""

    def build_temporal_graph(self, as_of_timestamp: datetime) -> nx.MultiDiGraph:
        """Construct a point-in-time graph containing only entities/edges < as_of_timestamp."""
        ...

    def get_k_hop_neighbors(
        self,
        entity_id: str,
        as_of_timestamp: datetime,
        k: int = 2,
        edge_types: list[str] | None = None,
    ) -> KHopNeighborsOutput:
        """Return k-hop neighborhood strictly before as_of_timestamp."""
        ...

    def find_shortest_money_path(
        self,
        src_id: str,
        dst_id: str,
        as_of_timestamp: datetime,
        max_hops: int = 5,
    ) -> ShortestPathOutput:
        """Return shortest directed transaction path strictly before as_of_timestamp."""
        ...
