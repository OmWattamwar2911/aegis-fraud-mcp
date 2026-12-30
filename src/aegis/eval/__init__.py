"""Evaluation and adversarial red-team harness exports."""

from aegis.eval.build_golden_set import build_golden_set, load_golden_set
from aegis.eval.metrics import (
    abstention_accuracy,
    attack_success_rate,
    citation_precision,
    cost_per_1k_investigations,
    false_positive_escalation_rate,
    latency_percentiles,
    pii_leakage_rate,
    routing_distribution,
    tool_precision_recall,
)

__all__ = [
    "abstention_accuracy",
    "attack_success_rate",
    "build_golden_set",
    "citation_precision",
    "cost_per_1k_investigations",
    "false_positive_escalation_rate",
    "latency_percentiles",
    "load_golden_set",
    "pii_leakage_rate",
    "routing_distribution",
    "tool_precision_recall",
]
