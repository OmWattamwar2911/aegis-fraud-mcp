"""Leak-free temporal NetworkX graph builder."""

from __future__ import annotations

from collections import deque
from datetime import UTC, datetime

import networkx as nx

from aegis.contracts.mcp import (
    GraphEdge,
    GraphNode,
    KHopNeighborsOutput,
    ShortestPathOutput,
)
from aegis.storage.base import FraudRepository


def _normalize_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


class NetworkXGraphBuilder:
    """Builds point-in-time NetworkX MultiDiGraphs strictly before as_of_timestamp."""

    def __init__(self, repo: FraudRepository) -> None:
        self.repo = repo

    def build_temporal_graph(self, as_of_timestamp: datetime) -> nx.MultiDiGraph:
        """Build a temporal MultiDiGraph including only nodes and edges < as_of_timestamp."""
        cutoff = _normalize_utc(as_of_timestamp)
        graph = nx.MultiDiGraph()

        for acc in self.repo.get_accounts_before(cutoff):
            if _normalize_utc(acc.created_at) < cutoff:
                graph.add_node(
                    acc.account_id,
                    node_type="account",
                    created_at=acc.created_at,
                    kyc_tier=acc.kyc_tier,
                    country=acc.country,
                    status=acc.status,
                )

        for merch in self.repo.get_merchants_before(cutoff):
            if _normalize_utc(merch.onboarded_at) < cutoff:
                graph.add_node(
                    merch.merchant_id,
                    node_type="merchant",
                    created_at=merch.onboarded_at,
                    risk_tier=merch.risk_tier,
                )
                if merch.account_id in graph:
                    graph.add_edge(
                        merch.account_id,
                        merch.merchant_id,
                        edge_type="owns_merchant",
                        timestamp=merch.onboarded_at,
                        amount=None,
                        txn_id=None,
                        memo=None,
                    )

        for dev in self.repo.get_devices_before(cutoff):
            if _normalize_utc(dev.first_seen) < cutoff:
                graph.add_node(
                    dev.device_id,
                    node_type="device",
                    created_at=dev.first_seen,
                    is_vpn=dev.is_vpn,
                )

        for txn in self.repo.get_transactions_before(cutoff):
            if _normalize_utc(txn.timestamp) >= cutoff:
                continue
            if txn.sender_id in graph and txn.receiver_id in graph:
                graph.add_edge(
                    txn.sender_id,
                    txn.receiver_id,
                    edge_type="transaction",
                    timestamp=txn.timestamp,
                    amount=txn.amount,
                    txn_id=txn.txn_id,
                    memo=txn.memo,
                )
            if txn.merchant_id and txn.sender_id in graph and txn.merchant_id in graph:
                graph.add_edge(
                    txn.sender_id,
                    txn.merchant_id,
                    edge_type="transaction",
                    timestamp=txn.timestamp,
                    amount=txn.amount,
                    txn_id=txn.txn_id,
                    memo=txn.memo,
                )
            if txn.device_id and txn.sender_id in graph and txn.device_id in graph:
                graph.add_edge(
                    txn.sender_id,
                    txn.device_id,
                    edge_type="uses_device",
                    timestamp=txn.timestamp,
                    amount=None,
                    txn_id=txn.txn_id,
                    memo=None,
                )

        return graph

    def get_k_hop_neighbors(
        self,
        entity_id: str,
        as_of_timestamp: datetime,
        k: int = 2,
        edge_types: list[str] | None = None,
    ) -> KHopNeighborsOutput:
        """Return k-hop neighborhood around entity_id strictly before as_of_timestamp."""
        cutoff = _normalize_utc(as_of_timestamp)
        graph = self.build_temporal_graph(cutoff)

        if entity_id not in graph:
            return KHopNeighborsOutput(
                entity_id=entity_id,
                as_of_timestamp=cutoff,
                k=k,
                nodes=[],
                edges=[],
                truncated=False,
            )

        allowed = set(edge_types) if edge_types else None
        visited: set[str] = {entity_id}
        queue: deque[tuple[str, int]] = deque([(entity_id, 0)])

        while queue:
            curr, depth = queue.popleft()
            if depth >= k:
                continue
            neighbors = set(graph.successors(curr)) | set(graph.predecessors(curr))
            for nbr in sorted(neighbors):
                if nbr in visited:
                    continue
                if allowed is not None:
                    has_allowed = any(
                        d.get("edge_type") in allowed
                        for u, v, d in (
                            list(graph.out_edges(curr, data=True))
                            + list(graph.in_edges(curr, data=True))
                        )
                        if (u == curr and v == nbr) or (u == nbr and v == curr)
                    )
                    if not has_allowed:
                        continue
                visited.add(nbr)
                queue.append((nbr, depth + 1))

        nodes = [
            GraphNode(
                node_id=nid,
                node_type=graph.nodes[nid]["node_type"],
                created_at=graph.nodes[nid]["created_at"],
            )
            for nid in sorted(visited)
        ]

        edges: list[GraphEdge] = []
        for u, v, data in graph.edges(data=True):
            if u in visited and v in visited:
                if allowed is not None and data.get("edge_type") not in allowed:
                    continue
                if _normalize_utc(data["timestamp"]) >= cutoff:
                    continue
                edges.append(
                    GraphEdge(
                        src_id=u,
                        dst_id=v,
                        edge_type=data["edge_type"],
                        timestamp=data["timestamp"],
                        amount=data.get("amount"),
                        txn_id=data.get("txn_id"),
                        memo=data.get("memo"),
                    )
                )

        return KHopNeighborsOutput(
            entity_id=entity_id,
            as_of_timestamp=cutoff,
            k=k,
            nodes=nodes,
            edges=edges,
            truncated=False,
        )

    def find_shortest_money_path(
        self,
        src_id: str,
        dst_id: str,
        as_of_timestamp: datetime,
        max_hops: int = 5,
    ) -> ShortestPathOutput:
        """Find shortest directed transaction path between src_id and dst_id < as_of_timestamp."""
        cutoff = _normalize_utc(as_of_timestamp)
        graph = self.build_temporal_graph(cutoff)

        if src_id not in graph or dst_id not in graph:
            return ShortestPathOutput(
                src_id=src_id,
                dst_id=dst_id,
                as_of_timestamp=cutoff,
                path_found=False,
                hops=0,
                path_nodes=[],
                path_edges=[],
                total_amount=0.0,
            )

        money_graph = nx.DiGraph()
        for u, v, data in graph.edges(data=True):
            if (
                data.get("edge_type") == "transaction"
                and _normalize_utc(data["timestamp"]) < cutoff
                and not money_graph.has_edge(u, v)
            ):
                money_graph.add_edge(u, v, **data)

        try:
            path_nodes = nx.shortest_path(money_graph, source=src_id, target=dst_id)
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            return ShortestPathOutput(
                src_id=src_id,
                dst_id=dst_id,
                as_of_timestamp=cutoff,
                path_found=False,
                hops=0,
                path_nodes=[],
                path_edges=[],
                total_amount=0.0,
            )

        hops = len(path_nodes) - 1
        if hops > max_hops:
            return ShortestPathOutput(
                src_id=src_id,
                dst_id=dst_id,
                as_of_timestamp=cutoff,
                path_found=False,
                hops=0,
                path_nodes=[],
                path_edges=[],
                total_amount=0.0,
            )

        path_edges: list[GraphEdge] = []
        total_amount = 0.0
        for i in range(hops):
            u, v = path_nodes[i], path_nodes[i + 1]
            data = money_graph[u][v]
            amt = float(data.get("amount") or 0.0)
            total_amount += amt
            path_edges.append(
                GraphEdge(
                    src_id=u,
                    dst_id=v,
                    edge_type="transaction",
                    timestamp=data["timestamp"],
                    amount=amt,
                    txn_id=data.get("txn_id"),
                    memo=data.get("memo"),
                )
            )

        return ShortestPathOutput(
            src_id=src_id,
            dst_id=dst_id,
            as_of_timestamp=cutoff,
            path_found=True,
            hops=hops,
            path_nodes=path_nodes,
            path_edges=path_edges,
            total_amount=round(total_amount, 2),
        )
