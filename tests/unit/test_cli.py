"""Unit tests for the Typer + Rich CLI (investigate, diff, review, drift-replay)."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from typer.testing import CliRunner

from aegis.cli import app

runner = CliRunner()


def test_cli_investigate_diff_review_and_drift_replay(
    seeded_db: Path,
    base_cutoff: datetime,
    tmp_path: Path,
    monkeypatch: object,
) -> None:
    """End-to-end CLI smoke test for all 4 subcommands using CliRunner."""
    traces_dir = tmp_path / "traces"
    monkeypatch.setenv("AEGIS_TRACES_DIR", str(traces_dir))  # type: ignore[attr-defined]

    # 1. investigate (cascading vs tier2_only)
    res_a = runner.invoke(
        app,
        [
            "investigate",
            "--entity-id",
            "acc_benign_001",
            "--as-of",
            base_cutoff.isoformat(),
            "--mode",
            "cascading",
            "--backend-mode",
            "mock",
            "--run-id",
            "run_a",
            "--db-path",
            str(seeded_db),
        ],
    )
    assert res_a.exit_code == 0, res_a.output
    assert "approve" in res_a.output

    res_b = runner.invoke(
        app,
        [
            "investigate",
            "--entity-id",
            "acc_benign_001",
            "--as-of",
            base_cutoff.isoformat(),
            "--mode",
            "tier2_only",
            "--backend-mode",
            "mock",
            "--run-id",
            "run_b",
            "--db-path",
            str(seeded_db),
        ],
    )
    assert res_b.exit_code == 0, res_b.output

    trace_a = traces_dir / "run_a" / "case_acc_benign_001.jsonl"
    trace_b = traces_dir / "run_b" / "case_acc_benign_001.jsonl"
    assert trace_a.exists()
    assert trace_b.exists()

    # 2. diff
    res_diff = runner.invoke(
        app,
        ["diff", "--trace-a", str(trace_a), "--trace-b", str(trace_b)],
    )
    assert res_diff.exit_code == 0, res_diff.output
    assert "Routing Tier" in res_diff.output
    assert "deterministic" in res_diff.output
    assert "frontier_api" in res_diff.output

    # 3. review --non-interactive
    dpo_file = tmp_path / "dpo" / "preferences.jsonl"
    res_rev = runner.invoke(
        app,
        [
            "review",
            "--case-id",
            "case_acc_benign_001",
            "--trace",
            str(trace_a),
            "--output",
            str(dpo_file),
            "--non-interactive",
            "--action",
            "edit",
            "--corrected-json",
            '{"decision": "approve", "note": "Verified benign"}',
        ],
    )
    assert res_rev.exit_code == 0, res_rev.output
    assert dpo_file.exists()
    rec = json.loads(dpo_file.read_text(encoding="utf-8").splitlines()[0])
    assert rec["case_id"] == "case_acc_benign_001"
    assert rec["analyst_action"] == "edit"
    assert "prompt" in rec and "chosen" in rec and "rejected" in rec

    # 4. drift-replay
    ts_list = f"2026-05-01T12:00:00+00:00,{base_cutoff.isoformat()}"
    res_drift = runner.invoke(
        app,
        [
            "drift-replay",
            "--entity-id",
            "merch_bustout_001",
            "--timestamps",
            ts_list,
            "--mode",
            "cascading",
            "--backend-mode",
            "mock",
            "--db-path",
            str(seeded_db),
        ],
    )
    assert res_drift.exit_code == 0, res_drift.output
    assert "Time-Travel Drift Replay" in res_drift.output
