"""Unit tests for SQLiteRepository read-only enforcement and temporal queries."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta

import pytest

from aegis.storage.sqlite_repo import SQLiteRepository


def test_readonly_connection_blocks_writes(repo: SQLiteRepository) -> None:
    """Read-only SQLite connection must reject any INSERT/UPDATE/DELETE."""
    with repo._connect_readonly() as conn, pytest.raises(sqlite3.OperationalError):
        conn.execute(
            "INSERT INTO accounts (account_id, created_at, kyc_tier, country, status) "
            "VALUES ('evil', '2026-01-01T00:00:00+00:00', 'basic', 'US', 'active');"
        )


def test_seller_sql_metrics_bustout_vs_benign(
    repo: SQLiteRepository,
    base_cutoff: datetime,
) -> None:
    """Bust-out merchant must show higher dispute rate and velocity spike than benign."""
    benign = repo.get_seller_sql_metrics("merch_benign_001", base_cutoff, window_days=30)
    bustout = repo.get_seller_sql_metrics("merch_bustout_001", base_cutoff, window_days=30)

    assert benign.txn_count > 0
    assert benign.dispute_count == 0
    assert benign.vpn_txn_ratio == 0.0

    assert bustout.txn_count == 8
    assert bustout.dispute_count == 4
    assert bustout.dispute_rate == 0.5
    assert bustout.vpn_txn_ratio == 1.0
    assert bustout.velocity_spike_ratio > 10.0


def test_window_shift_excludes_recent_events(
    repo: SQLiteRepository,
    base_cutoff: datetime,
) -> None:
    """Moving as_of_timestamp earlier must exclude later bust-out transactions."""
    early_cutoff = base_cutoff - timedelta(days=20)
    bustout_early = repo.get_seller_sql_metrics("merch_bustout_001", early_cutoff, window_days=30)
    assert bustout_early.txn_count == 3
    assert bustout_early.dispute_count == 0
