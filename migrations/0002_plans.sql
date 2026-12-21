CREATE TABLE IF NOT EXISTS plans (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    price_toman INTEGER NOT NULL CHECK (price_toman > 0),
    duration_days INTEGER NOT NULL CHECK (duration_days > 0),
    volume_gb INTEGER NOT NULL CHECK (volume_gb > 0),
    active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1))
);

INSERT OR IGNORE INTO plans (id, name, price_toman, duration_days, volume_gb) VALUES
    (25, 'پلن ۲۵ گیگ', 175000, 30, 25),
    (50, 'پلن ۵۰ گیگ', 320000, 30, 50),
    (100, 'پلن ۱۰۰ گیگ', 600000, 30, 100);
