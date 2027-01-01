-- Devices of the owner that asked for notifications, the server's signing key and the latest notice.
CREATE TABLE push_subscriptions (
    endpoint TEXT PRIMARY KEY,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE panel_keys (id INTEGER PRIMARY KEY CHECK(id=1), private_jwk TEXT NOT NULL);
CREATE TABLE push_notes (id INTEGER PRIMARY KEY CHECK(id=1), title TEXT NOT NULL, body TEXT NOT NULL);
