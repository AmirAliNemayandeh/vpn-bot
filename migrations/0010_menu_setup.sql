-- Only a SHA-256 verifier is stored. The single-use token stays in CLI memory.
CREATE TABLE menu_setup_jobs (
 id TEXT PRIMARY KEY,
 token_digest TEXT NOT NULL UNIQUE,
 expires_at INTEGER NOT NULL,
 status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','applying','complete','needs_review')),
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 claimed_at TEXT,
 finished_at TEXT
);
