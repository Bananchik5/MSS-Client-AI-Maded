"""Simple SQLite cache for scan/mod results."""
from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path

from core.config import DATA_DIR

DB_PATH = DATA_DIR / "cache.db"


class CacheDB:
    def __init__(self) -> None:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init()

    def _init(self) -> None:
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS servers (
                ip TEXT, port INTEGER, data TEXT, ts REAL,
                PRIMARY KEY (ip, port)
            );
            CREATE TABLE IF NOT EXISTS activity (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                action TEXT, detail TEXT, ts REAL
            );
            CREATE TABLE IF NOT EXISTS profiles (
                name TEXT PRIMARY KEY, data TEXT
            );
            """
        )
        self._conn.commit()

    def log_activity(self, action: str, detail: str = "") -> None:
        self._conn.execute(
            "INSERT INTO activity (action, detail, ts) VALUES (?, ?, ?)",
            (action, detail, time.time()),
        )
        self._conn.commit()

    def recent_activity(self, limit: int = 20) -> list[dict]:
        cur = self._conn.execute(
            "SELECT action, detail, ts FROM activity ORDER BY ts DESC LIMIT ?",
            (limit,),
        )
        return [dict(r) for r in cur.fetchall()]

    def save_server(self, ip: str, port: int, data: dict) -> None:
        self._conn.execute(
            "INSERT OR REPLACE INTO servers (ip, port, data, ts) VALUES (?, ?, ?, ?)",
            (ip, port, json.dumps(data, ensure_ascii=False), time.time()),
        )
        self._conn.commit()

    def count_servers(self) -> int:
        cur = self._conn.execute("SELECT COUNT(*) FROM servers")
        return cur.fetchone()[0]

    def save_profile(self, name: str, data: dict) -> None:
        self._conn.execute(
            "INSERT OR REPLACE INTO profiles (name, data) VALUES (?, ?)",
            (name, json.dumps(data, ensure_ascii=False)),
        )
        self._conn.commit()

    def load_profiles(self) -> dict[str, dict]:
        cur = self._conn.execute("SELECT name, data FROM profiles")
        return {r["name"]: json.loads(r["data"]) for r in cur.fetchall()}

    def close(self) -> None:
        self._conn.close()
