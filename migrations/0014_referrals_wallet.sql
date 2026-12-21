ALTER TABLE users ADD COLUMN referred_by INTEGER REFERENCES users(telegram_user_id);
ALTER TABLE users ADD COLUMN referral_notified_at TEXT;
CREATE INDEX users_referrer ON users(referred_by,created_at);

CREATE TABLE wallet_accounts (
 user_id INTEGER PRIMARY KEY REFERENCES users(telegram_user_id),
 balance_toman INTEGER NOT NULL DEFAULT 0 CHECK(balance_toman >= 0)
);
INSERT INTO wallet_accounts(user_id) SELECT telegram_user_id FROM users;
CREATE TRIGGER wallet_new_user AFTER INSERT ON users BEGIN
 INSERT INTO wallet_accounts(user_id) VALUES(NEW.telegram_user_id);
END;
CREATE TABLE wallet_transactions (
 id TEXT PRIMARY KEY,
 user_id INTEGER NOT NULL REFERENCES users(telegram_user_id),
 amount_toman INTEGER NOT NULL CHECK(amount_toman <> 0),
 kind TEXT NOT NULL CHECK(kind IN ('topup','referral','purchase')),
 source_id TEXT NOT NULL,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 UNIQUE(kind,source_id)
);
CREATE INDEX wallet_transactions_user ON wallet_transactions(user_id,created_at);
CREATE TRIGGER wallet_apply_transaction AFTER INSERT ON wallet_transactions BEGIN
 UPDATE wallet_accounts SET balance_toman=balance_toman+NEW.amount_toman WHERE user_id=NEW.user_id;
END;

ALTER TABLE purchase_drafts ADD COLUMN payment_method TEXT NOT NULL DEFAULT 'card'
 CHECK(payment_method IN ('card','wallet'));
ALTER TABLE orders ADD COLUMN payment_method TEXT NOT NULL DEFAULT 'card'
 CHECK(payment_method IN ('card','wallet'));
CREATE TRIGGER wallet_purchase_guard BEFORE INSERT ON orders
WHEN NEW.payment_method='wallet' AND
 COALESCE((SELECT balance_toman FROM wallet_accounts WHERE user_id=NEW.buyer_id),0)<NEW.amount_toman
BEGIN SELECT RAISE(IGNORE); END;
CREATE TRIGGER wallet_purchase_debit AFTER INSERT ON orders
WHEN NEW.payment_method='wallet' BEGIN
 INSERT INTO wallet_transactions(id,user_id,amount_toman,kind,source_id)
 VALUES('buy:'||NEW.id,NEW.buyer_id,-NEW.amount_toman,'purchase',NEW.id);
END;
CREATE TRIGGER referral_delivered AFTER UPDATE OF status ON orders
WHEN NEW.status='delivered' AND OLD.status<>'delivered' BEGIN
 INSERT OR IGNORE INTO wallet_transactions(id,user_id,amount_toman,kind,source_id)
 SELECT 'ref:'||NEW.id,u.referred_by,NEW.amount_toman/5,'referral',NEW.id
 FROM users u WHERE u.telegram_user_id=NEW.buyer_id AND u.referred_by IS NOT NULL
 AND u.referred_by<>NEW.buyer_id AND NEW.amount_toman>=5;
END;

CREATE TABLE wallet_amount_inputs (
 user_id INTEGER PRIMARY KEY REFERENCES users(telegram_user_id),
 started_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE wallet_topups (
 id TEXT PRIMARY KEY,
 user_id INTEGER NOT NULL REFERENCES users(telegram_user_id),
 amount_toman INTEGER NOT NULL CHECK(amount_toman BETWEEN 1 AND 1000000000),
 source_message_id INTEGER NOT NULL,
 status TEXT NOT NULL DEFAULT 'draft'
 CHECK(status IN ('draft','awaiting_receipt','pending_review','approved','rejected','cancelled')),
 receipt_file_id TEXT,
 receipt_message_id INTEGER,
 approval_prompted_at TEXT,
 reviewed_by INTEGER,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 reviewed_at TEXT,
 UNIQUE(user_id,source_message_id),
 UNIQUE(user_id,receipt_message_id)
);
CREATE UNIQUE INDEX wallet_one_open_topup ON wallet_topups(user_id)
 WHERE status IN ('draft','awaiting_receipt','pending_review');
CREATE INDEX wallet_topups_review ON wallet_topups(status,created_at);
CREATE TABLE wallet_receipt_inputs (
 user_id INTEGER PRIMARY KEY REFERENCES users(telegram_user_id),
 topup_id TEXT NOT NULL REFERENCES wallet_topups(id)
);
CREATE TRIGGER wallet_topup_credit AFTER UPDATE OF status ON wallet_topups
WHEN NEW.status='approved' AND OLD.status<>'approved' BEGIN
 INSERT INTO wallet_transactions(id,user_id,amount_toman,kind,source_id)
 VALUES('top:'||NEW.id,NEW.user_id,NEW.amount_toman,'topup',NEW.id);
END;
