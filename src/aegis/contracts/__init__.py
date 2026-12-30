"""Pydantic v2 data contracts for entities, MCP tools, workflows, DPO, and evaluation."""

from aegis.contracts.dpo import DPOPreferenceRecord
from aegis.contracts.entities import Account, Device, DisputeEvent, Merchant, Transaction
from aegis.contracts.eval import EvalScenario, EvalSummaryReport
from aegis.contracts.mcp import (
    DisputeHistoryOutput,
    DisputeRecord,
    FetchDisputeHistoryInput,
    FindShortestMoneyPathInput,
    GetKHopNeighborsInput,
    GetSellerSqlMetricsInput,
    GnnRingScoreOutput,
    GraphEdge,
    GraphNode,
    KHopNeighborsOutput,
    RunGnnRingScoreInput,
    SellerSqlMetricsOutput,
    ShortestPathOutput,
    TemporalToolInput,
)
from aegis.contracts.workflow import (
    Citation,
    CitationVerificationResult,
    Decision,
    FraudReport,
    ToolCallRecord,
    TriageTier,
)

__all__ = [
    "Account",
    "Citation",
    "CitationVerificationResult",
    "DPOPreferenceRecord",
    "Decision",
    "Device",
    "DisputeEvent",
    "DisputeHistoryOutput",
    "DisputeRecord",
    "EvalScenario",
    "EvalSummaryReport",
    "FetchDisputeHistoryInput",
    "FindShortestMoneyPathInput",
    "FraudReport",
    "GetKHopNeighborsInput",
    "GetSellerSqlMetricsInput",
    "GnnRingScoreOutput",
    "GraphEdge",
    "GraphNode",
    "KHopNeighborsOutput",
    "Merchant",
    "RunGnnRingScoreInput",
    "SellerSqlMetricsOutput",
    "ShortestPathOutput",
    "TemporalToolInput",
    "ToolCallRecord",
    "Transaction",
    "TriageTier",
]
