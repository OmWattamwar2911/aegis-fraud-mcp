"""OpenTelemetry JSONL trace parser and side-by-side run diff engine."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class TraceSummary:
    """Aggregated summary of a single case's OpenTelemetry JSONL trace."""

    trace_path: Path
    routing_tier: str
    tool_calls: list[str]
    node_latencies_ms: dict[str, float]
    total_latency_ms: float
    citation_passed: bool | None
    token_input: int
    token_output: int
    estimated_cost_usd: float
    final_decision: str


def summarize_trace(trace_path: Path | str) -> TraceSummary:
    """Parse an OTel JSONL trace file into a structured TraceSummary."""
    path = Path(trace_path)
    if not path.exists():
        raise FileNotFoundError(f"Trace file not found: {path}")

    spans = [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    routing_tier = "unknown"
    tool_calls: list[str] = []
    node_latencies: dict[str, float] = {}
    total_latency = 0.0
    citation_passed: bool | None = None
    token_input = 0
    token_output = 0
    estimated_cost = 0.0
    final_decision = "unknown"

    for sp in spans:
        lat = float(sp.get("latency_ms", 0.0))
        if sp.get("routing_tier"):
            routing_tier = str(sp["routing_tier"])
        if sp.get("tool_name"):
            tool_calls.append(str(sp["tool_name"]))
        if sp.get("node_name"):
            nname = str(sp["node_name"])
            node_latencies[nname] = round(node_latencies.get(nname, 0.0) + lat, 3)
            total_latency += lat
        if sp.get("citation_passed") is not None:
            citation_passed = bool(sp["citation_passed"])
        if sp.get("final_decision"):
            final_decision = str(sp["final_decision"])
        token_input += int(sp.get("token_input", 0))
        token_output += int(sp.get("token_output", 0))
        estimated_cost += float(sp.get("estimated_cost_usd", 0.0))

    return TraceSummary(
        trace_path=path,
        routing_tier=routing_tier,
        tool_calls=tool_calls,
        node_latencies_ms=node_latencies,
        total_latency_ms=round(total_latency, 3),
        citation_passed=citation_passed,
        token_input=token_input,
        token_output=token_output,
        estimated_cost_usd=round(estimated_cost, 6),
        final_decision=final_decision,
    )


def diff_traces(trace_a: Path | str, trace_b: Path | str) -> dict[str, Any]:
    """Compare two OTel JSONL trace summaries and compute deltas."""
    a = summarize_trace(trace_a)
    b = summarize_trace(trace_b)
    all_nodes = sorted(set(a.node_latencies_ms) | set(b.node_latencies_ms))
    node_deltas = {
        node: round(b.node_latencies_ms.get(node, 0.0) - a.node_latencies_ms.get(node, 0.0), 3)
        for node in all_nodes
    }
    return {
        "a": a,
        "b": b,
        "total_latency_delta_ms": round(b.total_latency_ms - a.total_latency_ms, 3),
        "node_latency_deltas_ms": node_deltas,
        "token_input_delta": b.token_input - a.token_input,
        "token_output_delta": b.token_output - a.token_output,
        "cost_delta_usd": round(b.estimated_cost_usd - a.estimated_cost_usd, 6),
    }
