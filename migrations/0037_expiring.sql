-- The last state the panel reported for each paid service, and when the owner last reminded its customer.
ALTER TABLE panel_clients ADD COLUMN status TEXT;
ALTER TABLE panel_clients ADD COLUMN expire TEXT;
ALTER TABLE panel_clients ADD COLUMN limit_bytes INTEGER NOT NULL DEFAULT 0;
ALTER TABLE panel_clients ADD COLUMN current_bytes INTEGER NOT NULL DEFAULT 0;
ALTER TABLE panel_clients ADD COLUMN nudged_at TEXT;
