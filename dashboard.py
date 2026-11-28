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
page_body = "<p>Press Scan now to check the employer boards.</p>"


def render(snapshot, failures, config):
    rows = []
    for board, jobs in snapshot.items():
        for title, place, link in jobs.values():
            rows.append((title, config["boards"][board], place, link))
    out = [f'<p>{len(rows)} matches · Checked {datetime.now().astimezone():%b %d, %H:%M %Z}</p>']
    if failures:
        out.append('<p>Some boards could not be checked. See the terminal for details.</p>')
    for title, company, place, link in sorted(rows):
        out.append(f'<article><a href="{html.escape(link, quote=True)}" target="_blank" rel="noopener">{html.escape(title)}</a><br>{html.escape(company)} · {html.escape(place)}</article>')
    return ''.join(out)


class Dashboard(BaseHTTPRequestHandler):
    def respond(self):
        content = f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>NYC &amp; Boston job scanner</title>
<style>body{{max-width:52rem;margin:3rem auto;padding:0 1rem;font:16px/1.55 system-ui;color:#192531}}
button{{font:inherit;background:#184a40;color:white;border:none;border-radius:6px;padding:.6rem 1.2rem;cursor:pointer}}
article{{border-top:1px solid #ddd;padding:.85rem 0}}a{{color:#115d51;font-weight:600}}</style>
<h1>NYC &amp; Boston job scanner</h1><form method="post" action="/scan/{TOKEN}" onsubmit="this.querySelector('button').disabled=true;this.querySelector('button').textContent='Scanning…'">
<button>Scan now</button></form>{page_body}</html>""".encode()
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
        global page_body
        if self.path != "/scan/" + TOKEN:
            return self.send_error(403)
        if LOCK.acquire(blocking=False):
            try:
                config = json.loads((ROOT / "config.json").read_text())
                state = {"seen": {}, "pending": []}
                errors = scanner.scan(config, state)
                page_body = render(state["current"], errors, config)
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
