"""Neo4j graph backend stub implementing GraphBackend."""

from __future__ import annotations

from datetime import datetime

import networkx as nx

from aegis.contracts.mcp import KHopNeighborsOutput, ShortestPathOutput


class Neo4jGraphStub:
    """Placeholder Neo4j adapter matching GraphBackend."""

    def __init__(self, uri: str) -> None:
        self.uri = uri

    def _not_configured(self) -> RuntimeError:
        return RuntimeError(
            "Neo4jGraphStub is a swappable stub. Install optional 'neo4j' extra "
            "and configure AEGIS_NEO4J_URI to enable Neo4j execution."
        )

    def build_temporal_graph(self, as_of_timestamp: datetime) -> nx.MultiDiGraph:
        """Construct a point-in-time graph containing only entities/edges < as_of_timestamp."""
        raise self._not_configured()

    def get_k_hop_neighbors(
        self,
        entity_id: str,
        as_of_timestamp: datetime,
        k: int = 2,
        edge_types: list[str] | None = None,
    ) -> KHopNeighborsOutput:
        """Return k-hop neighborhood strictly before as_of_timestamp."""
        raise self._not_configured()

    def find_shortest_money_path(
        self,
        src_id: str,
        dst_id: str,
        as_of_timestamp: datetime,
        max_hops: int = 5,
    ) -> ShortestPathOutput:
        """Return shortest directed transaction path strictly before as_of_timestamp."""
        raise self._not_configured()
