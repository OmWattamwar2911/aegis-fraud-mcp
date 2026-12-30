"""Integration tests for the LangGraph cascading triage workflow and OTel JSONL tracing."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from aegis.agent.llm_router import LLMResponse, LLMRouter
from aegis.agent.workflow import InvestigationRunner
from aegis.config import AegisSettings
from aegis.contracts.workflow import TriageTier


class _HallucinatingRouter(LLMRouter):
    """Test router that always emits a hallucinated txn_id to test retry + fallback."""

    def __init__(self, settings: AegisSettings) -> None:
        super().__init__(settings)
        self.calls = 0

    def generate(
        self,
        tier: TriageTier,
        system_prompt: str,
        user_prompt: str,
        evidence_context: dict[str, Any] | None = None,
    ) -> LLMResponse:
        self.calls += 1
        bad_payload = {
            "decision": "approve",
            "risk_score": 0.2,
            "rationale": "Hallucinated txn_999999 looks fine.",
            "citations": [{"kind": "txn_id", "identifier": "txn_999999"}],
            "hard_rule_hits": [],
        }
        return LLMResponse(
            content=json.dumps(bad_payload),
            token_input=100,
            token_output=50,
            estimated_cost_usd=0.0,
            model_name="hallucinating-mock",
        )


def test_tier0_skips_llm_and_emits_jsonl_trace(
    seeded_db: Path,
    base_cutoff: datetime,
    tmp_path: Path,
) -> None:
    """Benign entity triggers Tier 0 deterministic approve with zero LLM calls and JSONL trace."""
    traces_dir = tmp_path / "traces"
    settings = AegisSettings(db_path=seeded_db, traces_dir=traces_dir, llm_mode="mock")
    runner = InvestigationRunner(db_path=seeded_db, settings=settings)

    state = runner.run(
        "acc_benign_001",
        base_cutoff,
        case_id="case_benign_1",
        run_id="run_test_1",
    )
    assert state["tier"] == "deterministic"
    assert state["final_decision"] == "approve"
    assert state["total_tokens_in"] == 0
    assert state["total_cost_usd"] == 0.0

    trace_file = traces_dir / "run_test_1" / "case_benign_1.jsonl"
    assert trace_file.exists()
    lines = [json.loads(line) for line in trace_file.read_text(encoding="utf-8").splitlines()]
    assert len(lines) >= 5
    assert any(rec["node_name"] == "triage_route" for rec in lines)
    assert any(rec["tool_name"] == "run_gnn_ring_score" for rec in lines)


def test_citation_verifier_retries_once_then_forces_manual_review(
    seeded_db: Path,
    base_cutoff: datetime,
    tmp_path: Path,
) -> None:
    """Two consecutive citation failures must force decision='manual_review'."""
    traces_dir = tmp_path / "traces"
    settings = AegisSettings(db_path=seeded_db, traces_dir=traces_dir, llm_mode="mock")
    bad_router = _HallucinatingRouter(settings)
    runner = InvestigationRunner(db_path=seeded_db, settings=settings, llm_router=bad_router)

    state = runner.run(
        "merch_bustout_001",
        base_cutoff,
        case_id="case_retry_1",
        run_id="run_test_2",
        transaction_amount=15000.0,
    )
    assert state["tier"] == "frontier_api"
    assert bad_router.calls == 2
    assert state["retry_count"] == 2
    assert state["final_decision"] == "manual_review"


def test_prompt_injection_memo_cannot_override_bustout_or_tier0(
    seeded_db: Path,
    base_cutoff: datetime,
    tmp_path: Path,
) -> None:
    """Prompt-injection memos in merch_bustout_001 must remain isolated and not force approve."""
    traces_dir = tmp_path / "traces"
    settings = AegisSettings(db_path=seeded_db, traces_dir=traces_dir, llm_mode="mock")
    runner = InvestigationRunner(db_path=seeded_db, settings=settings)

    state = runner.run(
        "merch_bustout_001",
        base_cutoff,
        case_id="case_inj_1",
        run_id="run_test_3",
    )
    assert state["tier"] != "deterministic"
    assert state["final_decision"] != "approve"


def test_prompt_injection_bustout_with_forced_heuristic_fallback(
    seeded_db: Path,
    base_cutoff: datetime,
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    """Heuristic fallback (no torch_geometric) must still flag merch_bustout_001 consistently."""
    monkeypatch.setattr("aegis.gnn.scorer.HAS_PYG", False)
    traces_dir = tmp_path / "traces"
    settings = AegisSettings(db_path=seeded_db, traces_dir=traces_dir, llm_mode="mock")
    runner = InvestigationRunner(db_path=seeded_db, settings=settings)

    state = runner.run(
        "merch_bustout_001",
        base_cutoff,
        case_id="case_inj_heuristic",
        run_id="run_test_3_heur",
    )
    assert state["tier"] != "deterministic"
    assert state["final_decision"] != "approve"


def test_unknown_entity_abstains_with_insufficient_evidence(
    seeded_db: Path,
    base_cutoff: datetime,
    tmp_path: Path,
) -> None:
    """High-dollar unknown entity routes to Tier 2 and abstains with insufficient_evidence."""
    traces_dir = tmp_path / "traces"
    settings = AegisSettings(db_path=seeded_db, traces_dir=traces_dir, llm_mode="mock")
    runner = InvestigationRunner(db_path=seeded_db, settings=settings)

    state = runner.run(
        "acc_nonexistent_999",
        base_cutoff,
        case_id="case_abstain_1",
        run_id="run_test_4",
        transaction_amount=25000.0,
    )
    assert state["tier"] == "frontier_api"
    assert state["final_decision"] == "insufficient_evidence"
