"""Unit tests for the Colab QLoRA DPO fine-tuning script (--dry-run)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.finetune_qlora_dpo import DPOTrainConfig, load_dpo_dataset, run_dpo_training


def test_finetune_dpo_dry_run_validates_preferences(tmp_path: Path) -> None:
    """--dry-run must load valid DPO JSONL records and return summary without GPU."""
    prefs = tmp_path / "preferences.jsonl"
    prefs.write_text(
        json.dumps(
            {
                "case_id": "case_1",
                "prompt": "Evaluate merch_bustout_001",
                "chosen": '{"decision": "freeze_account"}',
                "rejected": '{"decision": "approve"}',
            }
        )
        + "\n",
        encoding="utf-8",
    )
    rows = load_dpo_dataset(prefs)
    assert len(rows) == 1

    res = run_dpo_training(DPOTrainConfig(preferences_path=prefs), dry_run=True)
    assert res["status"] == "dry_run_ok"
    assert res["num_records"] == 1


def test_finetune_dpo_rejects_missing_fields(tmp_path: Path) -> None:
    """Malformed DPO JSONL missing 'rejected' must raise ValueError."""
    bad_prefs = tmp_path / "bad.jsonl"
    bad_prefs.write_text(json.dumps({"prompt": "p", "chosen": "c"}) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="rejected"):
        load_dpo_dataset(bad_prefs)
