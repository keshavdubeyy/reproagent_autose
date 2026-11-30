"""Demo server: the ReproAgent chat (chat/, a React app) and its API. Pick one SWE-bench Lite bug, send its report and
watch the pipeline find and fix it, step by step; when it fails, the chat says where and why.
  python3 runs/demo/demo_server.py [--port 8770]                     # any laptop: replays of all 300 bugs
  sg docker -c ".venv/bin/python runs/demo/demo_server.py"           # the GPU machine: live runs too
  python3 runs/demo/demo_server.py --python ../reproagent/.venv-autose/bin/python --model qwen3:8b
                                                                     # a laptop with Docker + Ollama: live runs on a smaller model
Open http://127.0.0.1:8770/ for the chat (http://127.0.0.1:8770/dashboard serves the results dashboard). 127.0.0.1 only.
Without Docker it serves replays only: any of the 300 bugs, played back from the saved run's records
(runs/demo/explain.py), in the same chat as a live run. Rebuild the chat after changing chat/src: cd chat && npm run build.

A demo runs the same steps as the 300-bug run (runs/eval_300/run.sh), from scratch, in its own folder
runs/demo/sessions/<time>_<bug>/ (its own workspaces/ and results/, so nothing of the saved run is touched):
  environment -> index code -> run the report -> search code -> locate the bug -> fix -> official grading -> clean up
The locating agent and the fixer stream every tool call through AUTOSE_LIVE (autose/live.py); after each step the
page gets that step's result. The official fix and hidden tests never reach the pipeline; the grading step only
reports pass counts, as in the real run. One demo at a time."""
from __future__ import annotations

import argparse
import ast
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from autose.retrieval.mentions import report_text  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import explain  # noqa: E402

PY = str(ROOT / ".venv/bin/python")         # --python changes it
MODEL = "qwen3:14b"                          # --model changes it; the graded 300-bug run used qwen3:14b
GRADED_MODEL = "qwen3:14b"
EMBED = True                                 # retrieval's embedding ranker (Ollama nomic-embed-text), off when not installed
SESSIONS = ROOT / "runs/demo/sessions"
ARCHIVE = ROOT / "runs/archive/2026-11-29_qwen3_14b_300"
TEMPLATE = ROOT / "runs/eval_300/web/dist/index.html"
CHAT = ROOT / "chat/dist"
TYPES = {".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml",
         ".png": "image/png", ".woff2": "font/woff2", ".json": "application/json", ".html": "text/html; charset=utf-8"}
NO_CHAT = (b"<!doctype html><meta charset=utf-8><title>ReproAgent chat</title><body style=\"font:16px system-ui;padding:40px\">"
           b"<h1>The chat is not built</h1><p>From the project folder: <code>cd chat &amp;&amp; npm ci &amp;&amp; npm run build</code>,"
           b" then restart this server.</p><p><a href=\"/dashboard\">Open the results dashboard</a></p>")
SLOT = '<script id="run-data" type="application/json">null</script>'
STEPS = [("image", "Get environment"), ("repo_index", "Index the code"), ("trace", "Run the bug report"),
         ("retrieval", "Search the code"), ("agents", "Locate the bug"), ("patch", "Write and test a fix"),
         ("eval", "Official grading"), ("cleanup", "Clean up")]


def load(p: Path):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def image_of(iid: str) -> str:
    return "swebench/sweb.eval.x86_64." + iid.replace("__", "_1776_").lower()


def local_images() -> set[str]:
    try:
        out = subprocess.run(["docker", "images", "--format", "{{.Repository}}"], capture_output=True, text=True, timeout=20).stdout
        return set(out.split())
    except (OSError, subprocess.SubprocessError):
        return set()


def has_snapshot(iid: str) -> bool:
    """The buggy code, exported for the pipeline (scripts/build_benchmark.py code --only <id>)."""
    return (ROOT / "benchmarks/swe_bench_lite/public/code" / iid / ".autose_snapshot").exists()


def catalogue() -> list[dict]:
    """Every bug: project, title, its result in the saved 300-bug run, and whether its environment is already here."""
    reports = {r["instance_id"]: r for r in load(ROOT / "benchmarks/swe_bench_lite/public/bug_reports.json") or []}
    saved = {b["id"]: b for b in load(ARCHIVE / "data.json").get("bugs", [])}
    cache = load(explain.RUN / "metrics_cache.json")
    imgs = local_images()
    out = []
    for iid, r in reports.items():
        br = r.get("bug_report")
        try:
            br = ast.literal_eval(br) if isinstance(br, str) and br.startswith("{") else br
        except (ValueError, SyntaxError):
            pass
        text = report_text(br) if br else ""
        title = (br.get("Title") if isinstance(br, dict) else None) or text.strip().split("\n")[0]
        b = saved.get(iid, {})
        out.append({"id": iid, "project": iid.split("__")[1].rsplit("-", 1)[0], "title": title[:160],
                    "report": text[:3000], "saved": b.get("official") or ("not graded" if b.get("adjusted") else None),
                    "ready": image_of(iid) in imgs and has_snapshot(iid), "snapshot": has_snapshot(iid), "lost": lost_at(iid, b, cache), "recorded": explain.session_for(iid) is not None})
    return out


def lost_at(iid: str, b: dict, cache: dict) -> str | None:
    """Where the saved 300-bug run lost this bug (for the picker): fixed, locate-file, locate-function, no-patch,
    wrong-change or ungraded."""
    if not b:
        return None
    if b.get("official") == "fixed":
        return "fixed"
    if b.get("official") is None:
        return "ungraded"
    v = (cache.get(iid) or {}).get("v") or {}
    if not v.get("file"):
        return "locate-file"
    if not v.get("function"):
        return "locate-function"
    return "no-patch" if b.get("official") == "no_patch" else "wrong-change"


class Demo:
    """One demo run: a thread runs the steps, events go to a list the page polls."""

    def __init__(self, iid: str):
        self.iid, self.events, self.lock = iid, [], threading.Lock()
        self.dir = SESSIONS / f"{time.strftime('%Y%m%d-%H%M%S')}_{iid}"
        self.proc: subprocess.Popen | None = None
        self.stopped = self.finished = False
        self.live_pos = 0
        self.pump_lock = threading.Lock()

    def add(self, **e) -> None:
        with self.lock:
            e.update(seq=len(self.events), t=time.time())
            self.events.append(e)

    # ---------- set-up ----------
    def prepare(self) -> None:
        d = self.dir
        (d / "workspaces").mkdir(parents=True)
        (d / "results").mkdir()
        for name in ("benchmarks", "envs"):
            (d / name).symlink_to(ROOT / name)
        shutil.copy(ROOT / "results/benchmark_validation.json", d / "results")

    def run(self) -> None:
        def pumper():                                   # tool calls arrive while a step prints nothing
            while not self.finished:
                self.pump()
                time.sleep(0.5)
        try:
            self.prepare()
            threading.Thread(target=pumper, daemon=True).start()
            self.add(type="start", bug=self.iid, mode="live", model=MODEL, folder=str(self.dir.relative_to(ROOT)))
            pulled = False
            for key, name in STEPS:
                if self.stopped:
                    break
                self.add(type="stage", key=key, name=name, state="start")
                t0 = time.time()
                if key == "image":
                    img = image_of(self.iid)
                    ok = subprocess.run(["docker", "image", "inspect", img], capture_output=True).returncode == 0
                    if ok:
                        self.add(type="line", stage=key, text=f"{img} is already on this computer")
                    else:
                        self.add(type="line", stage=key, text=f"downloading {img} (a few minutes for big projects)…")
                        ok = self.sh(key, ["docker", "pull", "-q", img]) == 0
                        pulled = ok
                    rc = 0 if ok else 1
                elif key == "cleanup":
                    if pulled:
                        subprocess.run(["docker", "rmi", "-f", image_of(self.iid)], capture_output=True)
                        self.add(type="line", stage=key, text="removed the downloaded environment again (disk space)")
                    else:
                        self.add(type="line", stage=key, text="nothing to remove: the environment was here before")
                    rc = 0
                else:
                    rc = self.sh(key, self.command(key))
                self.pump()
                secs = round(time.time() - t0, 1)
                if self.stopped:
                    self.add(type="stage", key=key, name=name, state="stopped", secs=secs)
                    break
                self.add(type="stage", key=key, name=name, state="done" if rc == 0 else "fail", secs=secs, rc=rc)
                if rc == 0:
                    res = self.result(key)
                    if res:
                        self.add(type="result", stage=key, data=res)
                elif key in ("image", "repo_index"):        # nothing after these can work
                    break
            g = load(self.dir / "results/layer4_eval.json").get("runs", {}).get("demo", {}).get("instances", {}).get(self.iid)
            if not self.stopped:
                self.add(type="diagnosis", **self.diagnosis(g))
            self.add(type="end", stopped=self.stopped, resolved=bool(g and g.get("resolved")), graded=g is not None)
        except Exception as e:                                                                              # noqa: BLE001
            self.add(type="end", error=f"{type(e).__name__}: {e}", stopped=self.stopped, resolved=False, graded=False)
        finally:
            self.finished = True

    def diagnosis(self, g: dict | None) -> dict:
        """Where and why the bug was lost, in plain words (runs/demo/explain.py)."""
        with self.lock:
            failed = [e for e in self.events if e.get("type") == "stage" and e.get("state") == "fail"]
            lines = [e for e in self.events if e.get("type") == "line"]
        crashed = None
        if failed:
            k = failed[-1]["key"]
            last = [e["text"] for e in lines if e.get("stage") == k]
            crashed = {"stage": k, "line": last[-1] if last else ""}
        ws = self.dir / "workspaces" / self.iid
        trace = load(ws / "trace.json")
        loc = explain.live_localization(ws, self.iid) if g is not None else None
        return explain.diagnose(load(self.dir / "out" / self.iid / "patch_report.json"), g, loc, crashed,
                                statements=trace.get("statements"))

    def command(self, key: str) -> list[str]:
        i = self.iid
        return {"repo_index": [PY, "-m", "autose.repo_index", "--instance", i],
                "trace": [PY, "-m", "autose.trace", "--instance", i],
                "retrieval": [PY, "-m", "autose.retrieval", "--instance", i] + (["--embed"] if EMBED else []),
                "agents": [PY, "-m", "autose.agents", "--instance", i, "--model", MODEL],
                "patch": [PY, "-m", "autose.patch", "--instance", i, "--model", MODEL, "--enforce", "--verdict4",
                          "--no-repro", "--out", "out"],
                "eval": [PY, "-m", "autose.evaluation.layer4_eval", "--ids", i, "--label", "demo", "--patches", "out"]}[key]

    def sh(self, stage: str, cmd: list[str]) -> int:
        env = dict(os.environ, PYTHONPATH=str(ROOT), AUTOSE_LIVE=str(self.dir / "live.jsonl"), PYTHONUNBUFFERED="1")
        self.proc = subprocess.Popen(cmd, cwd=self.dir, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                     text=True, bufsize=1)
        with open(self.dir / "run.log", "a", encoding="utf-8") as log:
            log.write(f"=== {stage}: {' '.join(cmd)}\n")
            for line in self.proc.stdout:          # type: ignore[union-attr]
                log.write(line)
                line = line.rstrip()
                if line and not line.startswith(("profile ", "{", "}", " \"")) and len(line) < 600:
                    self.add(type="line", stage=stage, text=line)
                    m = re.match(r"\s*plan: \d+ step\(s\): (.*)", line)
                    if m:
                        self.add(type="plan", steps=[p.strip() for p in m.group(1).split(" | ") if p.strip()])
                self.pump()
        rc = self.proc.wait()
        self.proc = None
        return rc

    def pump(self) -> None:
        """Turn new AUTOSE_LIVE lines (agent and fixer tool calls) into events."""
        with self.pump_lock:
            self._pump()

    def _pump(self) -> None:
        p = self.dir / "live.jsonl"
        if not p.exists():
            return
        with open(p, "rb") as f:
            f.seek(self.live_pos)
            raw = f.read()
        raw = raw[: raw.rfind(b"\n") + 1]
        self.live_pos += len(raw)
        chunk = raw.decode("utf-8", "replace")
        for line in chunk.splitlines():
            try:
                e = json.loads(line)
            except ValueError:
                continue
            kind = e.pop("kind", "")
            e.pop("t", None)
            if kind == "agent":
                if e.get("role") == "tool":
                    self.add(type="agent_tool", stage_name=e.get("stage"), tool=e.get("tool"), args=e.get("args"), chars=e.get("chars"))
                elif (e.get("content") or "").strip():
                    self.add(type="agent_say", stage_name=e.get("stage"), text=str(e.get("content"))[:1500])
            elif kind in ("fix_call", "fix_turn"):
                self.add(type="fix", **e)

    def stop(self) -> None:
        self.stopped = True
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()

    # ---------- what each step found ----------
    def result(self, key: str) -> dict | None:
        ws = self.dir / "workspaces" / self.iid
        if key == "repo_index":
            ix = load(ws / "repository_index.json")
            ents = ix.get("entities", [])
            kinds = {}
            for e in ents:
                kinds[e["kind"]] = kinds.get(e["kind"], 0) + 1
            return {"files": len({e["file"] for e in ents}), "classes": kinds.get("class", 0),
                    "functions": kinds.get("function", 0) + kinds.get("method", 0)}
        if key == "trace":
            t = load(ws / "trace.json")
            return {"status": t.get("status"), "statements": t.get("statements"), "ok": t.get("ok_statements"),
                    "errors": [e.get("error", "")[:300] for e in (t.get("errors") or [])][:3],
                    "frames": (t.get("frames") or [])[:5], "code": (t.get("code") or "")[:2500]}
        if key == "retrieval":
            r = load(ws / "retrieval.json")
            return {"top": [{"id": e["id"], "why": sorted((e.get("ranks") or {}).keys())} for e in (r.get("entities") or [])[:6]]}
        if key == "agents":
            a = load(ws / "agent_report.json")
            pl = a.get("problem_location") or {}
            return {"status": a.get("status"), "primary": a.get("primary"), "files": pl.get("files"),
                    "methods": pl.get("methods"), "edit": a.get("edit_locations"),
                    "analysis": (a.get("analysis") or "")[:2500], "tool_calls": len(a.get("tool_calls") or [])}
        if key == "patch":
            rep = load(self.dir / "out" / self.iid / "patch_report.json")
            return {"status": rep.get("status"), "verdict": rep.get("verdict"), "plan": rep.get("plan"),
                    "diff": (rep.get("diff") or "")[:8000], "seconds": rep.get("seconds")}
        if key == "eval":
            g = load(self.dir / "results/layer4_eval.json").get("runs", {}).get("demo", {}).get("instances", {}).get(self.iid)
            if g is None:
                return {"graded": False}
            return {"graded": True, "resolved": g.get("resolved"), "applied": g.get("applied"), "empty": g.get("empty"),
                    "f2p": g.get("f2p"), "p2p": g.get("p2p")}
        return None


class Handler(SimpleHTTPRequestHandler):
    demo: Demo | None = None
    live = False
    why_not_live = ""
    bugs: list[dict] | None = None
    page = b""
    valid: set = set()

    def log_message(self, fmt, *args):
        pass

    def _json(self, code: int, obj) -> None:
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _raw(self, code: int, body: bytes, ctype: str, cache: bool = False) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "public, max-age=31536000, immutable" if cache else "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        cls = type(self)
        path = self.path.split("?")[0].split("#")[0]
        if path in ("/", "/index.html"):
            page = CHAT / "index.html"
            return self._raw(200, page.read_bytes() if page.exists() else NO_CHAT, TYPES[".html"])
        if path.startswith("/assets/"):
            f = (CHAT / path.lstrip("/")).resolve()
            if f.is_file() and f.is_relative_to((CHAT / "assets").resolve()):
                return self._raw(200, f.read_bytes(), TYPES.get(f.suffix, "application/octet-stream"), cache=True)
            return self._json(404, {"error": "not found"})
        if path in ("/dashboard", "/dashboard/"):
            return self._raw(200, cls.page, TYPES[".html"])
        if self.path.startswith("/api/demo/bugs"):
            if cls.bugs is None:
                cls.bugs = catalogue()
            return self._json(200, {"bugs": cls.bugs, "model": MODEL, "graded_model": GRADED_MODEL, "live": cls.live,
                                    "why_not_live": cls.why_not_live})
        if self.path.startswith("/api/demo/replay"):
            m = re.search(r"id=([\w.\-]+)", self.path)
            iid = m.group(1) if m else ""
            if iid not in cls.valid:
                return self._json(400, {"error": "unknown bug"})
            if not has_snapshot(iid):
                return self._json(409, {"error": f"No code snapshot of {iid} on this computer. Build it first: "
                                                 f"python scripts/build_benchmark.py code --only {iid}"})
            return self._json(200, {"bug": iid, "events": explain.replay_events(iid)})
        if self.path.startswith("/api/demo/events"):
            m = re.search(r"since=(\d+)", self.path)
            since = int(m.group(1)) if m else 0
            d = cls.demo
            if d is None:
                return self._json(200, {"bug": None, "events": [], "running": False})
            with d.lock:
                ev = d.events[since:]
            return self._json(200, {"bug": d.iid, "events": ev, "running": not d.finished})
        if self.path.startswith("/data.js"):
            return self._json(404, {})
        return self._json(404, {"error": "not found"})

    def do_POST(self):
        cls = type(self)
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        except ValueError:
            body = {}
        if self.path.startswith("/api/demo/start"):
            if not cls.live:
                return self._json(503, {"error": "Live runs need Docker and the GPU machine; this server only replays saved runs."})
            iid = str(body.get("id") or "")
            if iid not in cls.valid:
                return self._json(400, {"error": "unknown bug"})
            if not has_snapshot(iid):
                return self._json(409, {"error": f"No code snapshot of {iid} on this computer. Build it first: "
                                                 f"python scripts/build_benchmark.py code --only {iid}"})
            if cls.demo and not cls.demo.finished:
                return self._json(409, {"error": f"a demo of {cls.demo.iid} is still running: stop it first"})
            cls.demo = Demo(iid)
            threading.Thread(target=cls.demo.run, daemon=True).start()
            return self._json(200, {"ok": True})
        if self.path.startswith("/api/demo/stop"):
            if cls.demo and not cls.demo.finished:
                cls.demo.stop()
            return self._json(200, {"ok": True})
        return self._json(404, {"error": "not found"})


def ollama_models() -> set[str]:
    try:
        import urllib.request
        with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=3) as r:
            return {m["name"] for m in json.load(r).get("models", [])}
    except (OSError, ValueError):
        return set()


def main() -> None:
    global PY, MODEL, EMBED
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8770)
    ap.add_argument("--python", default=PY, help="the Python that runs the pipeline (needs the project's dependencies)")
    ap.add_argument("--model", default=MODEL, help=f"the Ollama model for live runs (default {MODEL}, the graded run's model)")
    a = ap.parse_args()
    PY, MODEL = str(Path(a.python).absolute()), a.model   # absolute, not resolved: a venv python is a symlink
    try:
        docker = subprocess.run(["docker", "info"], capture_output=True, timeout=20).returncode == 0
    except (OSError, subprocess.SubprocessError):
        docker = False
    models = ollama_models()
    have = lambda m: m in models or f"{m}:latest" in models  # noqa: E731
    why = [] if docker else ["Docker is not running"]
    if not Path(PY).exists():
        why.append(f"no Python environment at {PY} (pass --python)")
    if not have(MODEL):
        why.append(f"Ollama does not have {MODEL} (ollama pull {MODEL}, or pass --model)")
    Handler.live, Handler.why_not_live = not why, "; ".join(why)
    EMBED = have("nomic-embed-text")
    if why:
        print(f"Replays only. Live runs need: {Handler.why_not_live}.", flush=True)
    else:
        print(f"Live runs on: {MODEL} with {PY}" + ("" if EMBED else " (search without embeddings: nomic-embed-text is not installed)"), flush=True)
    t = TEMPLATE.read_text(encoding="utf-8")
    blob = (ARCHIVE / "data.json").read_text(encoding="utf-8")
    Handler.page = t.replace(SLOT, SLOT.replace(">null<", ">" + blob.replace("</", "<\\/") + "<")).encode()
    Handler.valid = {r["instance_id"] for r in load(ROOT / "benchmarks/swe_bench_lite/public/bug_reports.json") or []}
    SESSIONS.mkdir(parents=True, exist_ok=True)
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    if not (CHAT / "index.html").exists():
        print("The chat is not built yet: cd chat && npm ci && npm run build", flush=True)
    print(f"ReproAgent chat: http://127.0.0.1:{a.port}/   (results dashboard: http://127.0.0.1:{a.port}/dashboard)", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
