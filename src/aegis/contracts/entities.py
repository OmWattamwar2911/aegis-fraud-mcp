"""Core relational entity schemas matching the 5-table SQL model."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Account(BaseModel):
    """Represents a platform user or business account."""

    model_config = ConfigDict(extra="forbid")

    account_id: str
    created_at: datetime
    kyc_tier: Literal["unverified", "basic", "enhanced"]
    country: str = Field(min_length=2, max_length=3)
    status: Literal["active", "frozen", "closed"]


class Merchant(BaseModel):
    """Represents a seller/merchant onboarded onto an account."""

    model_config = ConfigDict(extra="forbid")

    merchant_id: str
    account_id: str
    mcc_code: str
    onboarded_at: datetime
    risk_tier: Literal["low", "medium", "high", "critical"]


class Transaction(BaseModel):
    """Represents a financial transfer or payment event."""

    model_config = ConfigDict(extra="forbid")

    txn_id: str
    sender_id: str
    receiver_id: str
    merchant_id: str | None = None
    amount: float = Field(gt=0.0)
    currency: str = Field(min_length=3, max_length=3)
    timestamp: datetime
    channel: Literal["card", "ach", "wire", "p2p"]
    device_id: str | None = None
    memo: str = ""


class Device(BaseModel):
    """Represents a client device fingerprint observed on transactions."""

    model_config = ConfigDict(extra="forbid")

    device_id: str
    fingerprint_hash: str
    first_seen: datetime
    ip_address: str
    is_vpn: bool


class DisputeEvent(BaseModel):
    """Represents a chargeback or dispute event linked to a transaction."""

    model_config = ConfigDict(extra="forbid")

    dispute_id: str
    txn_id: str
    dispute_date: datetime
    dispute_type: Literal["chargeback", "unauthorized", "item_not_received", "friendly_fraud"]
    status: Literal["open", "won", "lost"]
