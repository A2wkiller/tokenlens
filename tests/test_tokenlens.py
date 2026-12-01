"""Tests for TokenLens: ingestion, dedup, pricing, aggregation."""
from __future__ import annotations

import json
import time

from tokenlens.ingest import generate_demo, load_jsonl, load_openai_csv
from tokenlens.prices import cost_usd, PRICES_PER_MTOK
from tokenlens.store import UsageStore


def make_event(i: int = 0, **kw) -> dict:
    e = {
        "id": f"e{i}",
        "ts": time.time() - i * 3600,
        "project": "maya",
        "model": "gpt-4o-mini",
        "kind": "chat",
        "input_tokens": 1000,
        "output_tokens": 500,
    }
    e.update(kw)
    return e


def test_pricing_math():
    pin, pout = PRICES_PER_MTOK["gpt-4o-mini"]
    assert cost_usd("gpt-4o-mini", 1_000_000, 0, PRICES_PER_MTOK) == pin
    assert cost_usd("gpt-4o-mini", 1_000_000, 1_000_000, PRICES_PER_MTOK) == pin + pout
    assert cost_usd("unknown-model", 100, 100, PRICES_PER_MTOK) is None


def test_ingest_and_dedup(tmp_path):
    store = UsageStore(tmp_path)
    events = [make_event(1), make_event(2, project="airgap")]
    result = store.add_events(events)
    assert result == {"added": 2, "duplicates": 0}
    again = store.add_events(events)
    assert again == {"added": 0, "duplicates": 2}
    assert store.summary()["events"] == 2


def test_cost_stored_and_unpriced_counted(tmp_path):
    store = UsageStore(tmp_path)
    store.add_event(make_event(1, input_tokens=1_000_000, output_tokens=0))
    store.add_event(make_event(2, model="mystery-model"))
    s = store.summary()
    assert s["cost_usd"] == PRICES_PER_MTOK["gpt-4o-mini"][0]
    assert s["unpriced"] == 1


def test_aggregation_by_project(tmp_path):
    store = UsageStore(tmp_path)
    store.add_event(make_event(1, project="a", input_tokens=1_000_000, output_tokens=0))
    store.add_event(make_event(2, project="b", input_tokens=2_000_000, output_tokens=0))
    rows = store.by_project()
    assert [r["project"] for r in rows] == ["b", "a"]  # cost desc


def test_daily_window_excludes_old(tmp_path):
    store = UsageStore(tmp_path)
    store.add_event(make_event(1, ts=time.time()))
    store.add_event(make_event(2, ts=time.time() - 30 * 86400))
    days = store.daily(14)
    assert len(days) == 1


def test_demo_generator_is_deterministic():
    a = generate_demo(days=3, seed=3, now=1_700_000_000)
    b = generate_demo(days=3, seed=3, now=1_700_000_000)
    assert a == b
    assert all(e["input_tokens"] > 0 for e in a)


def test_jsonl_and_csv_loaders(tmp_path):
    jl = tmp_path / "log.jsonl"
    jl.write_text(json.dumps({"model": "gpt-4o", "input_tokens": 10, "output_tokens": 5}) + "\n")
    events = load_jsonl(jl, "proj")
    assert events[0]["project"] == "proj" and events[0]["model"] == "gpt-4o"

    cv = tmp_path / "usage.csv"
    cv.write_text("date,model,n_context_tokens_total,n_generated_tokens_total\n"
                  "2026-11-20,gpt-4o,100,50\n")
    events = load_openai_csv(cv, "proj")
    assert events[0]["input_tokens"] == 100 and events[0]["output_tokens"] == 50
