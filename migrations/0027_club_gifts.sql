-- Personal discount codes (only their owner may use them).
CREATE TABLE code_owners (code TEXT PRIMARY KEY, user_id INTEGER NOT NULL);
CREATE TABLE gifts (
    token TEXT PRIMARY KEY,
    order_id TEXT NOT NULL UNIQUE REFERENCES orders(id),
    from_user INTEGER NOT NULL,
    to_user INTEGER,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    claimed_at TEXT
);
CREATE INDEX gifts_from ON gifts(from_user);
CREATE TABLE weekly_reports (
    user_id INTEGER PRIMARY KEY,
    opted_out INTEGER NOT NULL DEFAULT 0,
    last_week TEXT NOT NULL DEFAULT '',
    last_used INTEGER NOT NULL DEFAULT 0
);
