-- Extra volume bought from the wallet, and what customers think of the connection.
CREATE TABLE volume_addons (
    id TEXT PRIMARY KEY,
    order_id TEXT NOT NULL REFERENCES orders(id),
    user_id INTEGER NOT NULL,
    volume_gb INTEGER NOT NULL,
    amount_toman INTEGER NOT NULL,
    target_bytes INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'paying' CHECK(status IN ('paying','done','failed')),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX volume_addons_order ON volume_addons(order_id,status);
CREATE TABLE ratings (
    user_id INTEGER PRIMARY KEY,
    stars INTEGER NOT NULL CHECK(stars BETWEEN 1 AND 5),
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
