CREATE TABLE stock_alert_state (
 plan_id INTEGER PRIMARY KEY REFERENCES plans(id),
 last_available INTEGER NOT NULL,
 armed INTEGER NOT NULL DEFAULT 0,
 claim_id TEXT,
 send_state TEXT CHECK(send_state IN ('sending','sent','needs_review')),
 notified_at TEXT
);
INSERT INTO stock_alert_state(plan_id,last_available,armed)
SELECT p.id,COUNT(i.id),CASE WHEN COUNT(i.id)>0 THEN 1 ELSE 0 END
FROM plans p LEFT JOIN inventory_items i ON i.plan_id=p.id AND i.status='available' GROUP BY p.id;
ALTER TABLE support_messages ADD COLUMN reconciled_at TEXT;
ALTER TABLE support_messages ADD COLUMN reconciled_by INTEGER;
CREATE TABLE support_input_actions (
 source_key TEXT PRIMARY KEY,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
