"""LangGraph StateGraph assembly and InvestigationRunner."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from langgraph.graph import END, START, StateGraph

from aegis.agent.citation_verifier import CitationVerifier
from aegis.agent.llm_router import LLMRouter
from aegis.agent.nodes import InvestigationState, WorkflowNodes
from aegis.config import AegisSettings, get_settings
from aegis.mcp.server import AegisToolExecutor
from aegis.observability.tracing import CaseTracer


def build_investigation_graph(nodes: WorkflowNodes) -> Any:
    """Compile the LangGraph cascading triage + citation verification workflow."""
    graph = StateGraph(InvestigationState)

    graph.add_node("collect_evidence", nodes.collect_evidence)
    graph.add_node("triage_route", nodes.triage_route)
    graph.add_node("deterministic_resolve", nodes.deterministic_resolve)
    graph.add_node("llm_synthesize", nodes.llm_synthesize)
    graph.add_node("verify_citations", nodes.verify_citations)
    graph.add_node("fallback_manual_review", nodes.fallback_manual_review)
    graph.add_node("finalize", nodes.finalize)

    graph.add_edge(START, "collect_evidence")
    graph.add_edge("collect_evidence", "triage_route")

    def _route_after_triage(state: InvestigationState) -> str:
        if state.get("tier") == "deterministic":
            return "deterministic_resolve"
        return "llm_synthesize"

    graph.add_conditional_edges(
        "triage_route",
        _route_after_triage,
        {
            "deterministic_resolve": "deterministic_resolve",
            "llm_synthesize": "llm_synthesize",
        },
    )

    graph.add_edge("deterministic_resolve", "verify_citations")
    graph.add_edge("llm_synthesize", "verify_citations")

    def _route_after_verify(state: InvestigationState) -> str:
        verif = state.get("verification_result")
        if verif is not None and verif.passed:
            return "finalize"
        # Allow max 1 retry (retry_count was incremented to 1 on first failure)
        if int(state.get("retry_count", 0)) <= 1:
            return "llm_synthesize"
        return "fallback_manual_review"

    graph.add_conditional_edges(
        "verify_citations",
        _route_after_verify,
        {
            "finalize": "finalize",
            "llm_synthesize": "llm_synthesize",
            "fallback_manual_review": "fallback_manual_review",
        },
    )

    graph.add_edge("fallback_manual_review", "finalize")
    graph.add_edge("finalize", END)

    return graph.compile()


class InvestigationRunner:
    """High-level runner executing a single fraud investigation with OTel JSONL tracing."""

    def __init__(
        self,
        db_path: Path | str | None = None,
        settings: AegisSettings | None = None,
        llm_router: LLMRouter | None = None,
        verifier: CitationVerifier | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        resolved_db = Path(db_path) if db_path is not None else self.settings.db_path
        self.executor = AegisToolExecutor(resolved_db)
        self.llm_router = llm_router or LLMRouter(self.settings)
        self.verifier = verifier or CitationVerifier()

    def run(
        self,
        entity_id: str,
        as_of_timestamp: datetime,
        *,
        case_id: str | None = None,
        run_id: str | None = None,
        transaction_amount: float = 0.0,
        triage_mode: str = "cascading",
    ) -> InvestigationState:
        """Execute the full LangGraph workflow for one entity at as_of_timestamp."""
        cutoff = (
            as_of_timestamp.replace(tzinfo=UTC)
            if as_of_timestamp.tzinfo is None
            else as_of_timestamp.astimezone(UTC)
        )
        cid = case_id or f"case_{entity_id}"
        rid = run_id or uuid.uuid4().hex[:12]

        tracer = CaseTracer(
            run_id=rid,
            case_id=cid,
            entity_id=entity_id,
            as_of_timestamp=cutoff,
            traces_dir=self.settings.traces_dir,
        )
        try:
            nodes = WorkflowNodes(
                executor=self.executor,
                llm_router=self.llm_router,
                verifier=self.verifier,
                settings=self.settings,
                tracer=tracer,
            )
            compiled = build_investigation_graph(nodes)
            initial_state: InvestigationState = {
                "case_id": cid,
                "run_id": rid,
                "entity_id": entity_id,
                "as_of_timestamp": cutoff,
                "transaction_amount": transaction_amount,
                "triage_mode": triage_mode,
                "retry_count": 0,
                "total_cost_usd": 0.0,
                "total_tokens_in": 0,
                "total_tokens_out": 0,
            }
            result: InvestigationState = compiled.invoke(initial_state)
            return result
        finally:
            tracer.close()
