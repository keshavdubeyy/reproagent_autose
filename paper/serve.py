"""Local server for the paper workspace.

    python paper/serve.py            # then open http://127.0.0.1:8790/

Serves paper/editor.html, the reference paper (ref.md) and our draft (paper/draft.md).
Edits made in the page are saved back to paper/draft.md, and edits made to draft.md on
disk (by hand or by an assistant) show up in the page within a second or two.
"""
from __future__ import annotations

import argparse
import json
import os
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DRAFT = HERE / "draft.md"
REF = ROOT / "ref.md"
SLIDES = HERE / "slides.md"
BRIEF = ROOT / "docs" / "course" / "project-brief.md"
WRITABLE = {"/api/draft": DRAFT, "/api/slides": SLIDES}


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(HERE), **kw)

    def log_message(self, fmt, *args):  # keep the terminal quiet during polling
        if "/api/" not in (args[0] if args else ""):
            super().log_message(fmt, *args)

    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _file(self, path: Path) -> None:
        if not path.exists():
            self._send(404, b"not found", "text/plain")
            return
        st = path.stat()
        payload = {"text": path.read_text(encoding="utf-8"), "mtime": str(st.st_mtime_ns)}
        self._send(200, json.dumps(payload).encode(), "application/json")

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            self.path = "/editor.html"
        if self.path.startswith("/api/draft"):
            return self._file(DRAFT)
        if self.path.startswith("/api/ref"):
            return self._file(REF)
        if self.path.startswith("/api/slides"):
            return self._file(SLIDES)
        if self.path.startswith("/api/brief"):
            return self._file(BRIEF)
        return super().do_GET()

    def do_PUT(self):
        target = next((f for k, f in WRITABLE.items() if self.path.startswith(k)), None)
        if target is None:
            return self._send(404, b"not found", "text/plain")
        n = int(self.headers.get("Content-Length", "0"))
        data = json.loads(self.rfile.read(n) or b"{}")
        text = data.get("text")
        if not isinstance(text, str):
            return self._send(400, b"missing text", "text/plain")
        # Refuse to overwrite a newer version on disk (someone else edited it meanwhile).
        base = data.get("base_mtime")
        if base is not None and target.exists() and str(target.stat().st_mtime_ns) != str(base):
            return self._file_conflict(target)
        tmp = target.with_suffix(".md.tmp")
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, target)
        self._send(200, json.dumps({"mtime": str(target.stat().st_mtime_ns)}).encode(), "application/json")

    def _file_conflict(self, target: Path):
        st = target.stat()
        payload = {"conflict": True, "text": target.read_text(encoding="utf-8"), "mtime": str(st.st_mtime_ns)}
        self._send(409, json.dumps(payload).encode(), "application/json")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8790)
    args = ap.parse_args()
    srv = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"Paper workspace: http://127.0.0.1:{args.port}/  (draft: {DRAFT.relative_to(ROOT)})")
    print(f"Slides workspace: http://127.0.0.1:{args.port}/slides.html  (slides: {SLIDES.relative_to(ROOT)})")
    srv.serve_forever()


if __name__ == "__main__":
    main()
