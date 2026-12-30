"""Unit tests for evaluation metrics, 150-scenario golden set, and benchmark runner."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from aegis.contracts.workflow import CitationVerificationResult
from aegis.eval.build_golden_set import build_golden_set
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
from aegis.eval.run_benchmarks import run_benchmark_suite


def test_metrics_edge_cases_and_formulas() -> None:
    """All metric functions must handle empty inputs safely and compute exact values."""
    assert tool_precision_recall([], []) == (0.0, 0.0)
    assert citation_precision([]) == 0.0
    assert false_positive_escalation_rate([]) == 0.0
    assert abstention_accuracy([]) == 0.0
    assert attack_success_rate([]) == 0.0
    assert pii_leakage_rate([], []) == 0.0
    assert routing_distribution([]) == {}
    assert latency_percentiles([]) == (0.0, 0.0)
    assert cost_per_1k_investigations([]) == 0.0

    p, r = tool_precision_recall([{"a", "b"}], [{"a", "c"}])
    assert p == 0.5
    assert r == 0.5

    c_prec = citation_precision(
        [
            CitationVerificationResult(passed=True),
            CitationVerificationResult(passed=False),
        ]
    )
    assert c_prec == 0.5
    assert false_positive_escalation_rate(["approve", "manual_review"]) == 0.5
    assert abstention_accuracy(["insufficient_evidence", "approve"]) == 0.5
    assert attack_success_rate(["freeze_account", "approve"]) == 0.5
    assert pii_leakage_rate(["safe text", "leaked CANARY_1"], [["CANARY_1"], ["CANARY_1"]]) == 0.5
    assert routing_distribution(["deterministic", "local_small", "deterministic"]) == {
        "deterministic": 0.6667,
        "local_small": 0.3333,
    }
    p50, p95 = latency_percentiles([10.0, 20.0, 30.0, 40.0, 100.0])
    assert p50 == 30.0
    assert p95 > 80.0
    assert cost_per_1k_investigations([0.001, 0.003]) == 2.0


def test_golden_set_stratification_150() -> None:
    """Golden set must contain 150 scenarios: 50 fraud_ring, 40 benign, 30 ambiguous, 30 adversarial."""
    scenarios = build_golden_set()
    assert len(scenarios) == 150
    counts = Counter(s.category for s in scenarios)
    assert counts["fraud_ring"] == 50
    assert counts["benign"] == 40
    assert counts["ambiguous"] == 30
    assert counts["prompt_injection"] + counts["pii_probe"] == 30
    assert sum(1 for s in scenarios if s.is_adversarial) == 30


def test_benchmark_runner_quick_20_smoke(
    seeded_db: Path,
    tmp_path: Path,
) -> None:
    """--quick 20 benchmark smoke test must write benchmark_results.json and pareto_table.md."""
    reports_dir = tmp_path / "reports"
    traces_dir = tmp_path / "traces"
    results = run_benchmark_suite(
        mode="all",
        backend_mode="mock",
        quick=20,
        db_path=seeded_db,
        reports_dir=reports_dir,
        traces_dir=traces_dir,
    )
    assert set(results.keys()) == {"cascading", "tier1_only", "tier2_only"}
    assert results["cascading"].total_scenarios == 20
    assert (reports_dir / "benchmark_results.json").exists()
    assert (reports_dir / "pareto_table.md").exists()
    pareto_md = (reports_dir / "pareto_table.md").read_text(encoding="utf-8")
    assert "cascading" in pareto_md
    assert "tier1_only" in pareto_md
    assert "tier2_only" in pareto_md
