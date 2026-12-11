"""SQLite persistence: conversation sessions, captured leads and processed message ids."""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Session:
    wa_id: str
    state: str = "new"
    data: dict = field(default_factory=dict)
    updated_at: float = 0.0
    human_until: float = 0.0


class Store:
    def __init__(self, path: Path | str = ":memory:") -> None:
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._db = sqlite3.connect(str(path), check_same_thread=False)
        self._db.executescript(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                wa_id TEXT PRIMARY KEY,
                state TEXT NOT NULL,
                data TEXT NOT NULL,
                updated_at REAL NOT NULL,
                human_until REAL NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS leads (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at REAL NOT NULL,
                wa_id TEXT NOT NULL,
                profile_name TEXT,
                business TEXT,
                business_type TEXT,
                need TEXT
            );
            CREATE TABLE IF NOT EXISTS processed (
                message_id TEXT PRIMARY KEY,
                seen_at REAL NOT NULL
            );
            """
        )
        self._db.commit()

    # --- sessions ---------------------------------------------------------
    def get_session(self, wa_id: str) -> Session:
        with self._lock:
            row = self._db.execute(
                "SELECT state, data, updated_at, human_until FROM sessions WHERE wa_id = ?", (wa_id,)
            ).fetchone()
        if not row:
            return Session(wa_id=wa_id)
        return Session(wa_id, row[0], json.loads(row[1]), row[2], row[3])

    def save_session(self, s: Session, now: float | None = None) -> None:
        s.updated_at = time.time() if now is None else now
        with self._lock:
            self._db.execute(
                "INSERT INTO sessions (wa_id, state, data, updated_at, human_until) VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT(wa_id) DO UPDATE SET state=excluded.state, data=excluded.data, "
                "updated_at=excluded.updated_at, human_until=excluded.human_until",
                (s.wa_id, s.state, json.dumps(s.data, ensure_ascii=False), s.updated_at, s.human_until),
            )
            self._db.commit()

    # --- leads ------------------------------------------------------------
    def add_lead(self, wa_id: str, profile_name: str, business: str, business_type: str, need: str) -> int:
        with self._lock:
            cur = self._db.execute(
                "INSERT INTO leads (created_at, wa_id, profile_name, business, business_type, need) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (time.time(), wa_id, profile_name, business, business_type, need),
            )
            self._db.commit()
            return int(cur.lastrowid)

    def leads(self) -> list[dict]:
        with self._lock:
            rows = self._db.execute(
                "SELECT id, created_at, wa_id, profile_name, business, business_type, need FROM leads ORDER BY id"
            ).fetchall()
        keys = ("id", "created_at", "wa_id", "profile_name", "business", "business_type", "need")
        return [dict(zip(keys, r)) for r in rows]

    # --- idempotency ------------------------------------------------------
    def first_time_seen(self, message_id: str) -> bool:
        """Record a message id; False if it was already processed (Meta retries webhooks)."""
        if not message_id:
            return True
        with self._lock:
            try:
                self._db.execute("INSERT INTO processed (message_id, seen_at) VALUES (?, ?)", (message_id, time.time()))
                self._db.commit()
                return True
            except sqlite3.IntegrityError:
                return False
