# TokenLens

**See where your AI coding tokens and money actually go.**

Devs on paid AI plans (Copilot, Cursor, API keys) get one monthly bill and no
idea which project ate it. TokenLens collects usage events, prices them per
model, and shows the split: by project, by model, by day.

## Quick start

```bash
# load two weeks of demo data
python -m tokenlens demo
python -m tokenlens report

# import your own logs
python -m tokenlens ingest my-log.jsonl --project maya
python -m tokenlens ingest openai-export.csv --project maya --format openai-csv

# dashboard
pip install -r requirements.txt
python -m tokenlens serve
# open http://127.0.0.1:8788
```

Event shape (JSONL, one per line):

```json
{"model": "gpt-4o", "input_tokens": 1200, "output_tokens": 300, "project": "maya", "kind": "edit", "ts": 1733040000}
```

Only `model`, `input_tokens` and `output_tokens` are required; `ts` defaults
to now, `project` to the import flag.

## How it works

- `store.py` - SQLite event table with idempotent insert (duplicate events
  are ignored), aggregations by project / model / day.
- `prices.py` - USD-per-1M-token price table. Editable; drop a `prices.json`
  next to the database to override. Unknown models are counted as
  **unpriced** instead of silently priced wrong, and the dashboard says how
  much of the total is an estimate.
- `ingest.py` - JSONL importer, OpenAI usage-CSV importer, demo generator.
- `server.py` - dark dashboard: spend cards, per-project bars, daily spend
  chart, model table with unpriced flags, recent events, file import.

Local-first: the database is one file in `~/.tokenlens` (or `--data-dir`),
nothing leaves the machine.

## Tests

```bash
pip install pytest
pytest
```
