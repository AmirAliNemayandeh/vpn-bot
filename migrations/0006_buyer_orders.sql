ALTER TABLE orders ADD COLUMN cancelled_at TEXT;
ALTER TABLE orders ADD COLUMN cancelled_by INTEGER;
ALTER TABLE orders ADD COLUMN cancel_prompted_at TEXT;
DROP INDEX one_open_order_per_buyer;
CREATE UNIQUE INDEX one_open_order_per_buyer ON orders(buyer_id)
WHERE cancelled_at IS NULL AND status IN ('awaiting_receipt','pending_review','approved','delivery_started');

CREATE TABLE order_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  order_id TEXT NOT NULL REFERENCES orders(id),
  event TEXT NOT NULL,
  status TEXT NOT NULL,
  fulfillment_status TEXT NOT NULL,
  actor_id INTEGER,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX order_events_order ON order_events(order_id,id);
INSERT INTO order_events(order_id,event,status,fulfillment_status)
SELECT id,'migration_snapshot',status,fulfillment_status FROM orders;
