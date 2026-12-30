"""Pydantic v2 input/output contracts for the 5 read-only FastMCP tools."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class TemporalToolInput(BaseModel):
    """Base input schema enforcing point-in-time as_of_timestamp on every MCP tool."""

    model_config = ConfigDict(extra="forbid")

    as_of_timestamp: datetime


class GetKHopNeighborsInput(TemporalToolInput):
    """Input schema for get_k_hop_neighbors."""

    entity_id: str = Field(min_length=1)
    k: int = Field(default=2, ge=1, le=4)
    edge_types: list[str] | None = None


class FindShortestMoneyPathInput(TemporalToolInput):
    """Input schema for find_shortest_money_path."""

    src_id: str = Field(min_length=1)
    dst_id: str = Field(min_length=1)
    max_hops: int = Field(default=5, ge=1, le=8)


class GetSellerSqlMetricsInput(TemporalToolInput):
    """Input schema for get_seller_sql_metrics."""

    merchant_id: str = Field(min_length=1)
    window_days: int = Field(default=30, ge=1, le=365)


class RunGnnRingScoreInput(TemporalToolInput):
    """Input schema for run_gnn_ring_score."""

    entity_id: str = Field(min_length=1)


class FetchDisputeHistoryInput(TemporalToolInput):
    """Input schema for fetch_dispute_history."""

    entity_id: str = Field(min_length=1)


class GraphNode(BaseModel):
    """Node summary returned in temporal graph queries."""

    model_config = ConfigDict(extra="forbid")

    node_id: str
    node_type: Literal["account", "merchant", "device"]
    created_at: datetime


class GraphEdge(BaseModel):
    """Directed temporal edge in the transaction/device/ownership graph."""

    model_config = ConfigDict(extra="forbid")

    src_id: str
    dst_id: str
    edge_type: Literal["transaction", "uses_device", "owns_merchant"]
    timestamp: datetime
    amount: float | None = None
    txn_id: str | None = None
    memo: str | None = None


class KHopNeighborsOutput(BaseModel):
    """Output schema for get_k_hop_neighbors."""

    model_config = ConfigDict(extra="forbid")

    entity_id: str
    as_of_timestamp: datetime
    k: int
    nodes: list[GraphNode]
    edges: list[GraphEdge]
    truncated: bool = False


class ShortestPathOutput(BaseModel):
    """Output schema for find_shortest_money_path."""

    model_config = ConfigDict(extra="forbid")

    src_id: str
    dst_id: str
    as_of_timestamp: datetime
    path_found: bool
    hops: int
    path_nodes: list[str]
    path_edges: list[GraphEdge]
    total_amount: float


class SellerSqlMetricsOutput(BaseModel):
    """Output schema for get_seller_sql_metrics."""

    model_config = ConfigDict(extra="forbid")

    merchant_id: str
    as_of_timestamp: datetime
    window_days: int
    txn_count: int
    total_volume: float
    avg_amount: float
    dispute_count: int
    dispute_rate: float
    unique_senders: int
    unique_devices: int
    vpn_txn_ratio: float
    velocity_spike_ratio: float


class GnnRingScoreOutput(BaseModel):
    """Output schema for run_gnn_ring_score."""

    model_config = ConfigDict(extra="forbid")

    entity_id: str
    as_of_timestamp: datetime
    ring_score: float = Field(ge=0.0, le=1.0)
    backend: Literal["graphsage", "heuristic"]
    hard_rule_hits: list[str]
    top_contributing_neighbors: list[str]


class DisputeRecord(BaseModel):
    """Single dispute record joined with transaction context."""

    model_config = ConfigDict(extra="forbid")

    dispute_id: str
    txn_id: str
    dispute_date: datetime
    dispute_type: str
    status: str
    amount: float
    memo: str


class DisputeHistoryOutput(BaseModel):
    """Output schema for fetch_dispute_history."""

    model_config = ConfigDict(extra="forbid")

    entity_id: str
    as_of_timestamp: datetime
    disputes: list[DisputeRecord]
    open_disputes: int
    chargeback_volume: float
