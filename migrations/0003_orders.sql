CREATE TABLE IF NOT EXISTS orders (
    id TEXT PRIMARY KEY,
    buyer_id INTEGER NOT NULL,
    plan_id INTEGER NOT NULL,
    plan_name TEXT NOT NULL,
    amount_toman INTEGER NOT NULL CHECK (amount_toman > 0),
    duration_days INTEGER NOT NULL CHECK (duration_days > 0),
    volume_gb INTEGER NOT NULL CHECK (volume_gb > 0),
    status TEXT NOT NULL DEFAULT 'awaiting_receipt'
        CHECK (status IN ('awaiting_receipt', 'pending_review', 'approved', 'rejected', 'delivery_started', 'delivered')),
    source_callback_id TEXT NOT NULL UNIQUE,
    receipt_file_id TEXT,
    receipt_message_id INTEGER,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    receipt_at TEXT,
    admin_notified_at TEXT,
    reviewed_at TEXT,
    reviewed_by INTEGER,
    delivery_command_message_id INTEGER,
    delivery_started_at TEXT,
    delivered_at TEXT,
    delivered_by INTEGER
);

CREATE UNIQUE INDEX IF NOT EXISTS one_open_order_per_buyer
ON orders (buyer_id)
WHERE status IN ('awaiting_receipt', 'pending_review', 'approved', 'delivery_started');

CREATE UNIQUE INDEX IF NOT EXISTS one_receipt_message_per_buyer
ON orders (buyer_id, receipt_message_id)
WHERE receipt_message_id IS NOT NULL;

CREATE UNIQUE INDEX IF NOT EXISTS one_delivery_command_per_admin
ON orders (delivered_by, delivery_command_message_id)
WHERE delivery_command_message_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS orders_buyer_created ON orders (buyer_id, created_at DESC);
