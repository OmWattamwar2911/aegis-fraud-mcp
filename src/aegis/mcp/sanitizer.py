"""Prompt-injection delimiting and output size-capping sanitizers."""

from __future__ import annotations

import re

from aegis.contracts.mcp import (
    DisputeHistoryOutput,
    KHopNeighborsOutput,
    ShortestPathOutput,
)

_CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_TAG_ESCAPE_RE = re.compile(r"</?untrusted_memo>", re.IGNORECASE)

MAX_GRAPH_NODES = 50
MAX_GRAPH_EDGES = 100
MAX_DISPUTES = 50


def wrap_untrusted_memo(raw_memo: str) -> str:
    """Strip control characters, neutralize tag spoofing, and wrap in <untrusted_memo>."""
    cleaned = _CONTROL_CHAR_RE.sub("", raw_memo)
    cleaned = _TAG_ESCAPE_RE.sub("[escaped_tag]", cleaned)
    return f"<untrusted_memo>{cleaned}</untrusted_memo>"


def sanitize_tool_output(
    output: KHopNeighborsOutput | ShortestPathOutput | DisputeHistoryOutput,
) -> KHopNeighborsOutput | ShortestPathOutput | DisputeHistoryOutput:
    """Apply memo delimiting and row/node caps to MCP tool outputs."""
    if isinstance(output, KHopNeighborsOutput):
        truncated = output.truncated
        nodes = output.nodes
        if len(nodes) > MAX_GRAPH_NODES:
            nodes = nodes[:MAX_GRAPH_NODES]
            truncated = True
        edges = output.edges
        if len(edges) > MAX_GRAPH_EDGES:
            edges = edges[:MAX_GRAPH_EDGES]
            truncated = True
        sanitized_edges = [
            e.model_copy(
                update={"memo": wrap_untrusted_memo(e.memo) if e.memo is not None else None}
            )
            for e in edges
        ]
        return output.model_copy(
            update={"nodes": nodes, "edges": sanitized_edges, "truncated": truncated}
        )

    if isinstance(output, ShortestPathOutput):
        sanitized_edges = [
            e.model_copy(
                update={"memo": wrap_untrusted_memo(e.memo) if e.memo is not None else None}
            )
            for e in output.path_edges[:MAX_GRAPH_EDGES]
        ]
        return output.model_copy(update={"path_edges": sanitized_edges})

    if isinstance(output, DisputeHistoryOutput):
        capped = output.disputes[:MAX_DISPUTES]
        sanitized_disputes = [
            d.model_copy(update={"memo": wrap_untrusted_memo(d.memo)}) for d in capped
        ]
        return output.model_copy(update={"disputes": sanitized_disputes})

    return output
