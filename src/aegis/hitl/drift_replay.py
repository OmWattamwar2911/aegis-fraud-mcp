"""Time-travel drift replay across multiple point-in-time cutoffs."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from aegis.agent.workflow import InvestigationRunner
from aegis.config import AegisSettings
from aegis.contracts.workflow import Decision, TriageTier


@dataclass(frozen=True)
class DriftPoint:
    """Single point-in-time replay snapshot for an entity."""

    as_of_timestamp: datetime
    gnn_score: float
    dispute_rate: float
    routing_tier: TriageTier
    decision: Decision


def run_drift_replay(
    *,
    entity_id: str,
    timestamps: list[datetime],
    db_path: Path | str,
    settings: AegisSettings,
    triage_mode: str = "cascading",
) -> list[DriftPoint]:
    """Replay the same entity across ordered as_of_timestamp cutoffs."""
    runner = InvestigationRunner(db_path=db_path, settings=settings)
    results: list[DriftPoint] = []
    for idx, cutoff in enumerate(sorted(timestamps)):
        state = runner.run(
            entity_id=entity_id,
            as_of_timestamp=cutoff,
            case_id=f"drift_{entity_id}_{idx}",
            run_id="drift_replay",
            triage_mode=triage_mode,
        )
        dispute_rate = 0.0
        for call in state.get("tool_calls", []):
            if call.tool_name == "get_seller_sql_metrics":
                dispute_rate = float(call.output.get("dispute_rate", 0.0))
                break
            if call.tool_name == "fetch_dispute_history":
                disputes = call.output.get("disputes", [])
                if disputes:
                    txns = runner.executor.repo.get_transactions_before(cutoff, entity_id=entity_id)
                    dispute_rate = round(float(len(disputes)) / max(len(txns), len(disputes), 1), 4)
        results.append(
            DriftPoint(
                as_of_timestamp=cutoff,
                gnn_score=float(state.get("ring_score", 0.0)),
                dispute_rate=dispute_rate,
                routing_tier=state.get("tier", "deterministic"),
                decision=state.get("final_decision", "manual_review"),
            )
        )
    return results
