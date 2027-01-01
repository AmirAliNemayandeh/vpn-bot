-- The panel lists and counts orders by state and time.
CREATE INDEX IF NOT EXISTS orders_status_created ON orders(status, created_at);
CREATE INDEX IF NOT EXISTS orders_created ON orders(created_at);
