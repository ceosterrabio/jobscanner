"""Open the interactive scanner on this computer with python dashboard.py."""
import html
import json
import secrets
import threading
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import scanner

TOKEN = secrets.token_urlsafe(24)
LOCK = threading.Lock()
ROOT = Path(__file__).resolve().parent
config = json.loads((ROOT / "config.json").read_text())
state_path = ROOT / "scanner-state.json"
snapshot = json.loads(state_path.read_text()) if state_path.exists() else {}


def render(state):
    rows = []
    for board, jobs in state.get("current", {}).items():
        for job in jobs.values():
            if len(job) == 4 and scanner.fresh(job[3]):
                title, place, link, posted = job
                rows.append((posted, title, config["boards"].get(board, board), place, link))
    checked = scanner.eastern(state["checked"]) if state.get("checked") else "awaiting scan"
    out = [f"<p>Last checked {checked}</p>"]
    if state.get("unavailable"):
        out.append("<p>Some boards were unavailable during this scan.</p>")
    out.append('<p id="count"></p>')
    for posted, title, company, place, link in sorted(rows, key=lambda row: scanner.datetime.fromisoformat(row[0]), reverse=True):
        out.append(f'<article data-posted="{html.escape(posted, quote=True)}"><a href="{html.escape(link, quote=True)}" target="_blank" rel="noopener">{html.escape(title)}</a><br>{html.escape(company)} · {html.escape(place)}<br>Posted {scanner.eastern(posted)}</article>')
    return "".join(out)


class Dashboard(BaseHTTPRequestHandler):
    def respond(self):
        content = f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>NYC &amp; Boston job scanner</title>
<style>body{{max-width:52rem;margin:3rem auto;padding:0 1rem;font:16px/1.55 system-ui;color:#192531}}
button{{font:inherit;background:#184a40;color:white;border:none;border-radius:6px;padding:.6rem 1.2rem;cursor:pointer}}
article{{border-top:1px solid #ddd;padding:.85rem 0}}a{{color:#115d51;font-weight:600}}</style>
<h1>NYC &amp; Boston job scanner</h1><form method="post" action="/scan/{TOKEN}" onsubmit="this.querySelector('button').disabled=true;this.querySelector('button').textContent='Scanning…'">
<button>Scan now</button></form><label>Filter results <input id="query" type="search" placeholder="Title, city or employer"></label>{render(snapshot)}
<script>
function filter() {{
 const query = document.querySelector('#query').value.toLowerCase();let n=0;
 document.querySelectorAll('article').forEach(row=>{{
 row.hidden = Date.now()-Date.parse(row.dataset.posted)>7200000 || !row.textContent.toLowerCase().includes(query);
 if (!row.hidden) n++;
 }});
 document.querySelector('#count').textContent = n ? n+' matching jobs' : 'No jobs match this search within the past two hours.';
}}
document.querySelector('#query').oninput=filter;filter();setInterval(filter,1000);
</script></html>""".encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self):
        if self.path != "/":
            return self.send_error(404)
        self.respond()

    def do_POST(self):
        global snapshot
        if self.path != "/scan/" + TOKEN:
            return self.send_error(403)
        if LOCK.acquire(blocking=False):
            try:
                config = json.loads((ROOT / "config.json").read_text())
                state = {"seen": {}, "pending": []}
                errors = scanner.scan(config, state)
                snapshot = state
            finally:
                LOCK.release()
        self.send_response(303)
        self.send_header("Location", "/")
        self.end_headers()


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", 0), Dashboard) as server:
        url = f"http://127.0.0.1:{server.server_port}/"
        print(url, flush=True)
        webbrowser.open(url)
        server.serve_forever()
