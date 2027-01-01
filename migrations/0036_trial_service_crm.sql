-- A test account the customer can name and turn into a paid service on the same link.
ALTER TABLE trial_accounts ADD COLUMN name TEXT;
ALTER TABLE trial_accounts ADD COLUMN name_asked_at TEXT;
ALTER TABLE trial_accounts ADD COLUMN upgrade_wanted_at TEXT;
ALTER TABLE trial_accounts ADD COLUMN upgrade_order TEXT;
ALTER TABLE trial_accounts ADD COLUMN up_saved INTEGER NOT NULL DEFAULT 0;
ALTER TABLE trial_accounts ADD COLUMN up_limit INTEGER;
ALTER TABLE trial_accounts ADD COLUMN up_expire TEXT;
ALTER TABLE trial_accounts ADD COLUMN up_hold INTEGER;
-- The next order after pressing "renew the test" belongs to it, however it was placed.
CREATE TRIGGER trial_upgrade_claim AFTER INSERT ON orders BEGIN
    UPDATE trial_accounts SET upgrade_order=NEW.id, upgrade_wanted_at=NULL, up_saved=0
    WHERE user_id=NEW.buyer_id AND upgrade_wanted_at>datetime('now','-1 day')
      AND (upgrade_order IS NULL OR upgrade_order IN (SELECT id FROM orders WHERE status='rejected' OR cancelled_at IS NOT NULL));
END;
-- The owner's own follow-up of a customer.
CREATE TABLE crm_notes (
    user_id INTEGER PRIMARY KEY,
    stage TEXT NOT NULL DEFAULT 'new',
    note TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
