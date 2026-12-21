-- Manual renewal workflow. Apply after 0014 and before deploying the renewal Worker.
CREATE TABLE renewals (
 id TEXT PRIMARY KEY CHECK(length(id)=32),
 order_id TEXT NOT NULL REFERENCES orders(id),
 buyer_id INTEGER NOT NULL REFERENCES users(telegram_user_id),
 amount_toman INTEGER NOT NULL CHECK(amount_toman>0),
 duration_days INTEGER NOT NULL CHECK(duration_days>0),
 volume_gb INTEGER NOT NULL CHECK(volume_gb>0),
 source_callback_id TEXT NOT NULL UNIQUE,
 status TEXT NOT NULL DEFAULT 'awaiting_receipt'
  CHECK(status IN ('awaiting_receipt','pending_review','payment_verified','completed','rejected')),
 receipt_file_id TEXT,
 receipt_message_id INTEGER,
 approval_prompted_at TEXT,
 reviewed_by INTEGER,
 payment_verified_at TEXT,
 completion_prompted_at TEXT,
 completed_by INTEGER,
 completed_at TEXT,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 UNIQUE(buyer_id,receipt_message_id)
);
CREATE UNIQUE INDEX one_open_renewal_per_order ON renewals(order_id)
 WHERE status IN ('awaiting_receipt','pending_review','payment_verified');
CREATE INDEX renewals_buyer ON renewals(buyer_id,created_at);
CREATE INDEX renewals_admin ON renewals(status,created_at);
CREATE TABLE renewal_receipt_inputs (
 user_id INTEGER PRIMARY KEY REFERENCES users(telegram_user_id),
 renewal_id TEXT NOT NULL REFERENCES renewals(id)
);
CREATE TRIGGER renewal_referral_commission AFTER UPDATE OF status ON renewals
WHEN NEW.status='completed' AND OLD.status<>'completed' BEGIN
 INSERT OR IGNORE INTO wallet_transactions(id,user_id,amount_toman,kind,source_id)
 SELECT 'ren-ref:'||NEW.id,u.referred_by,NEW.amount_toman/5,'referral','renew:'||NEW.id
 FROM users u WHERE u.telegram_user_id=NEW.buyer_id AND u.referred_by IS NOT NULL
 AND u.referred_by<>NEW.buyer_id AND NEW.amount_toman>=5;
END;
