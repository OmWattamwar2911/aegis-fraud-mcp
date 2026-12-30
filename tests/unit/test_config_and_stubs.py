"""Unit tests for configuration and swappable storage/graph stubs."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from aegis.config import get_settings
from aegis.graph.neo4j_stub import Neo4jGraphStub
from aegis.storage.postgres_repo import PostgresRepository


def test_get_settings_defaults() -> None:
    """Default settings must use local SQLite, NetworkX, and mock LLM mode."""
    settings = get_settings()
    assert settings.sql_backend == "sqlite"
    assert settings.graph_backend == "networkx"
    assert settings.llm_mode == "mock"
    assert settings.frontier_api_key == ""


def test_postgres_stub_raises_runtime_error() -> None:
    """PostgresRepository stub must raise RuntimeError when not configured."""
    pg = PostgresRepository("postgresql://localhost/aegis")
    cutoff = datetime(2026, 6, 1, tzinfo=UTC)
    with pytest.raises(RuntimeError, match="PostgresRepository"):
        pg.get_accounts_before(cutoff)


def test_neo4j_stub_raises_runtime_error() -> None:
    """Neo4jGraphStub must raise RuntimeError when not configured."""
    neo = Neo4jGraphStub("bolt://localhost:7687")
    cutoff = datetime(2026, 6, 1, tzinfo=UTC)
    with pytest.raises(RuntimeError, match="Neo4jGraphStub"):
        neo.build_temporal_graph(cutoff)
