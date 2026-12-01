"""Web dashboard: FastAPI SPA for TokenLens.

Multi-user: every browser gets its own session cookie and its own data
directory under <data_dir>/sessions/<id>/. One visitor can never see,
import into or clear another visitor's usage data.
"""
from __future__ import annotations

import json
import os
import re
import secrets
from pathlib import Path

from fastapi import FastAPI, Request, Response, UploadFile
from fastapi.responses import HTMLResponse

from .ingest import generate_demo, load_jsonl
from .openai_import import ImportError_, fetch_usage
from .store import UsageStore

PAGE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<title>TokenLens</title><meta name="viewport" content="width=device-width, initial-scale=1">
<style>
:root{--bg:#0b1120;--panel:#131c33;--panel2:#0f1729;--line:#24304d;--txt:#e5e9f2;--dim:#8b96b0;
--accent:#a855f7;--good:#22c55e;--warn:#f59e0b}
*{box-sizing:border-box}
body{margin:0;font-family:ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;background:var(--bg);color:var(--txt)}
header{display:flex;justify-content:space-between;align-items:center;padding:1rem 2rem;border-bottom:1px solid var(--line);background:var(--panel2)}
.logo{font-weight:800;font-size:1.1rem}.logo span{color:var(--accent)}
.tag{color:var(--dim);font-size:.78rem}
main{max-width:1100px;margin:1.4rem auto;padding:0 1.4rem}
.grid{display:grid;gap:1rem}
.g4{grid-template-columns:repeat(4,1fr)} .g2{grid-template-columns:1fr 1fr}
.card{background:var(--panel);border:1px solid var(--line);border-radius:4px;padding:1.1rem 1.3rem;margin-bottom:1.3rem}
.stat .v{font-size:1.8rem;font-weight:800}.stat .k{color:var(--dim);font-size:.75rem;text-transform:uppercase;letter-spacing:.5px}
h2{font-size:.95rem;margin:.1rem 0 1rem;color:var(--dim);text-transform:uppercase;letter-spacing:.6px}
.bar-row{display:grid;grid-template-columns:170px 1fr 90px;align-items:center;gap:.8rem;margin:.55rem 0;font-size:.88rem}
.bar-track{background:var(--panel2);border-radius:3px;height:18px;overflow:hidden}
.bar-fill{height:100%;background:linear-gradient(90deg,var(--accent),#7c3aed);border-radius:3px}
.money{text-align:right;font-variant-numeric:tabular-nums}
table{width:100%;border-collapse:collapse;font-size:.86rem}
th{color:var(--dim);text-align:left;font-weight:600;font-size:.72rem;text-transform:uppercase;letter-spacing:.5px;padding:.5rem .6rem;border-bottom:1px solid var(--line)}
td{padding:.5rem .6rem;border-bottom:1px solid var(--line);font-variant-numeric:tabular-nums}
.right{text-align:right}
.warn{color:var(--warn);font-size:.8rem}
#chart{width:100%;height:170px}
.up{font-size:.78rem;color:var(--dim)}
.up input{font-size:.72rem;color:var(--dim)}
.empty{color:var(--dim);text-align:center;padding:2.5rem 0}
body{-webkit-font-smoothing:antialiased;text-rendering:optimizeLegibility}
</style></head><body>
<header><div><div class="logo">Token<span>Lens</span></div></div>
<div class="tag">Where your AI tokens and money actually go - last 14 days</div></header>
<main>
<div id="stats" class="grid g4"></div>
<div class="grid g2">
  <div class="card"><h2>Cost by project</h2><div id="projects"></div></div>
  <div class="card"><h2>Daily spend</h2><svg id="chart"></svg></div>
</div>
<div class="grid g2">
  <div class="card"><h2>By model</h2><div id="models"></div></div>
  <div class="card"><h2>Recent events</h2><div id="recent"></div>
  <div class="up">Import JSONL: <input type="file" id="file"> &nbsp; <a href="#" onclick="connectOpenAI();return false" style="color:var(--accent)">Connect OpenAI org usage</a> &nbsp; <a href="#" onclick="loadDemo();return false" style="color:var(--dim)">sample data</a> &nbsp; <a href="#" onclick="clearData();return false" style="color:var(--dim)">clear my data</a></div></div>
</div>
</main>
<script>
const $ = s => document.querySelector(s);
const fmt$ = v => '$' + Number(v||0).toFixed(2);
const fmtK = v => v>=1e6 ? (v/1e6).toFixed(1)+'M' : v>=1e3 ? Math.round(v/1e3)+'k' : v;
async function render(){
  const d = await (await fetch('/api/dashboard')).json();
  const s = d.summary;
  $('#stats').innerHTML = [
    [fmt$(s.cost_usd), 'Estimated spend'], [fmtK(s.input_tokens + s.output_tokens), 'Tokens'],
    [s.events, 'Events'], [s.unpriced || 0, 'Unpriced events']
  ].map(([v,k])=>`<div class="card stat"><div class="v">${v}</div><div class="k">${k}</div></div>`).join('');
  if(!s.events){ $('#projects').innerHTML = '<div class="empty">No usage yet. Import your own logs, connect OpenAI, or <a href="#" onclick="loadDemo();return false" style="color:var(--accent)">load sample data (demo)</a>.</div>'; }
  const max = Math.max(...d.by_project.map(p=>p.cost_usd||0), .001);
  const tot = d.by_project.reduce((a,p)=>a+(p.cost_usd||0),0) || 1;
  $('#projects').innerHTML = d.by_project.map(p=>`<div class="bar-row"><div>${p.project}</div>
    <div class="bar-track"><div class="bar-fill" style="width:${Math.round(100*(p.cost_usd||0)/max)}%"></div></div>
    <div class="money">${fmt$(p.cost_usd)} <span style="color:var(--dim)">(${Math.round(100*(p.cost_usd||0)/tot)}%)</span></div></div>`).join('');
  const days = d.daily; const mx = Math.max(...days.map(x=>x.cost_usd||0), .001);
  $('#chart').innerHTML = days.map((x,i)=>{ const h = Math.max(2, Math.round(140*(x.cost_usd||0)/mx));
    const w = days.length ? Math.min(40, 600/days.length - 4) : 20; const X = i*(w+6)+4;
    return `<rect x="${X}" y="${150-h}" width="${w}" height="${h}" rx="3" fill="#7c3aed"><title>${x.day}: ${fmt$(x.cost_usd)}</title></rect>
    <text x="${X+w/2}" y="166" fill="#8b96b0" font-size="8" text-anchor="middle">${x.day.slice(5)}</text>`; }).join('');
  $('#models').innerHTML = '<table><tr><th>Model</th><th class="right">Events</th><th class="right">Tokens</th><th class="right">Cost</th></tr>' +
    d.by_model.map(m=>`<tr><td>${m.model}${m.unpriced?' <span class="warn">(unpriced)</span>':''}</td><td class="right">${m.events}</td>
    <td class="right">${fmtK(m.input_tokens+m.output_tokens)}</td><td class="right">${m.cost_usd===null?'<span class="warn">?</span>':fmt$(m.cost_usd)}</td></tr>`).join('') + '</table>';
  $('#recent').innerHTML = '<table><tr><th>When</th><th>Project</th><th>Model</th><th class="right">Tok in/out</th><th class="right">Cost</th></tr>' +
    d.recent.slice(0,10).map(e=>`<tr><td>${new Date(e.ts*1000).toLocaleString()}</td><td>${e.project}</td><td>${e.model}</td>
    <td class="right">${fmtK(e.input_tokens)}/${fmtK(e.output_tokens)}</td><td class="right">${e.cost_usd===null?'<span class="warn">?</span>':fmt$(e.cost_usd)}</td></tr>`).join('') + '</table>';
}
$('#file').onchange = async e => {
  const f = e.target.files[0]; if(!f) return;
  const fd = new FormData(); fd.append('file', f); fd.append('project', prompt('Project name for this import?') || 'imported');
  const r = await fetch('/api/ingest', {method:'POST', body: fd});
  const j = await r.json();
  if(!r.ok){ alert('Import failed: ' + (j.detail || 'error')); return; }
  render();
};
async function loadDemo(){ await fetch('/api/demo', {method:'POST'}); render(); }
async function clearData(){ if(!confirm('Delete all usage data in your session? This cannot be undone.')) return; await fetch('/api/clear', {method:'POST'}); render(); }
async function connectOpenAI(){
  const key = prompt('OpenAI organization ADMIN API key (used for this import only, never stored):');
  if(!key) return;
  const r = await fetch('/api/import-openai', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({api_key: key, days: 14})});
  const j = await r.json();
  if(!r.ok){ alert('Import failed: ' + (j.detail || 'error')); return; }
  alert('Imported ' + j.added + ' usage events (' + j.duplicates + ' already known). ' + j.note);
  render();
}
render();
</script></body></html>"""


SESSION_COOKIE = "tokenlens_session"


def _session_id(request: Request, response: Response) -> str:
    sid = request.cookies.get(SESSION_COOKIE, "")
    if not re.fullmatch(r"[0-9a-f]{32}", sid or ""):
        sid = secrets.token_hex(16)
        response.set_cookie(SESSION_COOKIE, sid, httponly=True, samesite="lax")
    return sid


def make_app(data_dir: str) -> FastAPI:
    app = FastAPI(title="TokenLens")
    base = Path(data_dir)
    stores: dict[str, UsageStore] = {}

    def store_for(request: Request, response: Response) -> UsageStore:
        sid = _session_id(request, response)
        if sid not in stores:
            d = base / "sessions" / sid
            d.mkdir(parents=True, exist_ok=True)
            stores[sid] = UsageStore(str(d))
        return stores[sid]

    @app.get("/", response_class=HTMLResponse)
    def index(request: Request, response: Response) -> str:
        _session_id(request, response)
        return PAGE

    @app.get("/api/dashboard")
    def dashboard(request: Request, response: Response) -> dict:
        store = store_for(request, response)
        return {
            "summary": store.summary(),
            "by_project": store.by_project(),
            "by_model": store.by_model(),
            "daily": store.daily(14),
            "recent": store.recent(20),
        }

    @app.post("/api/ingest")
    async def ingest(file: UploadFile, request: Request, response: Response, project: str = "imported"):
        from fastapi.responses import JSONResponse
        store = store_for(request, response)
        tmp = Path(store.data_dir) / "_upload.jsonl"
        tmp.write_bytes(await file.read())
        try:
            return store.add_events(load_jsonl(tmp, project))
        except (ValueError, KeyError, json.JSONDecodeError) as exc:
            return JSONResponse({"detail": f"could not parse {file.filename}: {exc}"}, status_code=400)
        finally:
            tmp.unlink(missing_ok=True)

    @app.post("/api/import-openai")
    def import_openai(payload: dict, request: Request, response: Response):
        from fastapi.responses import JSONResponse
        api_key = (payload.get("api_key") or "").strip()
        if not api_key:
            return JSONResponse({"detail": "an organization admin API key is required"}, status_code=400)
        days = min(max(int(payload.get("days", 14)), 1), 90)
        try:
            events = fetch_usage(api_key, days=days)
        except ImportError_ as exc:
            return JSONResponse({"detail": str(exc)}, status_code=400)
        result = store_for(request, response).add_events(events)
        result["note"] = "the key was used for this import only and is not stored"
        return result

    @app.post("/api/demo")
    def demo(request: Request, response: Response) -> dict:
        return store_for(request, response).add_events(generate_demo())

    @app.post("/api/clear")
    def clear(request: Request, response: Response) -> dict:
        """Delete this session's usage data. Irreversible."""
        store = store_for(request, response)
        removed = store.clear()
        return {"cleared": removed}

    return app


app = make_app(os.environ.get("TOKENLENS_DATA_DIR", str(Path.home() / ".tokenlens")))
