-- Live server watch: the current state, two days of checks and every outage.
CREATE TABLE health_state (
    id INTEGER PRIMARY KEY CHECK (id=1),
    checked_at TEXT NOT NULL,
    ok INTEGER NOT NULL,
    detail TEXT NOT NULL DEFAULT '{}',
    strikes TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE health_checks (at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, ok INTEGER NOT NULL, ms INTEGER NOT NULL);
CREATE INDEX health_checks_at ON health_checks(at);
CREATE TABLE incidents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    key TEXT NOT NULL,
    reason TEXT NOT NULL,
    started_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    ended_at TEXT
);
CREATE UNIQUE INDEX one_open_incident ON incidents(key) WHERE ended_at IS NULL;
ALTER TABLE crm_notes ADD COLUMN tags TEXT NOT NULL DEFAULT '';
ALTER TABLE crm_notes ADD COLUMN follow_up TEXT;
-- Deposits read from the bank's text messages; only a hash, the amount and the time are kept.
CREATE TABLE bank_config (id INTEGER PRIMARY KEY CHECK (id=1), key_hash TEXT NOT NULL, last_at TEXT);
CREATE TABLE bank_deposits (
    hash TEXT PRIMARY KEY,
    amount_toman INTEGER NOT NULL,
    received_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
