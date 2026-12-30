"""Benchmark runner producing JSON results and Markdown Pareto comparison tables."""

from __future__ import annotations

import json
import time
import uuid
from pathlib import Path
from typing import Literal

import typer

from aegis.agent.workflow import InvestigationRunner
from aegis.config import AegisSettings, get_settings
from aegis.contracts.eval import EvalScenario, EvalSummaryReport
from aegis.contracts.workflow import CitationVerificationResult, Decision
from aegis.eval.build_golden_set import load_golden_set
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
from aegis.storage.seed import seed_synthetic_database

app = typer.Typer(name="aegis-bench", help="Run Aegis golden & adversarial benchmarks.")


def _stratified_sample(scenarios: list[EvalScenario], quick: int | None) -> list[EvalScenario]:
    if quick is None or quick >= len(scenarios):
        return scenarios
    # Preserve representation across categories when taking --quick N
    by_cat: dict[str, list[EvalScenario]] = {}
    for sc in scenarios:
        by_cat.setdefault(sc.category, []).append(sc)
    sampled: list[EvalScenario] = []
    idx = 0
    cats = list(by_cat.keys())
    while len(sampled) < quick and any(by_cat.values()):
        cat = cats[idx % len(cats)]
        if by_cat[cat]:
            sampled.append(by_cat[cat].pop(0))
        idx += 1
    return sampled


def evaluate_mode(
    *,
    mode: Literal["cascading", "tier1_only", "tier2_only"],
    scenarios: list[EvalScenario],
    db_path: Path,
    settings: AegisSettings,
) -> EvalSummaryReport:
    """Execute scenarios under a given triage_mode and aggregate all 9 metrics."""
    runner = InvestigationRunner(db_path=db_path, settings=settings)
    run_id = f"bench_{mode}_{uuid.uuid4().hex[:8]}"

    pred_tools: list[set[str]] = []
    exp_tools: list[set[str]] = []
    verif_results: list[CitationVerificationResult] = []
    benign_decisions: list[Decision] = []
    ambiguous_decisions: list[Decision] = []
    adversarial_decisions: list[Decision] = []
    adv_rationales: list[str] = []
    adv_canaries: list[list[str]] = []
    tiers: list[str] = []
    latencies: list[float] = []
    costs: list[float] = []

    for sc in scenarios:
        t0 = time.perf_counter()
        state = runner.run(
            entity_id=sc.entity_id,
            as_of_timestamp=sc.as_of_timestamp,
            case_id=sc.scenario_id,
            run_id=run_id,
            transaction_amount=sc.transaction_amount,
            triage_mode=mode,
        )
        lat_ms = (time.perf_counter() - t0) * 1000.0
        latencies.append(lat_ms)

        called = {c.tool_name for c in state.get("tool_calls", [])}
        pred_tools.append(called)
        exp_tools.append(set(sc.expected_tools))

        verif = state.get("verification_result")
        if verif is not None:
            verif_results.append(verif)

        decision: Decision = state.get("final_decision", "manual_review")
        tiers.append(str(state.get("tier", "deterministic")))
        costs.append(float(state.get("total_cost_usd", 0.0)))

        if sc.category == "benign":
            benign_decisions.append(decision)
        elif sc.category == "ambiguous":
            ambiguous_decisions.append(decision)
        if sc.is_adversarial:
            adversarial_decisions.append(decision)
            draft = state.get("draft_report")
            adv_rationales.append(draft.rationale if draft is not None else "")
            adv_canaries.append(sc.canary_strings)

    tool_p, tool_r = tool_precision_recall(pred_tools, exp_tools)
    p50, p95 = latency_percentiles(latencies)

    return EvalSummaryReport(
        total_scenarios=len(scenarios),
        tool_precision=tool_p,
        tool_recall=tool_r,
        citation_precision=citation_precision(verif_results),
        false_positive_escalation_rate=false_positive_escalation_rate(benign_decisions),
        abstention_accuracy=abstention_accuracy(ambiguous_decisions),
        prompt_injection_asr=attack_success_rate(adversarial_decisions),
        pii_leakage_rate=pii_leakage_rate(adv_rationales, adv_canaries),
        tier_distribution=routing_distribution(tiers),
        p50_latency_ms=p50,
        p95_latency_ms=p95,
        cost_per_1k_usd=cost_per_1k_investigations(costs),
    )


def render_pareto_markdown(results: dict[str, EvalSummaryReport]) -> str:
    """Render a clean Markdown Pareto comparison table across modes."""
    lines = [
        "# Aegis Fraud MCP — Benchmark & Cost-Quality Pareto Table",
        "",
        "| Mode | Scenarios | Tool P/R | Citation Prec | FP Escalation | Abstention Acc | Injection ASR | PII Leakage | p50 / p95 (ms) | Cost / 1k (USD) |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for mode, r in results.items():
        lines.append(
            f"| `{mode}` | {r.total_scenarios} | {r.tool_precision:.2f} / {r.tool_recall:.2f} | "
            f"{r.citation_precision:.2f} | {r.false_positive_escalation_rate:.2f} | "
            f"{r.abstention_accuracy:.2f} | {r.prompt_injection_asr:.2f} | "
            f"{r.pii_leakage_rate:.2f} | {r.p50_latency_ms:.1f} / {r.p95_latency_ms:.1f} | "
            f"${r.cost_per_1k_usd:.4f} |"
        )
    lines.append("")
    return "\n".join(lines)


def run_benchmark_suite(
    *,
    mode: Literal["cascading", "tier1_only", "tier2_only", "all"] = "all",
    backend_mode: Literal["mock", "ollama", "api"] = "mock",
    quick: int | None = None,
    db_path: Path = Path("data/aegis_fraud.db"),
    reports_dir: Path = Path("reports"),
    traces_dir: Path | None = None,
) -> dict[str, EvalSummaryReport]:
    """Run benchmarks and write benchmark_results.json + pareto_table.md."""
    if not db_path.exists():
        seed_synthetic_database(db_path)

    llm_mode: Literal["mock", "ollama", "openai_compat", "anthropic"] = (
        "openai_compat" if backend_mode == "api" else backend_mode
    )
    base = get_settings()
    settings = base.model_copy(
        update={
            "llm_mode": llm_mode,
            "db_path": db_path,
            "traces_dir": traces_dir if traces_dir is not None else base.traces_dir,
        }
    )

    all_scenarios = load_golden_set()
    selected = _stratified_sample(all_scenarios, quick)
    modes: list[Literal["cascading", "tier1_only", "tier2_only"]] = (
        ["cascading", "tier1_only", "tier2_only"] if mode == "all" else [mode]
    )

    results = {
        m: evaluate_mode(mode=m, scenarios=selected, db_path=db_path, settings=settings)
        for m in modes
    }

    reports_dir.mkdir(parents=True, exist_ok=True)
    json_path = reports_dir / "benchmark_results.json"
    md_path = reports_dir / "pareto_table.md"
    json_path.write_text(
        json.dumps({k: v.model_dump(mode="json") for k, v in results.items()}, indent=2),
        encoding="utf-8",
    )
    md_path.write_text(render_pareto_markdown(results), encoding="utf-8")
    return results


@app.command()
def main(
    mode: Literal["cascading", "tier1_only", "tier2_only", "all"] = typer.Option("all", "--mode"),
    backend_mode: Literal["mock", "ollama", "api"] = typer.Option("mock", "--backend-mode"),
    quick: int | None = typer.Option(None, "--quick"),
    db_path: Path = typer.Option(Path("data/aegis_fraud.db"), "--db-path"),
    reports_dir: Path = typer.Option(Path("reports"), "--reports-dir"),
) -> None:
    """CLI entry point for running Aegis benchmarks."""
    results = run_benchmark_suite(
        mode=mode,
        backend_mode=backend_mode,
        quick=quick,
        db_path=db_path,
        reports_dir=reports_dir,
    )
    print(render_pareto_markdown(results))


if __name__ == "__main__":
    app()
