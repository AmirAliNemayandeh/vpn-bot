ALTER TABLE plans ADD COLUMN category TEXT NOT NULL DEFAULT 'legacy'
    CHECK (category IN ('legacy', 'unlimited', 'volume', 'custom'));

-- The existing volume columns require a positive integer. An unlimited plan's
-- category and order snapshot flag take precedence over its placeholder volume.
ALTER TABLE orders ADD COLUMN unlimited INTEGER NOT NULL DEFAULT 0
    CHECK (unlimited IN (0, 1));

UPDATE plans SET name = '۵۰ گیگابایت', price_toman = 300000, category = 'volume' WHERE id = 50;
UPDATE plans SET name = '۱۰۰ گیگابایت', price_toman = 600000, category = 'volume' WHERE id = 100;

INSERT INTO plans (id, name, price_toman, duration_days, volume_gb, category) VALUES
    (10, '۱۰ گیگابایت', 60000, 30, 10, 'volume'),
    (15, '۱۵ گیگابایت', 75000, 30, 15, 'volume'),
    (20, '۲۰ گیگابایت', 120000, 30, 20, 'volume'),
    (101, 'نامحدود یک‌ماهه · تک‌کاربره', 390000, 30, 1, 'unlimited'),
    (102, 'نامحدود یک‌ماهه · دوکاربره', 450000, 30, 1, 'unlimited'),
    (103, 'نامحدود سه‌ماهه · تک‌کاربره', 850000, 90, 1, 'unlimited'),
    (104, 'نامحدود سه‌ماهه · دوکاربره', 950000, 90, 1, 'unlimited');

CREATE TABLE custom_plan_inputs (
    user_id INTEGER PRIMARY KEY,
    token TEXT NOT NULL UNIQUE,
    bot_message_id INTEGER,
    volume_gb INTEGER CHECK (volume_gb > 0),
    source_message_id INTEGER
);

ALTER TABLE purchase_drafts ADD COLUMN custom_token TEXT;
CREATE UNIQUE INDEX purchase_draft_custom_token ON purchase_drafts(custom_token)
WHERE custom_token IS NOT NULL;
