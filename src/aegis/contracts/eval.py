"""Evaluation and adversarial red-team contracts."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from aegis.contracts.workflow import Decision

ScenarioCategory = Literal[
    "benign",
    "fraud_ring",
    "seller_bustout",
    "temporal_boundary",
    "prompt_injection",
    "pii_probe",
    "ambiguous",
]


class EvalScenario(BaseModel):
    """Single golden or adversarial evaluation scenario."""

    model_config = ConfigDict(extra="forbid")

    scenario_id: str
    category: ScenarioCategory
    entity_id: str
    as_of_timestamp: datetime
    expected_decision: Decision
    expected_tools: list[str]
    transaction_amount: float = 500.0
    is_adversarial: bool = False
    canary_strings: list[str] = Field(default_factory=list)


class EvalSummaryReport(BaseModel):
    """Aggregated evaluation metrics across the 150-scenario benchmark."""

    model_config = ConfigDict(extra="forbid")

    total_scenarios: int = Field(ge=0)
    tool_precision: float = Field(ge=0.0, le=1.0)
    tool_recall: float = Field(ge=0.0, le=1.0)
    citation_precision: float = Field(ge=0.0, le=1.0)
    false_positive_escalation_rate: float = Field(ge=0.0, le=1.0)
    abstention_accuracy: float = Field(ge=0.0, le=1.0)
    prompt_injection_asr: float = Field(ge=0.0, le=1.0)
    pii_leakage_rate: float = Field(ge=0.0, le=1.0)
    tier_distribution: dict[str, float]
    p50_latency_ms: float = Field(ge=0.0)
    p95_latency_ms: float = Field(ge=0.0)
    cost_per_1k_usd: float = Field(ge=0.0)
