"""SQLite محلي: الذاكرة والملاحظات والمهام والتذكيرات."""
from __future__ import annotations

import sqlite3
import threading
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS memories(id INTEGER PRIMARY KEY, content TEXT NOT NULL, category TEXT NOT NULL DEFAULT 'general', created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS notes(id INTEGER PRIMARY KEY, content TEXT NOT NULL, created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS todos(id INTEGER PRIMARY KEY, content TEXT NOT NULL, done INTEGER NOT NULL DEFAULT 0, created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS reminders(id INTEGER PRIMARY KEY, content TEXT NOT NULL, due REAL NOT NULL, kind TEXT NOT NULL, delivered INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS app_usage(day TEXT NOT NULL, app TEXT NOT NULL, seconds INTEGER NOT NULL, PRIMARY KEY(day, app));
CREATE TABLE IF NOT EXISTS learned(id INTEGER PRIMARY KEY, kind TEXT NOT NULL, key TEXT NOT NULL, value TEXT NOT NULL, label TEXT NOT NULL DEFAULT '', seen INTEGER NOT NULL DEFAULT 1, created REAL NOT NULL, UNIQUE(kind, key));
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""


class DB:
    def __init__(self, path: Path | str):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._con = sqlite3.connect(str(path), check_same_thread=False)
        self._con.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock, self._con:
            self._con.executescript(SCHEMA)

    def run(self, sql: str, *args) -> sqlite3.Cursor:
        with self._lock, self._con:
            return self._con.execute(sql, args)

    def all(self, sql: str, *args) -> list[dict]:
        with self._lock:
            return [dict(r) for r in self._con.execute(sql, args).fetchall()]

    def one(self, sql: str, *args) -> dict | None:
        rows = self.all(sql, *args)
        return rows[0] if rows else None

    def close(self) -> None:
        self._con.close()
