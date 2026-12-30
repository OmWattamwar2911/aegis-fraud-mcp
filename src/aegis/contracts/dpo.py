"""HITL Direct Preference Optimization (DPO) feedback record contract."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class DPOPreferenceRecord(BaseModel):
    """JSONL record appended to data/dpo_feedback/preferences.jsonl."""

    model_config = ConfigDict(extra="forbid")

    case_id: str = ""
    prompt: str
    chosen: str
    rejected: str
    timestamp: str = ""
    analyst_action: str = ""
    metadata: dict[str, Any] = Field(default_factory=dict)
