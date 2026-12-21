-- Apply ONLY after the receipt-targeting Worker is deployed.
DROP INDEX one_open_order_per_buyer;
CREATE INDEX orders_open_buyer ON orders(buyer_id,status)
WHERE cancelled_at IS NULL AND status IN ('awaiting_receipt','pending_review','approved','delivery_started');
