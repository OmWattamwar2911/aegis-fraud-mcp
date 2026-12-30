"""Typer + Rich CLI entry point for aegis-fraud-mcp (`python -m aegis.cli`)."""

from __future__ import annotations

import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

import typer
from rich.console import Console
from rich.table import Table

from aegis.agent.workflow import InvestigationRunner
from aegis.config import AegisSettings, get_settings
from aegis.hitl.dpo_export import append_dpo_preference
from aegis.hitl.drift_replay import run_drift_replay
from aegis.observability.diff import diff_traces

app = typer.Typer(
    name="aegis",
    help="Autonomous multi-agent fraud ring and seller-risk investigator.",
    no_args_is_help=True,
)
console = Console()


def _parse_iso_datetime(raw: str) -> datetime:
    dt = datetime.fromisoformat(raw.strip())
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _resolve_settings(
    backend_mode: Literal["mock", "ollama", "api"],
    db_path: Path,
) -> AegisSettings:
    base = get_settings()
    llm_mode: Literal["mock", "ollama", "openai_compat", "anthropic"]
    if backend_mode == "api":
        llm_mode = "openai_compat"
    elif backend_mode == "ollama":
        llm_mode = "ollama"
    else:
        llm_mode = "mock"
    return base.model_copy(update={"llm_mode": llm_mode, "db_path": db_path})


@app.command()
def investigate(
    entity_id: str = typer.Option(..., "--entity-id", help="Target account or merchant ID."),
    as_of: str = typer.Option(..., "--as-of", help="Point-in-time ISO-8601 cutoff."),
    amount: float = typer.Option(500.0, "--amount", help="Transaction amount in USD."),
    mode: Literal["cascading", "tier1_only", "tier2_only"] = typer.Option(
        "cascading", "--mode", help="Triage routing mode."
    ),
    backend_mode: Literal["mock", "ollama", "api"] = typer.Option(
        "mock", "--backend-mode", help="LLM backend mode."
    ),
    run_id: str | None = typer.Option(None, "--run-id", help="Optional run identifier."),
    db_path: Path = typer.Option(
        Path("data/aegis_fraud.db"), "--db-path", help="SQLite database path."
    ),
) -> None:
    """Run a point-in-time fraud investigation for an entity."""
    cutoff = _parse_iso_datetime(as_of)
    rid = run_id or uuid.uuid4().hex[:12]
    case_id = f"case_{entity_id}"
    settings = _resolve_settings(backend_mode, db_path)
    runner = InvestigationRunner(db_path=db_path, settings=settings)

    t0 = time.perf_counter()
    state = runner.run(
        entity_id=entity_id,
        as_of_timestamp=cutoff,
        case_id=case_id,
        run_id=rid,
        transaction_amount=amount,
        triage_mode=mode,
    )
    latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    verif = state.get("verification_result")
    citation_status = "PASS" if (verif and verif.passed) else "FAIL"
    trace_path = settings.traces_dir / rid / f"{case_id}.jsonl"

    table = Table(title=f"Aegis Investigation: {entity_id}")
    table.add_column("Field", style="cyan")
    table.add_column("Value", style="white")
    table.add_row("Decision", str(state.get("final_decision", "manual_review")))
    table.add_row("Risk Score", f"{float(state.get('ring_score', 0.0)):.4f}")
    table.add_row("Routing Tier", str(state.get("tier", "unknown")))
    table.add_row("Citation Status", citation_status)
    table.add_row("Latency (ms)", f"{latency_ms:.2f}")
    table.add_row("Estimated Cost (USD)", f"${float(state.get('total_cost_usd', 0.0)):.6f}")
    table.add_row("OTel Trace", str(trace_path))
    console.print(table)


@app.command()
def diff(
    trace_a: Path = typer.Option(..., "--trace-a", help="First OTel JSONL trace file."),
    trace_b: Path = typer.Option(..., "--trace-b", help="Second OTel JSONL trace file."),
) -> None:
    """Compare two OpenTelemetry JSONL traces side-by-side."""
    cmp = diff_traces(trace_a, trace_b)
    a = cmp["a"]
    b = cmp["b"]

    table = Table(title="Aegis Trace Diff")
    table.add_column("Metric", style="cyan")
    table.add_column("Trace A", style="white")
    table.add_column("Trace B", style="white")
    table.add_column("Delta", style="yellow")

    table.add_row("Routing Tier", a.routing_tier, b.routing_tier, "-")
    table.add_row("Final Decision", a.final_decision, b.final_decision, "-")
    table.add_row("Citation Passed", str(a.citation_passed), str(b.citation_passed), "-")
    table.add_row("Tools Called", ", ".join(a.tool_calls), ", ".join(b.tool_calls), "-")
    table.add_row(
        "Total Latency (ms)",
        f"{a.total_latency_ms:.2f}",
        f"{b.total_latency_ms:.2f}",
        f"{cmp['total_latency_delta_ms']:+.2f}",
    )
    table.add_row(
        "Tokens (in/out)",
        f"{a.token_input}/{a.token_output}",
        f"{b.token_input}/{b.token_output}",
        f"{cmp['token_input_delta']:+d}/{cmp['token_output_delta']:+d}",
    )
    table.add_row(
        "Estimated Cost (USD)",
        f"${a.estimated_cost_usd:.6f}",
        f"${b.estimated_cost_usd:.6f}",
        f"${cmp['cost_delta_usd']:+.6f}",
    )
    for node_name, delta in cmp["node_latency_deltas_ms"].items():
        table.add_row(
            f"Node: {node_name} (ms)",
            f"{a.node_latencies_ms.get(node_name, 0.0):.2f}",
            f"{b.node_latencies_ms.get(node_name, 0.0):.2f}",
            f"{delta:+.2f}",
        )
    console.print(table)


@app.command()
def review(
    case_id: str = typer.Option(..., "--case-id", help="Case ID to review."),
    trace: Path = typer.Option(..., "--trace", help="Path to OTel JSONL trace file."),
    output: Path = typer.Option(
        Path("data/dpo_feedback/preferences.jsonl"),
        "--output",
        help="Output JSONL path for DPO preference pairs.",
    ),
    non_interactive: bool = typer.Option(
        False, "--non-interactive", help="Skip interactive prompts."
    ),
    action: Literal["approve", "reject", "edit"] = typer.Option(
        "approve", "--action", help="Analyst feedback action."
    ),
    corrected_json: str | None = typer.Option(
        None, "--corrected-json", help="Corrected JSON payload when action is edit/reject."
    ),
) -> None:
    """Record HITL analyst feedback as a DPO preference pair."""
    chosen_action = action
    chosen_correction = corrected_json
    if not non_interactive:
        chosen_action_raw = typer.prompt("Analyst action (approve/reject/edit)", default=action)
        if chosen_action_raw not in ("approve", "reject", "edit"):
            raise typer.BadParameter("Action must be approve, reject, or edit.")
        chosen_action = chosen_action_raw  # type: ignore[assignment]
        if chosen_action == "edit" and not chosen_correction:
            chosen_correction = typer.prompt("Enter corrected JSON")

    rec = append_dpo_preference(
        case_id=case_id,
        trace_path=trace,
        output_path=output,
        analyst_action=chosen_action,
        corrected_json=chosen_correction,
    )
    console.print(f"[green]Recorded DPO preference for {rec.case_id} -> {output}[/green]")


@app.command("drift-replay")
def drift_replay(
    entity_id: str = typer.Option(..., "--entity-id", help="Target entity ID."),
    timestamps: str = typer.Option(
        ..., "--timestamps", help="Comma-separated ISO-8601 timestamps."
    ),
    mode: Literal["cascading", "tier1_only", "tier2_only"] = typer.Option(
        "cascading", "--mode", help="Triage routing mode."
    ),
    backend_mode: Literal["mock", "ollama", "api"] = typer.Option(
        "mock", "--backend-mode", help="LLM backend mode."
    ),
    db_path: Path = typer.Option(
        Path("data/aegis_fraud.db"), "--db-path", help="SQLite database path."
    ),
) -> None:
    """Replay an entity across multiple as_of_timestamp cutoffs."""
    cutoffs = [_parse_iso_datetime(ts) for ts in timestamps.split(",") if ts.strip()]
    settings = _resolve_settings(backend_mode, db_path)
    points = run_drift_replay(
        entity_id=entity_id,
        timestamps=cutoffs,
        db_path=db_path,
        settings=settings,
        triage_mode=mode,
    )

    table = Table(title=f"Time-Travel Drift Replay: {entity_id}")
    table.add_column("as_of_timestamp", style="cyan")
    table.add_column("GNN Score", style="white")
    table.add_column("Dispute Rate", style="white")
    table.add_column("Routing Tier", style="yellow")
    table.add_column("Decision", style="green")
    for pt in points:
        table.add_row(
            pt.as_of_timestamp.isoformat(),
            f"{pt.gnn_score:.4f}",
            f"{pt.dispute_rate:.4f}",
            pt.routing_tier,
            pt.decision,
        )
    console.print(table)


if __name__ == "__main__":
    app()
