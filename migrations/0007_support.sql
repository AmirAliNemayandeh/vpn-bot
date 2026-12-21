CREATE TABLE support_tickets (
 id TEXT PRIMARY KEY,
 buyer_id INTEGER NOT NULL,
 order_id TEXT REFERENCES orders(id),
 status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open','closed')),
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 closed_at TEXT,
 closed_by INTEGER
);
CREATE INDEX support_tickets_buyer ON support_tickets(buyer_id,created_at,id);
CREATE TABLE support_messages (
 id TEXT PRIMARY KEY,
 ticket_id TEXT NOT NULL REFERENCES support_tickets(id),
 sender_id INTEGER NOT NULL,
 source_message_id INTEGER NOT NULL,
 direction TEXT NOT NULL CHECK(direction IN ('buyer','admin')),
 body TEXT NOT NULL,
 photo_file_id TEXT,
 delivery_state TEXT NOT NULL DEFAULT 'queued' CHECK(delivery_state IN ('queued','sending','sent','needs_review')),
 ack_state TEXT NOT NULL DEFAULT 'queued' CHECK(ack_state IN ('queued','sending','sent','needs_review')),
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 sent_at TEXT,
 UNIQUE(sender_id,source_message_id)
);
CREATE INDEX support_messages_ticket ON support_messages(ticket_id,created_at,id);
CREATE TABLE interaction_state (
 user_id INTEGER PRIMARY KEY,
 kind TEXT NOT NULL CHECK(kind IN ('support_new','support_followup','admin_reply')),
 target_id TEXT NOT NULL,
 order_id TEXT REFERENCES orders(id),
 started_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
