-- Profit sharing ledger (expenses and partner settlements) and PasarGuard accounts.
CREATE TABLE accounting_entries (
    id TEXT PRIMARY KEY,
    kind TEXT NOT NULL CHECK (kind IN ('expense', 'settlement')),
    amount_toman INTEGER NOT NULL CHECK (amount_toman > 0),
    title TEXT NOT NULL,
    created_by INTEGER NOT NULL,
    source_message_id INTEGER NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    voided_at TEXT,
    voided_by INTEGER,
    UNIQUE (created_by, source_message_id)
);
CREATE TABLE accounting_inputs (
    admin_id INTEGER PRIMARY KEY,
    kind TEXT NOT NULL CHECK (kind IN ('expense', 'settlement'))
);
CREATE TABLE panel_clients (
    order_id TEXT PRIMARY KEY REFERENCES orders(id),
    username TEXT NOT NULL UNIQUE,
    used_bytes INTEGER NOT NULL DEFAULT 0 CHECK (used_bytes >= 0),
    synced_at TEXT
);
