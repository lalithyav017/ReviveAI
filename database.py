"""
ReviveAI - Database layer
-------------------------
Uses Python's built-in `sqlite3` module only - no external ORM required,
so there is nothing extra to install or configure for persistence.
"""

import os
import sqlite3
from contextlib import contextmanager

from config import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS customers (
    id          TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    email       TEXT NOT NULL,
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS transactions (
    id                TEXT PRIMARY KEY,
    customer_id       TEXT NOT NULL,
    product_name      TEXT NOT NULL,
    amount            REAL NOT NULL,
    currency          TEXT NOT NULL DEFAULT 'USD',
    event_type        TEXT NOT NULL,              -- payment_failed | cart_abandoned
    failure_reason    TEXT NOT NULL,
    status            TEXT NOT NULL DEFAULT 'pending',  -- pending|in_progress|recovered|lost
    recovery_score    REAL NOT NULL DEFAULT 0,
    checkout_url      TEXT,
    attempts_made     INTEGER NOT NULL DEFAULT 0,
    next_action_at    REAL NOT NULL DEFAULT 0,      -- unix timestamp
    created_at        TEXT NOT NULL,
    updated_at        TEXT NOT NULL,
    recovered_at      TEXT,
    FOREIGN KEY (customer_id) REFERENCES customers (id)
);

CREATE TABLE IF NOT EXISTS recovery_attempts (
    id              TEXT PRIMARY KEY,
    transaction_id  TEXT NOT NULL,
    attempt_number  INTEGER NOT NULL,
    channel         TEXT NOT NULL,
    subject         TEXT NOT NULL,
    message         TEXT NOT NULL,
    offer           TEXT,
    generated_by    TEXT NOT NULL,   -- 'openai' | 'rule_based'
    sent_at         TEXT NOT NULL,
    FOREIGN KEY (transaction_id) REFERENCES transactions (id)
);
"""


def init_db():
    """Create the database file and tables if they do not already exist."""
    os.makedirs(os.path.dirname(config.DB_PATH), exist_ok=True)
    with get_connection() as conn:
        conn.executescript(SCHEMA)
        conn.commit()


def get_connection():
    """Return a new sqlite3 connection with row access by column name."""
    conn = sqlite3.connect(config.DB_PATH, timeout=10, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def db_cursor():
    """Context manager yielding a cursor and committing/closing automatically."""
    conn = get_connection()
    try:
        cur = conn.cursor()
        yield cur
        conn.commit()
    finally:
        conn.close()
