"""Read-only FastMCP server exposing the 5 temporal fraud-investigation tools."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP

from aegis.contracts.mcp import (
    DisputeHistoryOutput,
    FetchDisputeHistoryInput,
    FindShortestMoneyPathInput,
    GetKHopNeighborsInput,
    GetSellerSqlMetricsInput,
    GnnRingScoreOutput,
    KHopNeighborsOutput,
    RunGnnRingScoreInput,
    SellerSqlMetricsOutput,
    ShortestPathOutput,
)
from aegis.gnn.scorer import RingScorer
from aegis.graph.networkx_builder import NetworkXGraphBuilder
from aegis.mcp.sanitizer import sanitize_tool_output
from aegis.storage.sqlite_repo import SQLiteRepository


class AegisToolExecutor:
    """Validated, read-only, memo-sanitized executor for all 5 MCP tools."""

    def __init__(self, db_path: Path | str) -> None:
        self.repo = SQLiteRepository(db_path)
        self.graph_builder = NetworkXGraphBuilder(self.repo)
        self.scorer = RingScorer(repo=self.repo, graph_backend=self.graph_builder)

    def get_k_hop_neighbors(
        self,
        entity_id: str,
        as_of_timestamp: datetime,
        k: int = 2,
        edge_types: list[str] | None = None,
    ) -> KHopNeighborsOutput:
        """Return k-hop temporal neighbors strictly before as_of_timestamp."""
        validated = GetKHopNeighborsInput(
            entity_id=entity_id,
            as_of_timestamp=as_of_timestamp,
            k=k,
            edge_types=edge_types,
        )
        raw = self.graph_builder.get_k_hop_neighbors(
            entity_id=validated.entity_id,
            as_of_timestamp=validated.as_of_timestamp,
            k=validated.k,
            edge_types=validated.edge_types,
        )
        sanitized = sanitize_tool_output(raw)
        assert isinstance(sanitized, KHopNeighborsOutput)
        return sanitized

    def find_shortest_money_path(
        self,
        src_id: str,
        dst_id: str,
        as_of_timestamp: datetime,
        max_hops: int = 5,
    ) -> ShortestPathOutput:
        """Find shortest directed transaction path strictly before as_of_timestamp."""
        validated = FindShortestMoneyPathInput(
            src_id=src_id,
            dst_id=dst_id,
            as_of_timestamp=as_of_timestamp,
            max_hops=max_hops,
        )
        raw = self.graph_builder.find_shortest_money_path(
            src_id=validated.src_id,
            dst_id=validated.dst_id,
            as_of_timestamp=validated.as_of_timestamp,
            max_hops=validated.max_hops,
        )
        sanitized = sanitize_tool_output(raw)
        assert isinstance(sanitized, ShortestPathOutput)
        return sanitized

    def get_seller_sql_metrics(
        self,
        merchant_id: str,
        as_of_timestamp: datetime,
        window_days: int = 30,
    ) -> SellerSqlMetricsOutput:
        """Compute leak-free temporal seller SQL metrics."""
        validated = GetSellerSqlMetricsInput(
            merchant_id=merchant_id,
            as_of_timestamp=as_of_timestamp,
            window_days=window_days,
        )
        return self.repo.get_seller_sql_metrics(
            merchant_id=validated.merchant_id,
            as_of_timestamp=validated.as_of_timestamp,
            window_days=validated.window_days,
        )

    def run_gnn_ring_score(
        self,
        entity_id: str,
        as_of_timestamp: datetime,
    ) -> GnnRingScoreOutput:
        """Score an entity using GraphSAGE or deterministic heuristic fallback."""
        validated = RunGnnRingScoreInput(
            entity_id=entity_id,
            as_of_timestamp=as_of_timestamp,
        )
        return self.scorer.score_entity(
            entity_id=validated.entity_id,
            as_of_timestamp=validated.as_of_timestamp,
        )

    def fetch_dispute_history(
        self,
        entity_id: str,
        as_of_timestamp: datetime,
    ) -> DisputeHistoryOutput:
        """Fetch dispute history strictly before as_of_timestamp with memo sanitization."""
        validated = FetchDisputeHistoryInput(
            entity_id=entity_id,
            as_of_timestamp=as_of_timestamp,
        )
        disputes = self.repo.get_disputes_before(
            as_of_timestamp=validated.as_of_timestamp,
            entity_id=validated.entity_id,
        )
        open_disputes = sum(1 for d in disputes if d.status == "open")
        chargeback_volume = round(
            sum(d.amount for d in disputes if d.dispute_type == "chargeback"), 2
        )
        raw = DisputeHistoryOutput(
            entity_id=validated.entity_id,
            as_of_timestamp=validated.as_of_timestamp,
            disputes=disputes,
            open_disputes=open_disputes,
            chargeback_volume=chargeback_volume,
        )
        sanitized = sanitize_tool_output(raw)
        assert isinstance(sanitized, DisputeHistoryOutput)
        return sanitized


def create_mcp_server(db_path: Path | str) -> FastMCP:
    """Create a read-only FastMCP server exposing the 5 temporal fraud tools."""
    mcp = FastMCP("aegis-fraud-mcp")
    executor = AegisToolExecutor(db_path=db_path)

    @mcp.tool()
    def get_k_hop_neighbors(
        entity_id: str,
        as_of_timestamp: datetime,
        k: int = 2,
        edge_types: list[str] | None = None,
    ) -> dict[str, Any]:
        """Get k-hop temporal neighborhood around an entity strictly before as_of_timestamp."""
        return executor.get_k_hop_neighbors(
            entity_id=entity_id,
            as_of_timestamp=as_of_timestamp,
            k=k,
            edge_types=edge_types,
        ).model_dump(mode="json")

    @mcp.tool()
    def find_shortest_money_path(
        src_id: str,
        dst_id: str,
        as_of_timestamp: datetime,
        max_hops: int = 5,
    ) -> dict[str, Any]:
        """Find shortest directed transaction path strictly before as_of_timestamp."""
        return executor.find_shortest_money_path(
            src_id=src_id,
            dst_id=dst_id,
            as_of_timestamp=as_of_timestamp,
            max_hops=max_hops,
        ).model_dump(mode="json")

    @mcp.tool()
    def get_seller_sql_metrics(
        merchant_id: str,
        as_of_timestamp: datetime,
        window_days: int = 30,
    ) -> dict[str, Any]:
        """Compute leak-free temporal SQL metrics for a merchant."""
        return executor.get_seller_sql_metrics(
            merchant_id=merchant_id,
            as_of_timestamp=as_of_timestamp,
            window_days=window_days,
        ).model_dump(mode="json")

    @mcp.tool()
    def run_gnn_ring_score(
        entity_id: str,
        as_of_timestamp: datetime,
    ) -> dict[str, Any]:
        """Run GraphSAGE / heuristic ring-score inference for an entity."""
        return executor.run_gnn_ring_score(
            entity_id=entity_id,
            as_of_timestamp=as_of_timestamp,
        ).model_dump(mode="json")

    @mcp.tool()
    def fetch_dispute_history(
        entity_id: str,
        as_of_timestamp: datetime,
    ) -> dict[str, Any]:
        """Fetch dispute history for an entity strictly before as_of_timestamp."""
        return executor.fetch_dispute_history(
            entity_id=entity_id,
            as_of_timestamp=as_of_timestamp,
        ).model_dump(mode="json")

    return mcp
