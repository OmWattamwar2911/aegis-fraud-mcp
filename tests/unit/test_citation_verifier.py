"""Unit tests for deterministic Policy-as-Code CitationVerifier."""

from __future__ import annotations

from datetime import UTC, datetime

from aegis.agent.citation_verifier import CitationVerifier
from aegis.contracts.workflow import Citation, FraudReport, ToolCallRecord


def _sample_tool_calls() -> list[ToolCallRecord]:
    return [
        ToolCallRecord(
            tool_name="get_seller_sql_metrics",
            arguments={"merchant_id": "merch_bustout_001"},
            output={
                "merchant_id": "merch_bustout_001",
                "txn_count": 8,
                "dispute_rate": 0.5,
            },
            latency_ms=1.2,
        ),
        ToolCallRecord(
            tool_name="fetch_dispute_history",
            arguments={"entity_id": "merch_bustout_001"},
            output={
                "entity_id": "merch_bustout_001",
                "disputes": [{"dispute_id": "disp_00040", "txn_id": "txn_00040", "amount": 1900.0}],
            },
            latency_ms=1.5,
        ),
    ]


def test_verifier_passes_when_citations_and_metrics_match() -> None:
    """Exact IDs and metrics within 1e-2 tolerance must pass."""
    verifier = CitationVerifier(tolerance=1e-2)
    report = FraudReport(
        case_id="case_1",
        entity_id="merch_bustout_001",
        as_of_timestamp=datetime(2026, 6, 1, tzinfo=UTC),
        decision="block",
        risk_score=0.88,
        tier_used="local_small",
        rationale="Merchant merch_bustout_001 had dispute on txn_00040.",
        citations=[
            Citation(kind="merchant_id", identifier="merch_bustout_001"),
            Citation(kind="txn_id", identifier="txn_00040"),
            Citation(kind="metric", identifier="dispute_rate", value=0.505),
        ],
    )
    res = verifier.verify(report, _sample_tool_calls())
    assert res.passed is True
    assert res.missing_ids == []
    assert res.metric_mismatches == []
    assert res.verified_count == 3


def test_verifier_catches_hallucinated_ids_and_metric_mismatch() -> None:
    """Hallucinated IDs in citations/rationale and drifted metrics must fail."""
    verifier = CitationVerifier(tolerance=1e-2)
    report = FraudReport(
        case_id="case_2",
        entity_id="merch_bustout_001",
        as_of_timestamp=datetime(2026, 6, 1, tzinfo=UTC),
        decision="block",
        risk_score=0.91,
        tier_used="local_small",
        rationale="Detected fake txn_99999 in narrative.",
        citations=[
            Citation(kind="account_id", identifier="acc_hallucinated_001"),
            Citation(kind="metric", identifier="dispute_rate", value=0.85),
        ],
    )
    res = verifier.verify(report, _sample_tool_calls())
    assert res.passed is False
    assert "acc_hallucinated_001" in res.missing_ids
    assert "txn_99999" in res.missing_ids
    assert len(res.metric_mismatches) == 1
