-- One row per photo customers send, to spot a receipt that is used twice.
CREATE TABLE receipt_photos (
    user_id INTEGER NOT NULL,
    message_id INTEGER NOT NULL,
    unique_id TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (user_id, message_id)
);
CREATE INDEX receipt_photos_unique ON receipt_photos(unique_id);
