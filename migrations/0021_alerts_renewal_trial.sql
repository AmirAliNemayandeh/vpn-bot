-- One warning per service period, idempotent panel renewals and one free trial per user.
CREATE TABLE usage_alerts (
  order_id TEXT NOT NULL,
  kind TEXT NOT NULL,
  period TEXT NOT NULL,
  sent_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (order_id, kind, period)
);
CREATE TABLE renewal_targets (
  renewal_id TEXT PRIMARY KEY,
  limit_bytes INTEGER NOT NULL,
  expire TEXT,
  hold_seconds INTEGER,
  applied_at TEXT
);
CREATE TABLE trial_accounts (
  user_id INTEGER PRIMARY KEY,
  username TEXT NOT NULL,
  used_bytes INTEGER NOT NULL DEFAULT 0,
  synced_at TEXT,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
