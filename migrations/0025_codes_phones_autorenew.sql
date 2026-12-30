CREATE TABLE discount_codes (
    code TEXT PRIMARY KEY,
    percent INTEGER NOT NULL CHECK(percent BETWEEN 1 AND 90),
    max_uses INTEGER NOT NULL CHECK(max_uses > 0),
    expires_at TEXT,
    active INTEGER NOT NULL DEFAULT 1,
    admin_id INTEGER NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
-- The code a customer typed, waiting for their next order.
CREATE TABLE user_discounts (user_id INTEGER PRIMARY KEY, code TEXT NOT NULL);
CREATE TABLE order_discounts (
    order_id TEXT PRIMARY KEY,
    code TEXT NOT NULL,
    user_id INTEGER NOT NULL,
    percent INTEGER NOT NULL
);
CREATE INDEX order_discounts_code ON order_discounts(code);
CREATE TABLE trial_phones (
    phone_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL UNIQUE,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE auto_renew (
    order_id TEXT PRIMARY KEY REFERENCES orders(id),
    user_id INTEGER NOT NULL,
    checked_at TEXT NOT NULL DEFAULT ''
);
