"""CLI: python -m tokenlens demo|ingest|report|serve"""
from __future__ import annotations

import argparse
from pathlib import Path

from .ingest import generate_demo, load_jsonl, load_openai_csv
from .store import UsageStore


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="tokenlens")
    parser.add_argument("--data-dir", default=str(Path.home() / ".tokenlens"))
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("demo", help="load two weeks of demo usage")
    p_ing = sub.add_parser("ingest", help="import a usage file")
    p_ing.add_argument("path")
    p_ing.add_argument("--project", required=True)
    p_ing.add_argument("--format", choices=["jsonl", "openai-csv"], default="jsonl")
    sub.add_parser("report", help="print the summary")
    sub.add_parser("serve", help="run the dashboard (needs fastapi + uvicorn)")
    args = parser.parse_args(argv)

    if args.cmd == "serve":
        import uvicorn
        from .server import make_app
        uvicorn.run(make_app(args.data_dir), host="127.0.0.1", port=8788)
        return 0

    store = UsageStore(args.data_dir)

    if args.cmd == "demo":
        print(store.add_events(generate_demo()))
    elif args.cmd == "ingest":
        loader = load_openai_csv if args.format == "openai-csv" else load_jsonl
        print(store.add_events(loader(args.path, args.project)))
    elif args.cmd == "report":
        s = store.summary()
        print(f"events={s['events']} tokens={s['input_tokens'] + s['output_tokens']} "
              f"cost=${s['cost_usd']:.4f} unpriced={s['unpriced']}")
        for p in store.by_project():
            print(f"  {p['project']:20s} ${p['cost_usd'] or 0:.4f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
