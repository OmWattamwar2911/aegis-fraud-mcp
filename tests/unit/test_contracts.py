"""Unit tests for Pydantic v2 data contracts."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from aegis.contracts import (
    Account,
    Citation,
    FraudReport,
    GetKHopNeighborsInput,
    GetSellerSqlMetricsInput,
    Transaction,
)


def test_mcp_tool_inputs_require_as_of_timestamp() -> None:
    """Every MCP tool input must reject missing as_of_timestamp."""
    with pytest.raises(ValidationError):
        GetKHopNeighborsInput(entity_id="acc_benign_001")  # type: ignore[call-arg]

    with pytest.raises(ValidationError):
        GetSellerSqlMetricsInput(merchant_id="merch_benign_001")  # type: ignore[call-arg]


def test_mcp_tool_inputs_forbid_extra_fields() -> None:
    """Contracts must reject unexpected extra fields."""
    with pytest.raises(ValidationError):
        GetKHopNeighborsInput(
            entity_id="acc_benign_001",
            as_of_timestamp=datetime(2026, 6, 1, tzinfo=UTC),
            unexpected="boom",  # type: ignore[call-arg]
        )


def test_entity_and_report_validation() -> None:
    """Valid Account, Transaction, and FraudReport instances construct cleanly."""
    acc = Account(
        account_id="acc_1",
        created_at=datetime(2026, 1, 1, tzinfo=UTC),
        kyc_tier="enhanced",
        country="US",
        status="active",
    )
    assert acc.account_id == "acc_1"

    txn = Transaction(
        txn_id="txn_1",
        sender_id="acc_1",
        receiver_id="acc_2",
        amount=120.5,
        currency="USD",
        timestamp=datetime(2026, 2, 1, tzinfo=UTC),
        channel="card",
    )
    assert txn.amount == 120.5

    report = FraudReport(
        case_id="case_1",
        entity_id="acc_1",
        as_of_timestamp=datetime(2026, 6, 1, tzinfo=UTC),
        decision="approve",
        risk_score=0.08,
        tier_used="deterministic",
        rationale="Low risk score.",
        citations=[Citation(kind="account_id", identifier="acc_1")],
    )
    assert report.decision == "approve"
