"""SQLite request log with token usage and cost accounting."""
from __future__ import annotations

import sqlite3
import threading
import time
from pathlib import Path

_SCHEMA = """
CREATE TABLE IF NOT EXISTS requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL,
    client_key TEXT NOT NULL,
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    input_tokens INTEGER NOT NULL,
    output_tokens INTEGER NOT NULL,
    cost_usd REAL NOT NULL,
    cached INTEGER NOT NULL,
    status TEXT NOT NULL,
    latency_ms REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_requests_ts ON requests(ts);
"""


class Ledger:
    def __init__(self, path: str | Path = "gateway.db") -> None:
        self.conn = sqlite3.connect(str(path), check_same_thread=False)
        self._lock = threading.Lock()
        self.conn.executescript(_SCHEMA)

    def close(self) -> None:
        self.conn.close()

    def record(self, *, client_key: str, provider: str, model: str,
               input_tokens: int, output_tokens: int, cost_usd: float,
               cached: bool, status: str, latency_ms: float) -> None:
        with self._lock:
            self.conn.execute(
            "INSERT INTO requests (ts, client_key, provider, model, input_tokens,"
            " output_tokens, cost_usd, cached, status, latency_ms)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (time.time(), client_key, provider, model, input_tokens,
             output_tokens, cost_usd, int(cached), status, latency_ms),
            )
            self.conn.commit()

    def usage(self, client_key: str | None = None) -> dict:
        where = "WHERE client_key = ?" if client_key else ""
        params = (client_key,) if client_key else ()
        row = self.conn.execute(
            f"SELECT COUNT(*), COALESCE(SUM(input_tokens),0),"
            f" COALESCE(SUM(output_tokens),0), COALESCE(SUM(cost_usd),0)"
            f" FROM requests {where}", params,
        ).fetchone()
        return {
            "requests": row[0],
            "input_tokens": row[1],
            "output_tokens": row[2],
            "cost_usd": round(row[3], 6),
        }
