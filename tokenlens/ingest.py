"""Ingest usage events from JSONL and CSV, plus a demo data generator.

Event shape: {id, ts, project, model, kind, input_tokens, output_tokens}.
Importers map vendor exports onto that shape; costs are computed at insert
time from the price table, so a price edit re-prices nothing retroactively
(re-ingest after clearing if you want that).
"""
from __future__ import annotations

import csv
import hashlib
import json
import random
import time
from pathlib import Path


def _event_id(*parts: object) -> str:
    return hashlib.sha256("|".join(str(p) for p in parts).encode()).hexdigest()[:24]


def load_jsonl(path: str | Path, project: str) -> list[dict]:
    """One JSON object per line with model/input_tokens/output_tokens and
    optionally ts, kind, id."""
    events = []
    for i, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines()):
        if not line.strip():
            continue
        raw = json.loads(line)
        events.append({
            "id": raw.get("id") or _event_id(path, i, raw.get("model"), raw.get("ts")),
            "ts": float(raw.get("ts", time.time())),
            "project": raw.get("project", project),
            "model": raw["model"],
            "kind": raw.get("kind", "completion"),
            "input_tokens": int(raw["input_tokens"]),
            "output_tokens": int(raw["output_tokens"]),
        })
    return events


def load_openai_csv(path: str | Path, project: str) -> list[dict]:
    """OpenAI usage export shape: date, model, n_context_tokens_total,
    n_generated_tokens_total."""
    events = []
    with open(path, newline="", encoding="utf-8") as fh:
        for i, row in enumerate(csv.DictReader(fh)):
            ts = time.mktime(time.strptime(row["date"], "%Y-%m-%d"))
            events.append({
                "id": _event_id(path, i, row["date"], row["model"]),
                "ts": ts,
                "project": project,
                "model": row["model"],
                "kind": "api",
                "input_tokens": int(row["n_context_tokens_total"]),
                "output_tokens": int(row["n_generated_tokens_total"]),
            })
    return events


def generate_demo(days: int = 14, seed: int = 3, now: float | None = None) -> list[dict]:
    """Two weeks of believable coding-assistant usage across three projects."""
    rng = random.Random(seed)
    projects = {
        "maya": ["gpt-4o", "claude-sonnet-4.5", "llama3.2-local"],
        "agent-rewind": ["claude-sonnet-4.5", "gpt-4o-mini"],
        "airgap-assistant": ["gpt-4o-mini", "cursor-small"],
    }
    events = []
    now = time.time() if now is None else now
    for day in range(days):
        for project, models in projects.items():
            for _ in range(rng.randint(2, 8)):
                model = rng.choice(models)
                events.append({
                    "id": _event_id("demo", seed, day, project, model, rng.random()),
                    "ts": min(now - day * 86400 + rng.randint(0, 40000), now - rng.randint(300, 7200)),
                    "project": project,
                    "model": model,
                    "kind": rng.choice(["completion", "chat", "edit", "agent-run"]),
                    "input_tokens": rng.randint(200, 45000),
                    "output_tokens": rng.randint(50, 6000),
                })
    return events
