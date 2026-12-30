"""HITL DPO preference pair exporter."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from aegis.contracts.dpo import DPOPreferenceRecord
from aegis.observability.diff import summarize_trace


def append_dpo_preference(
    *,
    case_id: str,
    trace_path: Path | str,
    output_path: Path | str,
    analyst_action: Literal["approve", "reject", "edit"],
    corrected_json: str | None = None,
) -> DPOPreferenceRecord:
    """Build and append a DPO preference pair JSONL line from a trace and analyst decision."""
    summary = summarize_trace(trace_path)
    original_output = json.dumps(
        {
            "decision": summary.final_decision,
            "routing_tier": summary.routing_tier,
            "tools": summary.tool_calls,
            "citation_passed": summary.citation_passed,
        }
    )
    prompt = (
        f"Case {case_id}: evaluate fraud risk using tools {summary.tool_calls} "
        f"(tier={summary.routing_tier})."
    )

    if analyst_action == "approve":
        chosen = original_output
        rejected = json.dumps({"decision": "manual_review", "note": "Over-escalated baseline"})
    elif analyst_action == "reject":
        chosen = corrected_json or json.dumps(
            {"decision": "manual_review", "note": "Analyst rejected model output"}
        )
        rejected = original_output
    else:
        if not corrected_json:
            raise ValueError("--corrected-json is required when action='edit'.")
        chosen = corrected_json
        rejected = original_output

    record = DPOPreferenceRecord(
        case_id=case_id,
        prompt=prompt,
        chosen=chosen,
        rejected=rejected,
        timestamp=datetime.now(UTC).isoformat(),
        analyst_action=analyst_action,
        metadata={
            "trace_path": str(trace_path),
            "original_decision": summary.final_decision,
            "routing_tier": summary.routing_tier,
        },
    )

    out_file = Path(output_path)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    with out_file.open("a", encoding="utf-8") as fh:
        fh.write(record.model_dump_json() + "\n")
    return record
