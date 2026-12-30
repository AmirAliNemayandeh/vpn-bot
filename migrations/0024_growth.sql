-- Scheduled reports, reminders, broadcasts, owner gifts and blocked users.
CREATE TABLE job_runs (
    job TEXT NOT NULL,
    day TEXT NOT NULL,
    PRIMARY KEY (job, day)
);
CREATE TABLE reminders_sent (
    user_id INTEGER NOT NULL,
    kind TEXT NOT NULL,
    ref TEXT NOT NULL,
    sent_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (user_id, kind, ref)
);
CREATE TABLE broadcasts (
    id TEXT PRIMARY KEY,
    admin_id INTEGER NOT NULL,
    segment TEXT NOT NULL,
    body TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE broadcast_queue (
    broadcast_id TEXT NOT NULL,
    user_id INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'queued' CHECK (status IN ('queued','sent','failed')),
    PRIMARY KEY (broadcast_id, user_id)
);
CREATE INDEX broadcast_queue_status ON broadcast_queue(status);
-- Gifts are owner credit, kept apart from paid top-ups so income stays honest.
CREATE TABLE wallet_gifts (
    id TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(telegram_user_id),
    amount_toman INTEGER NOT NULL CHECK (amount_toman BETWEEN 1 AND 100000000),
    admin_id INTEGER NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TRIGGER wallet_gift_credit AFTER INSERT ON wallet_gifts BEGIN
    UPDATE wallet_accounts SET balance_toman=balance_toman+NEW.amount_toman WHERE user_id=NEW.user_id;
END;
CREATE TABLE blocked_users (
    user_id INTEGER PRIMARY KEY,
    admin_id INTEGER NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
