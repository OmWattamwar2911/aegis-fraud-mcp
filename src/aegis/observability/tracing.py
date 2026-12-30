"""OpenTelemetry custom JSONL SpanExporter writing per-case trace files."""

from __future__ import annotations

import json
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor, SpanExporter, SpanExportResult
from opentelemetry.trace import Span, StatusCode


class JsonlSpanExporter(SpanExporter):
    """Exports OpenTelemetry spans to traces/<run_id>/<case_id>.jsonl."""

    def __init__(self, traces_dir: Path | str = Path("traces")) -> None:
        self.traces_dir = Path(traces_dir)

    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        """Append each span as a JSONL record in traces/<run_id>/<case_id>.jsonl."""
        try:
            for span in spans:
                attrs = dict(span.attributes or {})
                run_id = str(attrs.get("run_id", "default_run"))
                case_id = str(attrs.get("case_id", "default_case"))
                target_file = self.traces_dir / run_id / f"{case_id}.jsonl"
                target_file.parent.mkdir(parents=True, exist_ok=True)

                start_ns = span.start_time or 0
                end_ns = span.end_time or start_ns
                latency_ms = round((end_ns - start_ns) / 1_000_000.0, 3)

                ctx = span.get_span_context()
                record: dict[str, Any] = {
                    "trace_id": format(ctx.trace_id, "032x") if ctx else "",
                    "span_id": format(ctx.span_id, "016x") if ctx else "",
                    "parent_span_id": (
                        format(span.parent.span_id, "016x") if span.parent else None
                    ),
                    "name": span.name,
                    "node_name": attrs.get("node_name"),
                    "tool_name": attrs.get("tool_name"),
                    "entity_id": attrs.get("entity_id"),
                    "as_of_timestamp": attrs.get("as_of_timestamp"),
                    "latency_ms": latency_ms,
                    "routing_tier": attrs.get("routing_tier"),
                    "token_input": int(attrs.get("token_input", 0)),
                    "token_output": int(attrs.get("token_output", 0)),
                    "estimated_cost_usd": float(attrs.get("estimated_cost_usd", 0.0)),
                    "citation_passed": attrs.get("citation_passed"),
                    "final_decision": attrs.get("final_decision"),
                    "status": span.status.status_code.name,
                    "error": span.status.description or attrs.get("error"),
                    "timestamp": datetime.now(UTC).isoformat(),
                }
                with target_file.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps(record) + "\n")
            return SpanExportResult.SUCCESS
        except (OSError, TypeError, ValueError):
            return SpanExportResult.FAILURE

    def shutdown(self) -> None:
        """No-op shutdown for synchronous file-appending exporter."""
        return


class CaseTracer:
    """Scoped OpenTelemetry tracer for a single investigation run and case."""

    def __init__(
        self,
        run_id: str,
        case_id: str,
        entity_id: str,
        as_of_timestamp: datetime,
        traces_dir: Path | str = Path("traces"),
    ) -> None:
        self.run_id = run_id
        self.case_id = case_id
        self.entity_id = entity_id
        self.as_of_timestamp = as_of_timestamp.isoformat()
        self.traces_dir = Path(traces_dir)
        self.exporter = JsonlSpanExporter(self.traces_dir)
        self.provider = TracerProvider()
        self.provider.add_span_processor(SimpleSpanProcessor(self.exporter))
        self.tracer = self.provider.get_tracer("aegis.agent")

    @property
    def trace_path(self) -> Path:
        """Return the JSONL trace file path for this run and case."""
        return self.traces_dir / self.run_id / f"{self.case_id}.jsonl"

    @contextmanager
    def span(
        self,
        name: str,
        *,
        node_name: str | None = None,
        tool_name: str | None = None,
        routing_tier: str | None = None,
    ) -> Iterator[Span]:
        """Context manager recording a span with standard aegis attributes."""
        with self.tracer.start_as_current_span(name) as otel_span:
            otel_span.set_attribute("run_id", self.run_id)
            otel_span.set_attribute("case_id", self.case_id)
            otel_span.set_attribute("entity_id", self.entity_id)
            otel_span.set_attribute("as_of_timestamp", self.as_of_timestamp)
            if node_name is not None:
                otel_span.set_attribute("node_name", node_name)
            if tool_name is not None:
                otel_span.set_attribute("tool_name", tool_name)
            if routing_tier is not None:
                otel_span.set_attribute("routing_tier", routing_tier)
            try:
                yield otel_span
                otel_span.set_status(StatusCode.OK)
            except Exception as exc:
                otel_span.set_attribute("error", str(exc))
                otel_span.set_status(StatusCode.ERROR, str(exc))
                raise

    def close(self) -> None:
        """Flush and shut down the tracer provider."""
        self.provider.shutdown()
