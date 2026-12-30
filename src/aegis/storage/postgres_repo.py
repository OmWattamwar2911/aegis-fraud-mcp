"""PostgreSQL 16 repository stub implementing the FraudRepository interface."""

from __future__ import annotations

from datetime import datetime

from aegis.contracts.entities import Account, Device, DisputeEvent, Merchant, Transaction
from aegis.contracts.mcp import DisputeRecord, SellerSqlMetricsOutput


class PostgresRepository:
    """Placeholder PostgreSQL 16 backend matching FraudRepository."""

    def __init__(self, dsn: str) -> None:
        self.dsn = dsn

    def _not_configured(self) -> RuntimeError:
        return RuntimeError(
            "PostgresRepository is a swappable stub. Install optional 'postgres' extra "
            "and configure AEGIS_POSTGRES_DSN to enable PostgreSQL 16 execution."
        )

    def get_accounts_before(self, as_of_timestamp: datetime) -> list[Account]:
        """Return accounts with created_at < as_of_timestamp."""
        raise self._not_configured()

    def get_merchants_before(self, as_of_timestamp: datetime) -> list[Merchant]:
        """Return merchants with onboarded_at < as_of_timestamp."""
        raise self._not_configured()

    def get_devices_before(self, as_of_timestamp: datetime) -> list[Device]:
        """Return devices with first_seen < as_of_timestamp."""
        raise self._not_configured()

    def get_transactions_before(
        self,
        as_of_timestamp: datetime,
        entity_id: str | None = None,
    ) -> list[Transaction]:
        """Return transactions with timestamp < as_of_timestamp."""
        raise self._not_configured()

    def get_disputes_before(
        self,
        as_of_timestamp: datetime,
        entity_id: str | None = None,
    ) -> list[DisputeRecord]:
        """Return dispute records with dispute_date < as_of_timestamp."""
        raise self._not_configured()

    def get_seller_sql_metrics(
        self,
        merchant_id: str,
        as_of_timestamp: datetime,
        window_days: int = 30,
    ) -> SellerSqlMetricsOutput:
        """Compute leak-free temporal SQL metrics strictly before as_of_timestamp."""
        raise self._not_configured()

    def get_raw_dispute_events_before(self, as_of_timestamp: datetime) -> list[DisputeEvent]:
        """Return raw DisputeEvent rows with dispute_date < as_of_timestamp."""
        raise self._not_configured()
