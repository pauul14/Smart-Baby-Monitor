"""SQLite storage (stdlib sqlite3). One connection guarded by a lock; WAL mode.

Idempotency: readings and events are unique per (device_id, boot_id, seq), so a
device retry after a lost response never creates duplicates.
"""
from __future__ import annotations

import json
import pathlib
import sqlite3
import threading

SCHEMA = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS devices (
    device_id TEXT PRIMARY KEY,
    last_seen_ms INTEGER,
    last_boot_id INTEGER,
    last_uptime_ms INTEGER,
    last_status_json TEXT,
    last_cfg_json TEXT,
    online INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS readings (
    id INTEGER PRIMARY KEY,
    device_id TEXT NOT NULL, boot_id INTEGER NOT NULL, seq INTEGER NOT NULL,
    captured_at_ms INTEGER NOT NULL, received_at_ms INTEGER NOT NULL, uptime_ms INTEGER NOT NULL,
    temp_c REAL, rh_pct REAL, lux REAL, prox INTEGER, tilt_deg REAL,
    q_temp TEXT, q_rh TEXT, q_light TEXT, q_prox TEXT, q_imu TEXT,
    UNIQUE(device_id, boot_id, seq)
);
CREATE INDEX IF NOT EXISTS readings_time ON readings(captured_at_ms);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY,
    device_id TEXT NOT NULL, boot_id INTEGER NOT NULL, seq INTEGER NOT NULL,
    captured_at_ms INTEGER NOT NULL, received_at_ms INTEGER NOT NULL, uptime_ms INTEGER NOT NULL,
    type TEXT NOT NULL, state TEXT NOT NULL, value REAL, confidence REAL, ref_seq INTEGER,
    detail TEXT, source TEXT NOT NULL DEFAULT 'device',
    UNIQUE(device_id, boot_id, seq)
);
CREATE INDEX IF NOT EXISTS events_time ON events(captured_at_ms);
CREATE TABLE IF NOT EXISTS status_log (
    id INTEGER PRIMARY KEY, device_id TEXT NOT NULL, received_at_ms INTEGER NOT NULL,
    boot_id INTEGER NOT NULL, uptime_ms INTEGER NOT NULL, state TEXT NOT NULL, json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY,
    device_id TEXT NOT NULL, kind TEXT NOT NULL, priority TEXT NOT NULL,
    title TEXT NOT NULL, body TEXT NOT NULL,
    event_id INTEGER REFERENCES events(id),
    created_at_ms INTEGER NOT NULL, updated_at_ms INTEGER NOT NULL,
    occurrences INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL DEFAULT 'open',          -- open | acknowledged | resolved
    acked_at_ms INTEGER, acked_by TEXT, resolved_at_ms INTEGER
);
CREATE INDEX IF NOT EXISTS alerts_kind ON alerts(device_id, kind, created_at_ms);
CREATE TABLE IF NOT EXISTS acks (
    id INTEGER PRIMARY KEY,
    alert_id INTEGER NOT NULL REFERENCES alerts(id),
    actor TEXT NOT NULL, at_ms INTEGER NOT NULL,
    delivered_to_device_ms INTEGER
);
CREATE TABLE IF NOT EXISTS deliveries (
    id INTEGER PRIMARY KEY,
    alert_id INTEGER NOT NULL REFERENCES alerts(id),
    client_id TEXT NOT NULL, notified_at_client_ms INTEGER NOT NULL,
    client_offset_ms INTEGER, received_at_ms INTEGER NOT NULL,
    UNIQUE(alert_id, client_id)
);
"""


class Store:
    def __init__(self, path: pathlib.Path | str):
        if str(path) != ":memory:":
            pathlib.Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        self.lock = threading.RLock()
        with self.lock:
            self.conn.executescript(SCHEMA)

    # -- helpers -------------------------------------------------------------
    def q(self, sql: str, args=()) -> list[dict]:
        with self.lock:
            return [dict(r) for r in self.conn.execute(sql, args).fetchall()]

    def one(self, sql: str, args=()) -> dict | None:
        rows = self.q(sql, args)
        return rows[0] if rows else None

    def tx(self):
        return _Tx(self)


class _Tx:
    def __init__(self, store: Store):
        self.s = store

    def __enter__(self):
        self.s.lock.acquire()
        self.s.conn.execute("BEGIN IMMEDIATE")
        return self.s.conn

    def __exit__(self, et, ev, tb):
        try:
            self.s.conn.execute("ROLLBACK" if et else "COMMIT")
        finally:
            self.s.lock.release()
        return False


def dumps(obj) -> str:
    return json.dumps(obj, separators=(",", ":"), sort_keys=True)
