"""Usage event store (SQLite) and aggregations."""
from __future__ import annotations

import sqlite3
import time
from pathlib import Path

from .prices import cost_usd, load_prices

SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
  id TEXT PRIMARY KEY,
  ts REAL NOT NULL,
  project TEXT NOT NULL,
  model TEXT NOT NULL,
  kind TEXT NOT NULL,
  input_tokens INTEGER NOT NULL,
  output_tokens INTEGER NOT NULL,
  cost_usd REAL
);
CREATE INDEX IF NOT EXISTS idx_events_ts ON events(ts);
CREATE INDEX IF NOT EXISTS idx_events_project ON events(project);
"""


class UsageStore:
    def __init__(self, data_dir: str | Path) -> None:
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.data_dir / "usage.db"
        self.prices = load_prices(self.data_dir)
        with sqlite3.connect(self.db_path) as db:
            db.executescript(SCHEMA)

    def add_event(self, event: dict) -> bool:
        """Insert one event; True when new, False when it was a duplicate."""
        cost = cost_usd(event["model"], event["input_tokens"], event["output_tokens"], self.prices)
        with sqlite3.connect(self.db_path) as db:
            cur = db.execute(
                "INSERT OR IGNORE INTO events VALUES (?,?,?,?,?,?,?,?)",
                (event["id"], event["ts"], event["project"], event["model"],
                 event.get("kind", "completion"), event["input_tokens"],
                 event["output_tokens"], cost),
            )
        return cur.rowcount == 1

    def add_events(self, events: list[dict]) -> dict:
        added = sum(1 for e in events if self.add_event(e))
        return {"added": added, "duplicates": len(events) - added}

    def _q(self, sql: str, args: tuple = ()) -> list[dict]:
        with sqlite3.connect(self.db_path) as db:
            db.row_factory = sqlite3.Row
            return [dict(r) for r in db.execute(sql, args).fetchall()]

    def summary(self) -> dict:
        row = self._q(
            """SELECT COUNT(*) AS events, COALESCE(SUM(input_tokens),0) AS input_tokens,
                      COALESCE(SUM(output_tokens),0) AS output_tokens,
                      COALESCE(SUM(cost_usd),0) AS cost_usd,
                      SUM(CASE WHEN cost_usd IS NULL THEN 1 ELSE 0 END) AS unpriced
               FROM events"""
        )[0]
        row["cost_usd"] = round(row["cost_usd"] or 0.0, 4)
        return row

    def by_project(self) -> list[dict]:
        return self._q(
            """SELECT project, COUNT(*) AS events,
                      SUM(input_tokens) AS input_tokens, SUM(output_tokens) AS output_tokens,
                      ROUND(SUM(cost_usd),4) AS cost_usd
               FROM events GROUP BY project ORDER BY cost_usd DESC NULLS LAST"""
        )

    def by_model(self) -> list[dict]:
        return self._q(
            """SELECT model, COUNT(*) AS events,
                      SUM(input_tokens) AS input_tokens, SUM(output_tokens) AS output_tokens,
                      ROUND(SUM(cost_usd),4) AS cost_usd,
                      SUM(CASE WHEN cost_usd IS NULL THEN 1 ELSE 0 END) AS unpriced
               FROM events GROUP BY model ORDER BY cost_usd DESC NULLS LAST"""
        )

    def daily(self, days: int = 14) -> list[dict]:
        since = time.time() - days * 86400
        return self._q(
            """SELECT strftime('%Y-%m-%d', ts, 'unixepoch') AS day,
                      ROUND(SUM(cost_usd),4) AS cost_usd,
                      SUM(input_tokens) + SUM(output_tokens) AS tokens
               FROM events WHERE ts >= ? GROUP BY day ORDER BY day""",
            (since,),
        )

    def clear(self) -> int:
        """Delete every stored usage event. Returns rows removed."""
        with sqlite3.connect(self.db_path) as db:
            cur = db.execute("DELETE FROM events")
            return cur.rowcount

    def recent(self, limit: int = 20) -> list[dict]:
        return self._q(
            "SELECT * FROM events ORDER BY ts DESC LIMIT ?", (limit,)
        )
