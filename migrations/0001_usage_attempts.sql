CREATE TABLE IF NOT EXISTS usage_attempts (
    id INTEGER PRIMARY KEY,
    day TEXT NOT NULL,
    started_at TEXT NOT NULL,
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    price_version TEXT NOT NULL,
    usage TEXT,
    tokens INTEGER NOT NULL DEFAULT 0,
    cost_nanodollars INTEGER,
    settled INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS usage_day ON usage_attempts (day);
