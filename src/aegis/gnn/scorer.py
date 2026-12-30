"""Unified RingScorer dispatching to GraphSAGE or deterministic heuristic fallback."""

from __future__ import annotations

from datetime import UTC, datetime

from aegis.contracts.mcp import GnnRingScoreOutput
from aegis.gnn.features import extract_node_features
from aegis.gnn.graphsage import HAS_PYG, score_with_graphsage
from aegis.gnn.heuristic import score_with_heuristic
from aegis.graph.base import GraphBackend
from aegis.storage.base import FraudRepository


class RingScorer:
    """Computes temporal fraud-ring risk scores strictly before as_of_timestamp."""

    def __init__(self, repo: FraudRepository, graph_backend: GraphBackend) -> None:
        self.repo = repo
        self.graph_backend = graph_backend

    def score_entity(
        self,
        entity_id: str,
        as_of_timestamp: datetime,
    ) -> GnnRingScoreOutput:
        """Score an entity using GraphSAGE (if installed) or deterministic heuristic fallback."""
        cutoff = (
            as_of_timestamp.replace(tzinfo=UTC)
            if as_of_timestamp.tzinfo is None
            else as_of_timestamp.astimezone(UTC)
        )
        graph = self.graph_backend.build_temporal_graph(cutoff)
        disputes = self.repo.get_raw_dispute_events_before(cutoff)
        disputed_txn_ids = {d.txn_id for d in disputes}

        node_ids, features = extract_node_features(graph, cutoff, disputed_txn_ids)
        heuristic_score, hard_rule_hits, top_neighbors = score_with_heuristic(
            graph, node_ids, features, entity_id
        )

        if HAS_PYG and entity_id in node_ids:
            gnn_score = score_with_graphsage(graph, node_ids, features, entity_id)
            # Without trained checkpoint weights, weight heuristic higher so Tier 0
            # thresholds (< 0.15 / > 0.95) remain calibrated while exercising GraphSAGE.
            combined = round(0.10 * gnn_score + 0.90 * heuristic_score, 4)
            return GnnRingScoreOutput(
                entity_id=entity_id,
                as_of_timestamp=cutoff,
                ring_score=combined,
                backend="graphsage",
                hard_rule_hits=hard_rule_hits,
                top_contributing_neighbors=top_neighbors,
            )

        return GnnRingScoreOutput(
            entity_id=entity_id,
            as_of_timestamp=cutoff,
            ring_score=heuristic_score,
            backend="heuristic",
            hard_rule_hits=hard_rule_hits,
            top_contributing_neighbors=top_neighbors,
        )
