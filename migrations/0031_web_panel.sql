-- One-time links and sessions of the owner's web panel; only hashes are stored.
CREATE TABLE panel_tokens (
    hash TEXT PRIMARY KEY,
    kind TEXT NOT NULL CHECK(kind IN ('link','session')),
    expires_at TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
-- Services the owner took back after payment was accepted.
CREATE TABLE revocations (
    id TEXT PRIMARY KEY,
    order_id TEXT NOT NULL REFERENCES orders(id),
    user_id INTEGER NOT NULL,
    reason TEXT NOT NULL,
    mode TEXT NOT NULL CHECK(mode IN ('wallet','returned','never','none')),
    refund_toman INTEGER NOT NULL DEFAULT 0,
    kept_toman INTEGER NOT NULL DEFAULT 0,
    previous_status TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    restored_at TEXT
);
CREATE UNIQUE INDEX one_open_revocation ON revocations(order_id) WHERE restored_at IS NULL;
