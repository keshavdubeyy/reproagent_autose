"""Live demo: pick one SWE-bench Lite bug in the page and watch the pipeline find and fix it, step by step.
  sg docker -c ".venv/bin/python runs/demo/demo_server.py [--port 8770]"
Open http://127.0.0.1:8770/#demo. Serves the results page (data of the saved 300-bug run) on 127.0.0.1 only.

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

PY = str(ROOT / ".venv/bin/python")
MODEL = "qwen3:14b"
SESSIONS = ROOT / "runs/demo/sessions"
ARCHIVE = ROOT / "runs/archive/2026-11-29_qwen3_14b_300"
TEMPLATE = ROOT / "runs/eval_300/web/dist/index.html"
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


def catalogue() -> list[dict]:
    """Every bug: project, title, its result in the saved 300-bug run, and whether its environment is already here."""
    reports = {r["instance_id"]: r for r in load(ROOT / "benchmarks/swe_bench_lite/public/bug_reports.json") or []}
    saved = {b["id"]: b for b in load(ARCHIVE / "data.json").get("bugs", [])}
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
                    "ready": image_of(iid) in imgs})
    return out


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
            self.add(type="start", bug=self.iid, folder=str(self.dir.relative_to(ROOT)))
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
            self.add(type="end", stopped=self.stopped, resolved=bool(g and g.get("resolved")), graded=g is not None)
        except Exception as e:                                                                              # noqa: BLE001
            self.add(type="end", error=f"{type(e).__name__}: {e}", stopped=self.stopped, resolved=False, graded=False)
        finally:
            self.finished = True

    def command(self, key: str) -> list[str]:
        i = self.iid
        return {"repo_index": [PY, "-m", "autose.repo_index", "--instance", i],
                "trace": [PY, "-m", "autose.trace", "--instance", i],
                "retrieval": [PY, "-m", "autose.retrieval", "--instance", i, "--embed"],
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

    def do_GET(self):
        cls = type(self)
        if self.path in ("/", "/index.html") or self.path.startswith("/?"):
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(cls.page)))
            self.end_headers()
            return self.wfile.write(cls.page)
        if self.path.startswith("/api/demo/bugs"):
            if cls.bugs is None:
                cls.bugs = catalogue()
            return self._json(200, {"bugs": cls.bugs, "model": MODEL})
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
            iid = str(body.get("id") or "")
            if iid not in cls.valid:
                return self._json(400, {"error": "unknown bug"})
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


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8770)
    a = ap.parse_args()
    if subprocess.run(["docker", "info"], capture_output=True).returncode != 0:
        raise SystemExit("Docker is not reachable: start this with  sg docker -c \"...\"")
    t = TEMPLATE.read_text(encoding="utf-8")
    blob = (ARCHIVE / "data.json").read_text(encoding="utf-8")
    Handler.page = t.replace(SLOT, SLOT.replace(">null<", ">" + blob.replace("</", "<\\/") + "<")).encode()
    Handler.valid = {r["instance_id"] for r in load(ROOT / "benchmarks/swe_bench_lite/public/bug_reports.json") or []}
    SESSIONS.mkdir(parents=True, exist_ok=True)
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    print(f"Live demo: http://127.0.0.1:{a.port}/#demo", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
