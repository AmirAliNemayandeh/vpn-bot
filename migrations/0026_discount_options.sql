-- A code is either a percentage (optionally capped) or a fixed amount.
CREATE TABLE discount_codes_next (
    code TEXT PRIMARY KEY,
    percent INTEGER NOT NULL DEFAULT 0 CHECK(percent BETWEEN 0 AND 90),
    fixed_toman INTEGER NOT NULL DEFAULT 0 CHECK(fixed_toman >= 0),
    cap_toman INTEGER NOT NULL DEFAULT 0 CHECK(cap_toman >= 0),
    min_toman INTEGER NOT NULL DEFAULT 0 CHECK(min_toman >= 0),
    first_only INTEGER NOT NULL DEFAULT 0,
    max_uses INTEGER NOT NULL CHECK(max_uses > 0),
    expires_at TEXT,
    active INTEGER NOT NULL DEFAULT 1,
    admin_id INTEGER NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK(percent > 0 OR fixed_toman > 0)
);
INSERT INTO discount_codes_next(code,percent,max_uses,expires_at,active,admin_id,created_at)
    SELECT code,percent,max_uses,expires_at,active,admin_id,created_at FROM discount_codes;
DROP TABLE discount_codes;
ALTER TABLE discount_codes_next RENAME TO discount_codes;
ALTER TABLE order_discounts ADD COLUMN fixed_toman INTEGER NOT NULL DEFAULT 0;
ALTER TABLE order_discounts ADD COLUMN cap_toman INTEGER NOT NULL DEFAULT 0;
ALTER TABLE order_discounts ADD COLUMN off_toman INTEGER NOT NULL DEFAULT 0;
ALTER TABLE order_discounts ADD COLUMN paid_toman INTEGER NOT NULL DEFAULT 0;
-- Wrong guesses, so codes cannot be tried one after another.
CREATE TABLE discount_tries (user_id INTEGER NOT NULL, at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE INDEX discount_tries_user ON discount_tries(user_id, at);
