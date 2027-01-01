-- The owner's own panel password (only a keyed hash) and recent wrong guesses.
CREATE TABLE panel_password (
    id INTEGER PRIMARY KEY CHECK(id=1),
    salt TEXT NOT NULL DEFAULT '',
    hash TEXT NOT NULL DEFAULT '',
    asked_at TEXT
);
CREATE TABLE panel_attempts (at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
