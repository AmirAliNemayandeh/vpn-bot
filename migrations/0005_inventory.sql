-- Apply once. Existing users and orders remain in place.
ALTER TABLE orders ADD COLUMN fulfillment_status TEXT NOT NULL DEFAULT 'none'
    CHECK (fulfillment_status IN ('none', 'legacy_manual', 'awaiting_inventory', 'reserved', 'needs_review', 'delivered', 'manual'));
ALTER TABLE orders ADD COLUMN inventory_waiting_at TEXT;
ALTER TABLE orders ADD COLUMN inventory_admin_notified_at TEXT;
ALTER TABLE orders ADD COLUMN inventory_buyer_notified_at TEXT;
ALTER TABLE orders ADD COLUMN delivery_issue_at TEXT;
ALTER TABLE orders ADD COLUMN delivery_source TEXT
    CHECK (delivery_source IN ('inventory', 'manual'));

UPDATE orders SET fulfillment_status = 'manual', delivery_source = 'manual'
WHERE status IN ('delivery_started', 'delivered');
UPDATE orders SET fulfillment_status = 'legacy_manual'
WHERE status = 'approved';

CREATE TABLE inventory_items (
    id TEXT PRIMARY KEY CHECK (length(id) = 32),
    plan_id INTEGER NOT NULL REFERENCES plans(id),
    fingerprint TEXT NOT NULL UNIQUE,
    nonce_b64 TEXT NOT NULL,
    ciphertext_b64 TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'available'
        CHECK (status IN ('available', 'disabled', 'assigned', 'delivered')),
    order_id TEXT UNIQUE REFERENCES orders(id),
    created_by INTEGER NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    disabled_at TEXT,
    disabled_by INTEGER,
    assigned_at TEXT,
    delivered_at TEXT,
    CHECK ((status IN ('available', 'disabled') AND order_id IS NULL)
        OR (status IN ('assigned', 'delivered') AND order_id IS NOT NULL))
);

CREATE INDEX inventory_available_by_plan
ON inventory_items (plan_id, status, created_at, id);

CREATE TABLE admin_stock_input (
    admin_id INTEGER PRIMARY KEY,
    plan_id INTEGER NOT NULL REFERENCES plans(id),
    started_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
