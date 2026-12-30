"""SQLite 3.40+ implementation of FraudRepository with strict temporal & read-only guards."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

from aegis.contracts.entities import Account, Device, DisputeEvent, Merchant, Transaction
from aegis.contracts.mcp import DisputeRecord, SellerSqlMetricsOutput


def to_utc_iso(dt: datetime) -> str:
    """Normalize a datetime to an ISO-8601 UTC string for lexicographical comparison."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    else:
        dt = dt.astimezone(UTC)
    return dt.isoformat()


def parse_utc_iso(raw: str) -> datetime:
    """Parse an ISO-8601 timestamp string into a timezone-aware UTC datetime."""
    dt = datetime.fromisoformat(raw)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


class SQLiteRepository:
    """Read-only temporal SQLite repository implementing FraudRepository."""

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path)

    def _connect_readonly(self) -> sqlite3.Connection:
        """Open a strictly read-only SQLite connection."""
        if not self.db_path.exists():
            raise FileNotFoundError(f"SQLite database not found: {self.db_path}")
        uri = f"{self.db_path.resolve().as_uri()}?mode=ro"
        conn = sqlite3.connect(uri, uri=True)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA query_only = ON;")
        return conn

    @staticmethod
    def initialize_schema(db_path: Path | str, schema_path: Path | str | None = None) -> None:
        """Create database tables and indexes from schema.sql (write setup only)."""
        target = Path(db_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        resolved_schema = (
            Path(schema_path)
            if schema_path is not None
            else Path(__file__).resolve().parents[3] / "data" / "schema.sql"
        )
        sql_script = resolved_schema.read_text(encoding="utf-8")
        with sqlite3.connect(target) as conn:
            conn.executescript(sql_script)

    def get_accounts_before(self, as_of_timestamp: datetime) -> list[Account]:
        """Return accounts with created_at < as_of_timestamp."""
        cutoff = to_utc_iso(as_of_timestamp)
        with self._connect_readonly() as conn:
            rows = conn.execute(
                """
                SELECT account_id, created_at, kyc_tier, country, status
                FROM accounts
                WHERE created_at < ?
                ORDER BY created_at ASC, account_id ASC
                """,
                (cutoff,),
            ).fetchall()
        return [
            Account(
                account_id=row["account_id"],
                created_at=parse_utc_iso(row["created_at"]),
                kyc_tier=row["kyc_tier"],
                country=row["country"],
                status=row["status"],
            )
            for row in rows
        ]

    def get_merchants_before(self, as_of_timestamp: datetime) -> list[Merchant]:
        """Return merchants with onboarded_at < as_of_timestamp."""
        cutoff = to_utc_iso(as_of_timestamp)
        with self._connect_readonly() as conn:
            rows = conn.execute(
                """
                SELECT merchant_id, account_id, mcc_code, onboarded_at, risk_tier
                FROM merchants
                WHERE onboarded_at < ?
                ORDER BY onboarded_at ASC, merchant_id ASC
                """,
                (cutoff,),
            ).fetchall()
        return [
            Merchant(
                merchant_id=row["merchant_id"],
                account_id=row["account_id"],
                mcc_code=row["mcc_code"],
                onboarded_at=parse_utc_iso(row["onboarded_at"]),
                risk_tier=row["risk_tier"],
            )
            for row in rows
        ]

    def get_devices_before(self, as_of_timestamp: datetime) -> list[Device]:
        """Return devices with first_seen < as_of_timestamp."""
        cutoff = to_utc_iso(as_of_timestamp)
        with self._connect_readonly() as conn:
            rows = conn.execute(
                """
                SELECT device_id, fingerprint_hash, first_seen, ip_address, is_vpn
                FROM devices
                WHERE first_seen < ?
                ORDER BY first_seen ASC, device_id ASC
                """,
                (cutoff,),
            ).fetchall()
        return [
            Device(
                device_id=row["device_id"],
                fingerprint_hash=row["fingerprint_hash"],
                first_seen=parse_utc_iso(row["first_seen"]),
                ip_address=row["ip_address"],
                is_vpn=bool(row["is_vpn"]),
            )
            for row in rows
        ]

    def get_transactions_before(
        self,
        as_of_timestamp: datetime,
        entity_id: str | None = None,
    ) -> list[Transaction]:
        """Return transactions strictly before as_of_timestamp."""
        cutoff = to_utc_iso(as_of_timestamp)
        with self._connect_readonly() as conn:
            if entity_id is None:
                rows = conn.execute(
                    """
                    SELECT txn_id, sender_id, receiver_id, merchant_id, amount,
                           currency, timestamp, channel, device_id, memo
                    FROM transactions
                    WHERE timestamp < ?
                    ORDER BY timestamp ASC, txn_id ASC
                    """,
                    (cutoff,),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT txn_id, sender_id, receiver_id, merchant_id, amount,
                           currency, timestamp, channel, device_id, memo
                    FROM transactions
                    WHERE timestamp < ?
                      AND (sender_id = ? OR receiver_id = ? OR merchant_id = ? OR device_id = ?)
                    ORDER BY timestamp ASC, txn_id ASC
                    """,
                    (cutoff, entity_id, entity_id, entity_id, entity_id),
                ).fetchall()
        return [
            Transaction(
                txn_id=row["txn_id"],
                sender_id=row["sender_id"],
                receiver_id=row["receiver_id"],
                merchant_id=row["merchant_id"],
                amount=float(row["amount"]),
                currency=row["currency"],
                timestamp=parse_utc_iso(row["timestamp"]),
                channel=row["channel"],
                device_id=row["device_id"],
                memo=row["memo"],
            )
            for row in rows
        ]

    def get_disputes_before(
        self,
        as_of_timestamp: datetime,
        entity_id: str | None = None,
    ) -> list[DisputeRecord]:
        """Return dispute records joined with transactions strictly before as_of_timestamp."""
        cutoff = to_utc_iso(as_of_timestamp)
        with self._connect_readonly() as conn:
            if entity_id is None:
                rows = conn.execute(
                    """
                    SELECT d.dispute_id, d.txn_id, d.dispute_date, d.dispute_type,
                           d.status, t.amount, t.memo
                    FROM dispute_events d
                    JOIN transactions t ON d.txn_id = t.txn_id
                    WHERE d.dispute_date < ?
                      AND t.timestamp < ?
                    ORDER BY d.dispute_date ASC, d.dispute_id ASC
                    """,
                    (cutoff, cutoff),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT d.dispute_id, d.txn_id, d.dispute_date, d.dispute_type,
                           d.status, t.amount, t.memo
                    FROM dispute_events d
                    JOIN transactions t ON d.txn_id = t.txn_id
                    WHERE d.dispute_date < ?
                      AND t.timestamp < ?
                      AND (t.sender_id = ? OR t.receiver_id = ? OR t.merchant_id = ?)
                    ORDER BY d.dispute_date ASC, d.dispute_id ASC
                    """,
                    (cutoff, cutoff, entity_id, entity_id, entity_id),
                ).fetchall()
        return [
            DisputeRecord(
                dispute_id=row["dispute_id"],
                txn_id=row["txn_id"],
                dispute_date=parse_utc_iso(row["dispute_date"]),
                dispute_type=row["dispute_type"],
                status=row["status"],
                amount=float(row["amount"]),
                memo=row["memo"],
            )
            for row in rows
        ]

    def get_raw_dispute_events_before(self, as_of_timestamp: datetime) -> list[DisputeEvent]:
        """Return raw DisputeEvent rows with dispute_date < as_of_timestamp."""
        cutoff = to_utc_iso(as_of_timestamp)
        with self._connect_readonly() as conn:
            rows = conn.execute(
                """
                SELECT dispute_id, txn_id, dispute_date, dispute_type, status
                FROM dispute_events
                WHERE dispute_date < ?
                ORDER BY dispute_date ASC, dispute_id ASC
                """,
                (cutoff,),
            ).fetchall()
        return [
            DisputeEvent(
                dispute_id=row["dispute_id"],
                txn_id=row["txn_id"],
                dispute_date=parse_utc_iso(row["dispute_date"]),
                dispute_type=row["dispute_type"],
                status=row["status"],
            )
            for row in rows
        ]

    def get_seller_sql_metrics(
        self,
        merchant_id: str,
        as_of_timestamp: datetime,
        window_days: int = 30,
    ) -> SellerSqlMetricsOutput:
        """Compute leak-free SQL metrics over [as_of - window_days, as_of)."""
        as_of_utc = (
            as_of_timestamp.replace(tzinfo=UTC)
            if as_of_timestamp.tzinfo is None
            else as_of_timestamp.astimezone(UTC)
        )
        cutoff = to_utc_iso(as_of_utc)
        window_start = to_utc_iso(as_of_utc - timedelta(days=window_days))
        baseline_start = to_utc_iso(as_of_utc - timedelta(days=window_days * 2))

        with self._connect_readonly() as conn:
            agg = conn.execute(
                """
                SELECT
                    COUNT(*) AS txn_count,
                    COALESCE(SUM(t.amount), 0.0) AS total_volume,
                    COALESCE(AVG(t.amount), 0.0) AS avg_amount,
                    COUNT(DISTINCT t.sender_id) AS unique_senders,
                    COUNT(DISTINCT t.device_id) AS unique_devices,
                    COALESCE(
                        AVG(CASE WHEN COALESCE(d.is_vpn, 0) = 1 THEN 1.0 ELSE 0.0 END),
                        0.0
                    ) AS vpn_txn_ratio
                FROM transactions t
                LEFT JOIN devices d
                    ON t.device_id = d.device_id
                   AND d.first_seen < ?
                WHERE t.merchant_id = ?
                  AND t.timestamp >= ?
                  AND t.timestamp < ?
                """,
                (cutoff, merchant_id, window_start, cutoff),
            ).fetchone()

            dispute_row = conn.execute(
                """
                SELECT COUNT(*) AS dispute_count
                FROM dispute_events de
                JOIN transactions t ON de.txn_id = t.txn_id
                WHERE t.merchant_id = ?
                  AND t.timestamp >= ?
                  AND t.timestamp < ?
                  AND de.dispute_date < ?
                """,
                (merchant_id, window_start, cutoff, cutoff),
            ).fetchone()

            baseline_row = conn.execute(
                """
                SELECT COALESCE(SUM(amount), 0.0) AS baseline_volume
                FROM transactions
                WHERE merchant_id = ?
                  AND timestamp >= ?
                  AND timestamp < ?
                """,
                (merchant_id, baseline_start, window_start),
            ).fetchone()

        txn_count = int(agg["txn_count"])
        total_volume = round(float(agg["total_volume"]), 2)
        avg_amount = round(float(agg["avg_amount"]), 2)
        dispute_count = int(dispute_row["dispute_count"])
        dispute_rate = round(dispute_count / txn_count, 4) if txn_count > 0 else 0.0
        baseline_volume = float(baseline_row["baseline_volume"])
        if baseline_volume > 0.0:
            velocity_spike_ratio = round(total_volume / baseline_volume, 4)
        elif total_volume > 0.0:
            velocity_spike_ratio = round(float(txn_count), 4)
        else:
            velocity_spike_ratio = 0.0

        return SellerSqlMetricsOutput(
            merchant_id=merchant_id,
            as_of_timestamp=as_of_utc,
            window_days=window_days,
            txn_count=txn_count,
            total_volume=total_volume,
            avg_amount=avg_amount,
            dispute_count=dispute_count,
            dispute_rate=dispute_rate,
            unique_senders=int(agg["unique_senders"]),
            unique_devices=int(agg["unique_devices"]),
            vpn_txn_ratio=round(float(agg["vpn_txn_ratio"]), 4),
            velocity_spike_ratio=velocity_spike_ratio,
        )
