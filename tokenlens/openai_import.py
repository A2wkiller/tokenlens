"""Live usage import from the OpenAI organization usage API.

Needs an organization ADMIN key (regular project keys cannot read usage).
The key is used for the import call only and is never stored.
"""
from __future__ import annotations

import hashlib
import json
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://api.openai.com/v1"


class ImportError_(Exception):
    pass


def _get(url: str, api_key: str, timeout: int = 30) -> dict:
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {api_key}"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            raise ImportError_("OpenAI rejected the key: usage needs an organization admin key") from exc
        body = exc.read()[:200].decode("utf-8", "replace")
        raise ImportError_(f"OpenAI API error {exc.code}: {body}") from exc
    except OSError as exc:
        raise ImportError_(f"could not reach the OpenAI API: {exc}") from exc


def _project_names(api_key: str) -> dict[str, str]:
    try:
        payload = _get(f"{BASE}/organization/projects?limit=100", api_key)
    except ImportError_:
        return {}
    return {p["id"]: p.get("name", p["id"]) for p in payload.get("data", [])}


def fetch_usage(api_key: str, days: int = 14, max_pages: int = 10) -> list[dict]:
    """One event per (day, project, model) over the last `days` days."""
    import time

    start = int(time.time()) - days * 86400
    names = _project_names(api_key)
    events: list[dict] = []
    page = None
    for _ in range(max_pages):
        params = {"start_time": start, "bucket_width": "1d", "limit": 31}
        if page:
            params["page"] = page
        url = f"{BASE}/organization/usage/completions?{urllib.parse.urlencode(params)}"
        payload = _get(url, api_key)
        for bucket in payload.get("data", []):
            for r in bucket.get("results", []):
                pid = r.get("project_id") or "default"
                project = names.get(pid, pid)
                model = r.get("model") or "unknown"
                events.append({
                    "id": hashlib.sha256(
                        f"openai|{bucket['start_time']}|{pid}|{model}".encode()).hexdigest()[:24],
                    "ts": float(bucket["start_time"]),
                    "project": project,
                    "model": model,
                    "kind": "api",
                    "input_tokens": int(r.get("input_tokens", 0)),
                    "output_tokens": int(r.get("output_tokens", 0)),
                })
        if payload.get("has_more") and payload.get("next_page"):
            page = payload["next_page"]
        else:
            break
    if not events:
        raise ImportError_("the OpenAI usage API returned no usage for that window")
    return events
