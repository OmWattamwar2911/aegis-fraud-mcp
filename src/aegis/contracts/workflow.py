"""Workflow, triage, report, and citation verification contracts."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

TriageTier = Literal["deterministic", "local_small", "frontier_api"]
Decision = Literal[
    "approve",
    "block",
    "freeze_account",
    "manual_review",
    "insufficient_evidence",
]


class Citation(BaseModel):
    """A single verifiable evidence citation inside a FraudReport."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["txn_id", "account_id", "merchant_id", "metric"]
    identifier: str
    value: float | str | None = None


class FraudReport(BaseModel):
    """Structured investigation report produced by Tier 0/1/2 resolution."""

    model_config = ConfigDict(extra="forbid")

    case_id: str
    entity_id: str
    as_of_timestamp: datetime
    decision: Decision
    risk_score: float = Field(ge=0.0, le=1.0)
    tier_used: TriageTier
    rationale: str
    citations: list[Citation]
    hard_rule_hits: list[str] = Field(default_factory=list)


class CitationVerificationResult(BaseModel):
    """Deterministic Policy-as-Code verification outcome."""

    model_config = ConfigDict(extra="forbid")

    passed: bool
    missing_ids: list[str] = Field(default_factory=list)
    metric_mismatches: list[str] = Field(default_factory=list)
    mismatches: list[str] = Field(default_factory=list)
    verified_count: int = 0


class ToolCallRecord(BaseModel):
    """Captured MCP tool invocation and exact output for citation verification."""

    model_config = ConfigDict(extra="forbid")

    tool_name: str
    arguments: dict[str, Any]
    output: dict[str, Any]
    latency_ms: float = Field(ge=0.0)
