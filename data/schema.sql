-- aegis-fraud-mcp relational schema (SQLite 3.40+ & PostgreSQL 16 compatible)

CREATE TABLE IF NOT EXISTS accounts (
    account_id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    kyc_tier TEXT NOT NULL CHECK (kyc_tier IN ('unverified', 'basic', 'enhanced')),
    country TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('active', 'frozen', 'closed'))
);

CREATE TABLE IF NOT EXISTS merchants (
    merchant_id TEXT PRIMARY KEY,
    account_id TEXT NOT NULL REFERENCES accounts(account_id),
    mcc_code TEXT NOT NULL,
    onboarded_at TEXT NOT NULL,
    risk_tier TEXT NOT NULL CHECK (risk_tier IN ('low', 'medium', 'high', 'critical'))
);

CREATE TABLE IF NOT EXISTS devices (
    device_id TEXT PRIMARY KEY,
    fingerprint_hash TEXT NOT NULL,
    first_seen TEXT NOT NULL,
    ip_address TEXT NOT NULL,
    is_vpn INTEGER NOT NULL CHECK (is_vpn IN (0, 1))
);

CREATE TABLE IF NOT EXISTS transactions (
    txn_id TEXT PRIMARY KEY,
    sender_id TEXT NOT NULL REFERENCES accounts(account_id),
    receiver_id TEXT NOT NULL REFERENCES accounts(account_id),
    merchant_id TEXT REFERENCES merchants(merchant_id),
    amount REAL NOT NULL CHECK (amount > 0),
    currency TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    channel TEXT NOT NULL CHECK (channel IN ('card', 'ach', 'wire', 'p2p')),
    device_id TEXT REFERENCES devices(device_id),
    memo TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS dispute_events (
    dispute_id TEXT PRIMARY KEY,
    txn_id TEXT NOT NULL REFERENCES transactions(txn_id),
    dispute_date TEXT NOT NULL,
    dispute_type TEXT NOT NULL CHECK (
        dispute_type IN ('chargeback', 'unauthorized', 'item_not_received', 'friendly_fraud')
    ),
    status TEXT NOT NULL CHECK (status IN ('open', 'won', 'lost'))
);

CREATE INDEX IF NOT EXISTS idx_accounts_created_at ON accounts(created_at);
CREATE INDEX IF NOT EXISTS idx_merchants_onboarded_at ON merchants(onboarded_at);
CREATE INDEX IF NOT EXISTS idx_merchants_account_id ON merchants(account_id);
CREATE INDEX IF NOT EXISTS idx_devices_first_seen ON devices(first_seen);
CREATE INDEX IF NOT EXISTS idx_txns_timestamp ON transactions(timestamp);
CREATE INDEX IF NOT EXISTS idx_txns_sender_ts ON transactions(sender_id, timestamp);
CREATE INDEX IF NOT EXISTS idx_txns_receiver_ts ON transactions(receiver_id, timestamp);
CREATE INDEX IF NOT EXISTS idx_txns_merchant_ts ON transactions(merchant_id, timestamp);
CREATE INDEX IF NOT EXISTS idx_txns_device_ts ON transactions(device_id, timestamp);
CREATE INDEX IF NOT EXISTS idx_disputes_date ON dispute_events(dispute_date);
CREATE INDEX IF NOT EXISTS idx_disputes_txn ON dispute_events(txn_id);
