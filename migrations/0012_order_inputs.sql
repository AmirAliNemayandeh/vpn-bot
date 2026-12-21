-- Apply before deployment; retain the old single-open-order index until 0013.
ALTER TABLE orders ADD COLUMN display_name TEXT;
ALTER TABLE orders ADD COLUMN display_name_key TEXT;
ALTER TABLE orders ADD COLUMN public_code TEXT;
UPDATE orders SET public_code=printf('S%06d',rowid);
CREATE UNIQUE INDEX orders_public_code ON orders(public_code) WHERE public_code IS NOT NULL;
CREATE UNIQUE INDEX orders_buyer_name ON orders(buyer_id,display_name_key) WHERE display_name_key IS NOT NULL;
ALTER TABLE admin_stock_input ADD COLUMN session_id TEXT;
UPDATE admin_stock_input SET session_id=lower(hex(randomblob(16)));
CREATE TABLE stock_uploads (
 admin_id INTEGER NOT NULL, message_id INTEGER NOT NULL, plan_id INTEGER NOT NULL,
 session_id TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 PRIMARY KEY(admin_id,message_id)
);

CREATE TABLE purchase_drafts (
 id TEXT PRIMARY KEY, buyer_id INTEGER NOT NULL, plan_id INTEGER NOT NULL,
 source_callback_id TEXT NOT NULL UNIQUE, public_code TEXT NOT NULL UNIQUE,
 bot_message_id INTEGER, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE purchase_inputs (
 user_id INTEGER PRIMARY KEY, draft_id TEXT NOT NULL REFERENCES purchase_drafts(id)
);
CREATE TABLE purchase_submissions (
 buyer_id INTEGER NOT NULL, source_message_id INTEGER NOT NULL,
 draft_id TEXT NOT NULL REFERENCES purchase_drafts(id),
 display_name TEXT NOT NULL, name_key TEXT NOT NULL,
 PRIMARY KEY(buyer_id,source_message_id)
);
CREATE TABLE receipt_inputs (
 user_id INTEGER PRIMARY KEY, order_id TEXT NOT NULL REFERENCES orders(id)
);
CREATE TABLE receipt_uploads (
 token TEXT PRIMARY KEY, buyer_id INTEGER NOT NULL, message_id INTEGER NOT NULL,
 file_id TEXT NOT NULL, selected_order_id TEXT REFERENCES orders(id),created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 UNIQUE(buyer_id,message_id)
);
-- Older in-flight Workers must fail closed rather than attach one photo to an
-- arbitrary order after 0013 removes the single-open-order constraint.
CREATE TRIGGER receipt_target_guard BEFORE UPDATE OF receipt_message_id ON orders
WHEN NEW.receipt_message_id IS NOT NULL AND OLD.receipt_message_id IS NULL
 AND (SELECT COUNT(*) FROM orders WHERE buyer_id=NEW.buyer_id AND status='awaiting_receipt' AND cancelled_at IS NULL)>1
 AND NOT EXISTS(SELECT 1 FROM receipt_uploads WHERE buyer_id=NEW.buyer_id AND message_id=NEW.receipt_message_id AND selected_order_id=NEW.id)
BEGIN SELECT RAISE(ABORT,'Explicit receipt target required'); END;
