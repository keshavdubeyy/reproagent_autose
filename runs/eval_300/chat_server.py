"""Serve a 300-bug run's page and its "Ask" chat, answered by the local model about that run.
  python runs/eval_300/chat_server.py [run folder] [--port 8765] [--model qwen3:14b]
The folder holds index.html and data.json: a live run (runs/eval_300/<label>) or a saved one (runs/archive/<...>,
the default). Open http://127.0.0.1:<port>/#ask. Everything stays on this machine: the page and the chat are served
on 127.0.0.1 only, and answers come from Ollama on localhost.

Each question is answered from the run's data as it is right now (data.json is re-read every time, so a live run is
always current): the totals, every project, every pipeline step and a one-line row per bug. When a question names
bugs (django__django-11099 or just django-11099), their fixer reports are added: plan, verdict, checks and the change
it made. The official fixes and hidden tests are never given to the model."""
from __future__ import annotations

import argparse
import json
import re
import urllib.error
import urllib.request
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OLLAMA = "http://127.0.0.1:11434"
NUM_CTX = 24576
MAX_BUGS = 4          # bug reports added to one question at most

GUIDE = """You are the assistant on the ReproAgent results page. You answer questions about one evaluation run: an
automated bug-fixing pipeline (model qwen3:14b) run on the 300 bugs of SWE-bench Lite from 12 Python projects.

The pipeline, per bug: get the bug's environment (Docker image) -> index the code -> run the bug report's own code
("report reproduced") -> search the code -> locate the bug ("bug understood", then right file / right function, both
compared with the official fix by the evaluator only) -> the fixer writes a change in up to 18 tool turns, checking
it with its own self-test -> official grading by the project's hidden tests ("officially fixed").

Self-test verdicts: confirmed (said fixed), partial, not_fixed, inconclusive (could not tell). A "wrong hand-in" is a
fix the self-test confirmed but the hidden tests rejected. 5 requests bugs are "not graded": even the official fix
fails some of their hidden tests here (they need the internet), so the score is also given out of 295.

Rules: answer from the data below only; if it does not say, say you don't know. Be short and plain: lead with the
answer, then a few bullets or a small table. Use the bug ids as written. Percentages to one decimal."""


def load(p: Path):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def overview(d: dict) -> str:
    rows = [f"Run {d.get('label')}: {'running' if d.get('running') else 'finished' if d.get('ended') else 'not running'}. "
            f"{d.get('done')} of {d.get('total')} bugs done, {d.get('fixed')} officially fixed "
            f"({d.get('gradable')} gradable). Self-test could judge {d.get('judged')}, wrong hand-ins {d.get('wrong')}. "
            f"Average {round(d.get('avg') or 0)} s per bug. Problems (steps that crashed): {len(d.get('problems') or [])}."]
    st = d.get("pipeline", {}).get("stages", [])
    rows.append("\nPipeline steps (bugs that got through, of bugs done): " +
                "; ".join(f"{s['title']} {s['count']}" for s in st))
    keys = [s["key"] for s in st]
    # rates and the ranking are worked out here: a small model gets arithmetic over a table wrong
    excluded = {}
    for b in d.get("bugs", []):
        if b.get("adjusted"):
            excluded[b["project"]] = excluded.get(b["project"], 0) + 1
    projs = [dict(p, graded=p["n"] - excluded.get(p["name"], 0)) for p in d.get("projects", [])]
    for p in projs:
        p["rate"] = 100 * p["fixed"] / p["graded"] if p["graded"] else 0.0
    rows.append("\nPer project, best fix rate first (fix rate = officially fixed / gradable bugs): name | bugs | gradable | "
                "done | officially fixed | fix rate | self-test judged | avg s | " + " | ".join(keys))
    per = {p["name"]: p for p in d.get("pipeline", {}).get("per_project", [])}
    for p in sorted(projs, key=lambda p: (-p["rate"], -p["n"])):
        c = per.get(p["name"], {}).get("counts", {})
        rows.append(f"{p['name']} | {p['n']} | {p['graded']} | {p['done']} | {p['fixed']} | {p['rate']:.1f}% | {p['judged']} | "
                    f"{round(p['avg'] or 0)} | " + " | ".join(f"{c.get(k, 0)} ({100 * c.get(k, 0) / p['done']:.0f}%)"
                                                            if p["done"] else "0" for k in keys))
    done = d.get("done") or 0
    rows.append(f"Overall fix rate: {100 * (d.get('fixed') or 0) / max(d.get('gradable') or 1, 1):.1f}% of "
                f"{d.get('gradable')} gradable, {100 * (d.get('fixed') or 0) / max(d.get('total') or 1, 1):.1f}% of "
                f"{d.get('total')}; of bugs done {100 * (d.get('fixed') or 0) / max(done, 1):.1f}%.")
    conf = [b for b in d.get("bugs", []) if b.get("verdict") == "confirmed"]
    right = sum(1 for b in conf if b.get("official") == "fixed")
    rows.append(f"Self-test said fixed (confirmed) on {len(conf)} bugs: officially fixed {right}, wrong hand-ins "
                f"{sum(1 for b in conf if b.get('official') == 'not_fixed')}.")
    rows.append("\nEvery bug: id | self-test verdict | official result | self-test checks | seconds")
    for b in d.get("bugs", []):
        off = b.get("official") or ("not graded" if b.get("adjusted") else "-")
        rows.append(f"{b['id']} | {b.get('verdict') or '-'} | {off} | {b.get('checks') if b.get('checks') is not None else '-'}"
                    f" | {b.get('secs') or '-'}")
    return "\n".join(rows)


def named_bugs(text: str, ids: list[str]) -> list[str]:
    out = []
    for i in ids:
        short = i.split("__", 1)[-1]                     # django-11099
        if re.search(rf"(?<![\w-]){re.escape(i)}(?![\w-])|(?<![\w-]){re.escape(short)}(?![\w-])", text):
            out.append(i)
    return out[:MAX_BUGS]


def bug_detail(folder: Path, iid: str) -> str:
    base = next((folder / s / iid for s in ("out", "patches") if (folder / s / iid).is_dir()), None)
    rep = load(base / "patch_report.json") if base else {}
    agent = load(ROOT / "workspaces" / iid / "agent_report.json")
    pl = agent.get("problem_location") or {}
    diff = (rep.get("diff") or "").splitlines()
    lines = [f"### {iid}",
             f"Located: files {pl.get('files')}, edit locations {agent.get('edit_locations')}",
             f"Fixer: status {rep.get('status')}, targets {rep.get('targets')}, verdict {rep.get('verdict')}, "
             f"seconds {rep.get('seconds')}",
             f"Plan: {json.dumps(rep.get('plan'))[:800]}"]
    if diff:
        lines.append("Change it made:\n" + "\n".join(diff[:80]) + ("\n(... cut)" if len(diff) > 80 else ""))
    else:
        lines.append("Change it made: none")
    return "\n".join(lines)


def system_prompt(folder: Path, question: str) -> str:
    d = load(folder / "data.json")
    parts = [GUIDE, "\n# Run data\n" + overview(d)]
    ids = named_bugs(question, [b["id"] for b in d.get("bugs", [])])
    if ids:
        parts.append("\n# Bugs named in the question\n" + "\n\n".join(bug_detail(folder, i) for i in ids))
    return "\n".join(parts)


class Handler(SimpleHTTPRequestHandler):
    folder: Path = Path(".")
    model = "qwen3:14b"

    def log_message(self, fmt, *args):    # quiet: only errors
        pass

    def _json(self, code: int, obj) -> None:
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.startswith("/api/health"):
            try:
                with urllib.request.urlopen(f"{OLLAMA}/api/version", timeout=3) as r:
                    ok = r.status == 200
            except (urllib.error.URLError, OSError):
                ok = False
            return self._json(200, {"ok": ok, "model": self.model, "run": load(self.folder / "data.json").get("label")})
        return super().do_GET()

    def do_POST(self):
        if not self.path.startswith("/api/chat"):
            return self._json(404, {"error": "not found"})
        try:
            req = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)))
            msgs = [{"role": m["role"], "content": str(m["content"])} for m in req.get("messages", [])
                    if m.get("role") in ("user", "assistant")][-12:]
        except (ValueError, KeyError, TypeError):
            return self._json(400, {"error": "bad request"})
        if not msgs or msgs[-1]["role"] != "user":
            return self._json(400, {"error": "the last message must be a question"})
        question = " ".join(m["content"] for m in msgs if m["role"] == "user")[-4000:]
        body = json.dumps({"model": self.model, "stream": True, "think": False,
                           "options": {"num_ctx": NUM_CTX, "temperature": 0.2},
                           "messages": [{"role": "system", "content": system_prompt(self.folder, question)}] + msgs}).encode()
        try:
            up = urllib.request.urlopen(urllib.request.Request(f"{OLLAMA}/api/chat", data=body,
                                                               headers={"Content-Type": "application/json"}), timeout=600)
        except (urllib.error.URLError, OSError) as e:
            return self._json(502, {"error": f"the local model is not reachable ({e}); is Ollama running?"})
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            for line in up:                  # Ollama streams one JSON object per line: pass each straight on
                self.wfile.write(line)
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):   # the page pressed Stop
            pass
        finally:
            up.close()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", nargs="?", default=str(ROOT / "runs/archive/2026-11-29_qwen3_14b_300"))
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--model", default="qwen3:14b")
    a = ap.parse_args()
    folder = Path(a.folder).resolve()
    if not (folder / "index.html").exists():
        raise SystemExit(f"{folder} has no index.html")
    Handler.folder, Handler.model = folder, a.model
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), partial(Handler, directory=str(folder)))
    print(f"ReproAgent page and chat: http://127.0.0.1:{a.port}/#ask  (run folder {folder}, model {a.model})", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
