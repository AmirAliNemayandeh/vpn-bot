-- No message bodies, links, receipts or credentials are stored here.
-- A claim precedes each admin notification; unknown results are never retried.
CREATE TABLE admin_notifications (
 event_key TEXT NOT NULL,
 admin_id INTEGER NOT NULL,
 state TEXT NOT NULL CHECK (state IN ('sending','sent','needs_review')),
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 finished_at TEXT,
 PRIMARY KEY (event_key,admin_id)
);
