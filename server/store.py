"""Progress, answer drafts and notes, in one SQLite file."""
import sqlite3
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS exercise (
  id TEXT PRIMARY KEY, completed_at REAL, attempts INTEGER NOT NULL DEFAULT 0,
  hints INTEGER NOT NULL DEFAULT 0, revealed INTEGER NOT NULL DEFAULT 0,
  draft TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS note (lesson TEXT PRIMARY KEY, body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS kv (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""


class Store:
    def __init__(self, path):
        self.db = sqlite3.connect(path, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript(SCHEMA)

    def _touch(self, ex):
        self.db.execute("INSERT OR IGNORE INTO exercise(id) VALUES (?)", (ex,))

    def attempt(self, ex):
        self._touch(ex)
        self.db.execute("UPDATE exercise SET attempts = attempts + 1 WHERE id = ?", (ex,))

    def complete(self, ex):
        self._touch(ex)
        self.db.execute(
            "UPDATE exercise SET completed_at = COALESCE(completed_at, ?) WHERE id = ?",
            (time.time(), ex),
        )

    def hints(self, ex, count):
        self._touch(ex)
        self.db.execute("UPDATE exercise SET hints = MAX(hints, ?) WHERE id = ?", (count, ex))

    def reveal(self, ex):
        self._touch(ex)
        self.db.execute("UPDATE exercise SET revealed = 1 WHERE id = ?", (ex,))

    def draft(self, ex, text):
        self._touch(ex)
        self.db.execute("UPDATE exercise SET draft = ? WHERE id = ?", (text, ex))

    def note(self, lesson, body):
        self.db.execute("INSERT OR REPLACE INTO note VALUES (?, ?)", (lesson, body))

    def set(self, key, value):
        self.db.execute("INSERT OR REPLACE INTO kv VALUES (?, ?)", (key, value))

    def get(self, key):
        row = self.db.execute("SELECT value FROM kv WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else None

    def snapshot(self):
        return {
            "exercises": {r["id"]: dict(r) for r in self.db.execute("SELECT * FROM exercise")},
            "notes": {r["lesson"]: r["body"] for r in self.db.execute("SELECT * FROM note")},
            "position": self.get("position"),
        }

    def clear(self):
        self.db.executescript("DELETE FROM exercise; DELETE FROM note; DELETE FROM kv;")
