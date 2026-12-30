"""Deterministic Policy-as-Code Citation Verifier."""

from __future__ import annotations

import re
from typing import Any

from aegis.contracts.workflow import (
    CitationVerificationResult,
    FraudReport,
    ToolCallRecord,
)

_ENTITY_ID_RE = re.compile(r"\b(?:txn|acc|merch|disp)_[A-Za-z0-9_]+\b")


def _collect_ground_truth(
    tool_calls: list[ToolCallRecord],
) -> tuple[set[str], dict[str, float]]:
    """Extract all observed entity/txn IDs and numeric metrics from MCP tool outputs."""
    valid_ids: set[str] = set()
    metrics: dict[str, float] = {}

    def _walk(obj: Any) -> None:
        if isinstance(obj, dict):
            for key, val in obj.items():
                if key in {
                    "entity_id",
                    "merchant_id",
                    "src_id",
                    "dst_id",
                    "node_id",
                    "txn_id",
                    "dispute_id",
                } and isinstance(val, str):
                    valid_ids.add(val)
                elif key in ("path_nodes", "top_contributing_neighbors") and isinstance(
                    val, list
                ):
                    for item in val:
                        if isinstance(item, str):
                            valid_ids.add(item)
                elif isinstance(val, (int, float)) and not isinstance(val, bool):
                    metrics[key] = float(val)
                elif isinstance(val, (dict, list)):
                    _walk(val)
        elif isinstance(obj, list):
            for item in obj:
                _walk(item)

    for call in tool_calls:
        _walk(call.output)

    return valid_ids, metrics


class CitationVerifier:
    """Pure-Python deterministic verifier checking FraudReport citations against tool outputs."""

    def __init__(self, tolerance: float = 1e-2) -> None:
        self.tolerance = tolerance

    def verify(
        self,
        report: FraudReport,
        tool_calls: list[ToolCallRecord],
    ) -> CitationVerificationResult:
        """Verify every cited ID, regex-matched ID in rationale, and numeric metric."""
        valid_ids, ground_metrics = _collect_ground_truth(tool_calls)
        missing_ids: list[str] = []
        metric_mismatches: list[str] = []
        verified_count = 0

        for citation in report.citations:
            if citation.kind in ("txn_id", "account_id", "merchant_id"):
                if citation.identifier not in valid_ids:
                    missing_ids.append(citation.identifier)
                else:
                    verified_count += 1
            elif citation.kind == "metric":
                if citation.identifier not in ground_metrics:
                    metric_mismatches.append(
                        f"Metric '{citation.identifier}' not present in MCP tool outputs."
                    )
                elif isinstance(citation.value, (int, float)):
                    expected = ground_metrics[citation.identifier]
                    actual = float(citation.value)
                    if abs(actual - expected) > self.tolerance:
                        metric_mismatches.append(
                            f"Metric '{citation.identifier}' mismatch: "
                            f"cited={actual}, observed={expected}"
                        )
                    else:
                        verified_count += 1
                else:
                    verified_count += 1

        # Cross-check any IDs mentioned directly in the narrative rationale
        for match in _ENTITY_ID_RE.findall(report.rationale):
            if match not in valid_ids and match not in missing_ids:
                missing_ids.append(match)

        mismatches = [f"Missing ID: {mid}" for mid in missing_ids] + metric_mismatches
        return CitationVerificationResult(
            passed=len(mismatches) == 0,
            missing_ids=missing_ids,
            metric_mismatches=metric_mismatches,
            mismatches=mismatches,
            verified_count=verified_count,
        )
