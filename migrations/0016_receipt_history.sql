-- Retain every accepted photo so an old Telegram update cannot replace a newer
-- receipt or enter another payment/support conversation after resubmission.
CREATE TABLE payment_receipt_history (
 kind TEXT NOT NULL CHECK(kind IN ('order','wallet','renewal')),
 payment_id TEXT NOT NULL,
 buyer_id INTEGER NOT NULL,
 message_id INTEGER NOT NULL,
 file_id TEXT NOT NULL,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 PRIMARY KEY(buyer_id,message_id)
);
INSERT INTO payment_receipt_history(kind,payment_id,buyer_id,message_id,file_id)
SELECT 'order',id,buyer_id,receipt_message_id,receipt_file_id FROM orders
WHERE receipt_message_id IS NOT NULL AND receipt_file_id IS NOT NULL;
INSERT INTO payment_receipt_history(kind,payment_id,buyer_id,message_id,file_id)
SELECT 'wallet',id,user_id,receipt_message_id,receipt_file_id FROM wallet_topups
WHERE receipt_message_id IS NOT NULL AND receipt_file_id IS NOT NULL;
INSERT INTO payment_receipt_history(kind,payment_id,buyer_id,message_id,file_id)
SELECT 'renewal',id,buyer_id,receipt_message_id,receipt_file_id FROM renewals
WHERE receipt_message_id IS NOT NULL AND receipt_file_id IS NOT NULL;

-- Preserve prior per-admin send claims, including unknown delivery outcomes,
-- when switching to notification keys that identify a particular photo.
INSERT INTO admin_notifications(event_key,admin_id,state,created_at,finished_at)
SELECT n.event_key || ':' || h.message_id,n.admin_id,n.state,n.created_at,n.finished_at
FROM admin_notifications n JOIN payment_receipt_history h
ON n.event_key=(CASE h.kind WHEN 'order' THEN 'receipt:'
 WHEN 'wallet' THEN 'wallet-topup:' ELSE 'renewal-receipt:' END) || h.payment_id;

CREATE TRIGGER order_receipt_history AFTER UPDATE OF receipt_message_id ON orders
WHEN NEW.receipt_message_id IS NOT NULL AND NEW.receipt_message_id IS NOT OLD.receipt_message_id
BEGIN
 INSERT INTO payment_receipt_history(kind,payment_id,buyer_id,message_id,file_id)
 VALUES('order',NEW.id,NEW.buyer_id,NEW.receipt_message_id,NEW.receipt_file_id);
END;
CREATE TRIGGER wallet_receipt_history AFTER UPDATE OF receipt_message_id ON wallet_topups
WHEN NEW.receipt_message_id IS NOT NULL AND NEW.receipt_message_id IS NOT OLD.receipt_message_id
BEGIN
 INSERT INTO payment_receipt_history(kind,payment_id,buyer_id,message_id,file_id)
 VALUES('wallet',NEW.id,NEW.user_id,NEW.receipt_message_id,NEW.receipt_file_id);
END;
CREATE TRIGGER renewal_receipt_history AFTER UPDATE OF receipt_message_id ON renewals
WHEN NEW.receipt_message_id IS NOT NULL AND NEW.receipt_message_id IS NOT OLD.receipt_message_id
BEGIN
 INSERT INTO payment_receipt_history(kind,payment_id,buyer_id,message_id,file_id)
 VALUES('renewal',NEW.id,NEW.buyer_id,NEW.receipt_message_id,NEW.receipt_file_id);
END;
