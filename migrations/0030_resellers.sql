-- Sellers under the shop: a personal discount on wallet purchases, set by the main owner.
CREATE TABLE resellers (
    user_id INTEGER PRIMARY KEY,
    percent INTEGER NOT NULL CHECK(percent BETWEEN 1 AND 50),
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
