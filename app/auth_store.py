"""Login attempts and the session counter, in a small database of their own.

It is separate from your money database, so restoring a backup of your records
never changes who is locked out or logged in.
"""
import sqlite3
import time
from contextlib import closing

SCHEMA = """
CREATE TABLE IF NOT EXISTS attempts (id INTEGER PRIMARY KEY, key TEXT NOT NULL, at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS state (name TEXT PRIMARY KEY, value INTEGER NOT NULL);
"""


def connect(path):
    connection = sqlite3.connect(path, timeout=5, isolation_level=None)
    connection.executescript(SCHEMA)
    return closing(connection)


def reserve(path, limits, window):
    """Count one login attempt BEFORE the password is checked.

    limits is [(key, maximum), ...]. Returns (ids, 0) if allowed, or
    (None, seconds_to_wait). A refused attempt is not counted, so a lock always
    ends by itself. BEGIN IMMEDIATE stops parallel requests slipping past.
    """
    now = time.time()
    with connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("DELETE FROM attempts WHERE at <= ?", (now - window,))
        wait = 0
        for key, maximum in limits:
            count, oldest = db.execute(
                "SELECT COUNT(*), MIN(at) FROM attempts WHERE key = ?", (key,)).fetchone()
            if count >= maximum:
                wait = max(wait, int(oldest + window - now) + 1)
        if wait:
            db.execute("COMMIT")
            return None, wait
        ids = [db.execute("INSERT INTO attempts (key, at) VALUES (?, ?)", (key, now)).lastrowid
               for key, _ in limits]
        db.execute("COMMIT")
    return ids, 0


def succeeded(path, ids, own_key):
    """A right password is not a failure: forget it, and this client's mistakes."""
    with connect(path) as db:
        db.executemany("DELETE FROM attempts WHERE id = ?", [(i,) for i in ids])
        db.execute("DELETE FROM attempts WHERE key = ?", (own_key,))


def clear_attempts(path):
    with connect(path) as db:
        db.execute("DELETE FROM attempts")


def epoch(path):
    """Sessions remember this number. Raising it ends all of them."""
    with connect(path) as db:
        row = db.execute("SELECT value FROM state WHERE name = 'epoch'").fetchone()
    return row[0] if row else 0


def end_all_sessions(path):
    with connect(path) as db:
        db.execute("INSERT INTO state (name, value) VALUES ('epoch', 1) "
                   "ON CONFLICT (name) DO UPDATE SET value = value + 1")
