"""Shared pytest fixtures for aegis-fraud-mcp."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pytest

from aegis.gnn.scorer import RingScorer
from aegis.graph.networkx_builder import NetworkXGraphBuilder
from aegis.storage.seed import DEFAULT_BASE_TIME, seed_synthetic_database
from aegis.storage.sqlite_repo import SQLiteRepository


@pytest.fixture()
def seeded_db(tmp_path: Path) -> Path:
    """Create a temporary seeded SQLite database."""
    db_file = tmp_path / "test_aegis.db"
    seed_synthetic_database(db_file, seed=42, base_time=DEFAULT_BASE_TIME)
    return db_file


@pytest.fixture()
def repo(seeded_db: Path) -> SQLiteRepository:
    """Return a read-only SQLiteRepository over the seeded database."""
    return SQLiteRepository(seeded_db)


@pytest.fixture()
def graph_builder(repo: SQLiteRepository) -> NetworkXGraphBuilder:
    """Return a NetworkXGraphBuilder over the seeded repository."""
    return NetworkXGraphBuilder(repo)


@pytest.fixture()
def ring_scorer(
    repo: SQLiteRepository,
    graph_builder: NetworkXGraphBuilder,
) -> RingScorer:
    """Return a RingScorer over the seeded repository and graph."""
    return RingScorer(repo=repo, graph_backend=graph_builder)


@pytest.fixture()
def base_cutoff() -> datetime:
    """Return the default point-in-time cutoff used by the synthetic seeder."""
    return DEFAULT_BASE_TIME
