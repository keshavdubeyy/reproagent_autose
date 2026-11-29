"""Live page for a 300-bug run (runs/eval_300/run.sh <label> <ids file>).
  python runs/eval_300/monitor.py <label> <ids file> [--once]
Every 10 s collects the run's state into runs/eval_300/<label>/data.json and data.js, and writes index.html: the page
built from runs/eval_300/web (React + shadcn/ui, `npm run build` there) with that state inlined for the first paint.
The open page never reloads: every 10 s it loads data.js with a <script> tag (which works from file://, unlike fetch)
and updates in place.
Stops 60 s after the run ends."""
from __future__ import annotations

import collections
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from autose.patch.trajectory import counts  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pipeline_view  # noqa: E402

LABEL, IDS_FILE = sys.argv[1], Path(sys.argv[2])
D = ROOT / "runs/eval_300" / LABEL
OUT = D / "out"
TEMPLATE = Path(__file__).resolve().parent / "web/dist/index.html"
SLOT = '<script id="run-data" type="application/json">null</script>'
STEPS = [("image", "Get environment"), ("repo_index", "Index code"), ("trace", "Run the report"),
         ("retrieval", "Search code"), ("agents", "Locate the bug"), ("patch", "Fix"),
         ("eval", "Official grading"), ("cleanup", "Clean up")]
NAME = dict(STEPS)
LOG_HEAD = re.compile(r"^(?:=== (\w+) / (\S+)|##### (\S+))\s+\((\d{4}-\d\d-\d\d) (\d\d:\d\d:\d\d)\)")


def load(p: Path):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def alive() -> bool:
    return subprocess.run(["pgrep", "-f", f"eval_300/[r]un.sh {LABEL}"], capture_output=True).returncode == 0


def log_blocks(text: str) -> list[dict]:
    """run.log as blocks, one per step of a bug (or a bug's start), each with its start time and its own lines."""
    out = []
    for line in text.splitlines():
        m = LOG_HEAD.match(line)
        if m:
            stage, bug = (m.group(1), m.group(2)) if m.group(1) else ("start", m.group(3))
            t = time.mktime(time.strptime(f"{m.group(4)} {m.group(5)}", "%Y-%m-%d %H:%M:%S"))
            out.append({"stage": stage, "bug": bug, "t": t, "day": m.group(4), "lines": []})
        elif out and line.strip():
            out[-1]["lines"].append(line)
    return out


def project(iid: str) -> str:
    return iid.split("__")[1].rsplit("-", 1)[0] if "__" in iid else iid


def span(s: dict) -> float | None:
    return s["end"] - s["start"] if "start" in s and "end" in s else None


def state() -> tuple[dict, bool]:
    ids = IDS_FILE.read_text().split()
    events = []
    try:
        events = [json.loads(l) for l in (D / "status.jsonl").read_text().splitlines() if l.strip()]
    except (OSError, ValueError):
        pass
    live = alive()
    ended = any(e["stage"] == "run" and e["event"] == "end" for e in events)
    t0 = next((e["t"] for e in events if e["stage"] == "run" and e["event"] == "start"), None)
    steps = collections.defaultdict(dict)        # bug -> stage -> {"start", "end", "rc"}
    for e in events:
        if not e["bug"]:
            continue
        s = steps[e["bug"]].setdefault(e["stage"], {})
        s["start" if e["event"] == "start" else "end"] = e["t"]
        if e["event"] == "end":
            s["rc"] = e["rc"]
    graded = load(ROOT / "results/layer4_eval.json").get("runs", {}).get(LABEL, {}).get("instances", {})
    # bugs left out of official grading (the official fix itself fails here) and their adjusted grading, if run
    excluded = {i for i, b in load(ROOT / "results/benchmark_validation.json").get("bugs", {}).items()
                if b.get("status") != "VALID"}
    adj = load(ROOT / "results/adjusted_eval.json").get("runs", {}).get(LABEL + "_adj", {}).get("instances", {})
    done = [i for i in ids if (OUT / i / "done").exists()]
    done_set = set(done)
    current = next((i for i in reversed(list(steps)) if i not in done_set), None) if live else None
    took = {i: steps[i]["cleanup"]["end"] - steps[i]["image"]["start"] for i in done
            if "end" in steps[i].get("cleanup", {}) and "start" in steps[i].get("image", {})}
    avg = sum(took.values()) / len(took) if took else None
    now = time.time()
    left = (len(ids) - len(done)) * avg if avg and not ended else None

    def track(cs: dict) -> list[dict]:
        out = []
        for k, n in STEPS:
            s = cs.get(k, {})
            st = ("fail" if s.get("rc") not in (0, None) else "done") if "end" in s else "cur" if "start" in s else "todo"
            out.append({"key": k, "name": n, "state": st,
                        "secs": span(s) if "end" in s else (now - s["start"]) if "start" in s else None})
        return out

    cur = None
    if current:
        tr = track(steps[current])
        k = next((j for j, s in enumerate(tr) if s["state"] == "cur"), None)
        cur = {"id": current, "project": project(current), "index": ids.index(current) + 1,
               "step": k + 1 if k is not None else None, "stepName": tr[k]["name"] if k is not None else None, "track": tr}

    bugs, problems = [], []
    fixed = judged = wrong = 0
    per_proj = collections.defaultdict(lambda: {"n": 0, "done": 0, "fixed": 0, "judged": 0, "secs": []})
    for i in ids:
        p, cs = project(i), steps.get(i, {})
        pp = per_proj[p]
        pp["n"] += 1
        rep = load(OUT / i / "patch_report.json")
        g = graded.get(i)
        v = rep.get("verdict") if rep else None
        is_done = i in done_set
        pp["done"] += is_done
        if g and g.get("resolved"):
            fixed += 1
            pp["fixed"] += 1
        if v in ("confirmed", "partial", "not_fixed"):
            judged += 1
            pp["judged"] += 1
        if v == "confirmed" and g is not None and not g.get("resolved"):
            wrong += 1
        bad = [(k, cs[k].get("rc")) for k, _ in STEPS if cs.get(k, {}).get("rc") not in (0, None)]
        problems += [{"bug": i, "step": NAME[k], "rc": rc} for k, rc in bad]
        if i in took:
            pp["secs"].append(took[i])
        c = counts(rep) if rep else None
        bugs.append({
            "id": i, "project": p,
            "status": "cur" if i == current else ("problem" if bad else "done") if is_done else "waiting",
            "curStep": next((n for k, n in STEPS if "start" in cs.get(k, {}) and "end" not in cs.get(k, {})), None)
            if i == current else None,
            "verdict": v, "checks": c["checks"] if c and c["turns"] else None,
            "official": None if g is None else "fixed" if g.get("resolved") else "no_patch" if g.get("empty") else "not_fixed",
            "adjusted": None if i not in excluded else "pending" if i not in adj else "no_patch" if adj[i].get("empty")
            else "ungradable" if not adj[i].get("gradable") else "fixed" if adj[i].get("resolved_adj") else "not_fixed",
            "secs": took.get(i),
            # when the official grading finished: the page reacts (happy GIF + confetti, or the crying cat) to gradings
            # newer than the last one it showed
            "gradedAt": (cs.get("eval", {}).get("end") or cs.get("cleanup", {}).get("end") or cs.get("eval", {}).get("start"))
            if g is not None else None,
            "stepTimes": [{"name": NAME[k], "secs": span(cs[k])} for k, _ in STEPS
                          if span(cs.get(k, {})) is not None and span(cs[k]) >= 5]})

    try:
        blocks = log_blocks((D / "run.log").read_text(errors="replace"))
    except OSError:
        blocks = []
    log = []
    for k in range(len(blocks) - 1, max(-1, len(blocks) - 61), -1):     # newest first, the last 60 blocks
        b = blocks[k]
        end = blocks[k + 1]["t"] if k + 1 < len(blocks) else (now if live else None)
        rc = steps.get(b["bug"], {}).get(b["stage"], {}).get("rc")
        log.append({"t": b["t"], "day": b["day"], "bug": b["bug"],
                    "what": "New bug" if b["stage"] == "start" else NAME.get(b["stage"], b["stage"]),
                    "state": "cur" if k == len(blocks) - 1 and live else "fail" if rc not in (0, None) else "",
                    "secs": end - b["t"] if end else None, "more": max(0, len(b["lines"]) - 12), "lines": b["lines"][-12:]})

    cache_path = D / "metrics_cache.json"
    cache = load(cache_path)
    pipeline = pipeline_view.data(ids, done, OUT, graded, cache)
    try:
        tmpc = cache_path.with_suffix(".tmp")
        tmpc.write_text(json.dumps(cache), encoding="utf-8")
        tmpc.replace(cache_path)
    except OSError:
        pass
    keep = live or not ended
    return {
        "label": LABEL, "updated": now, "refresh": keep, "running": live, "ended": ended, "t0": t0,
        "total": len(ids), "done": len(done),
        # the score out of the bugs that can be graded here (benchmark check VALID): the 5 requests bugs are left out
        "gradable": sum(1 for i in ids if i not in excluded), "gradableDone": sum(1 for i in done if i not in excluded), "avg": avg, "left": left,
        "eta": now + left if live and left else None, "current": cur,
        "fixed": fixed, "graded": len(graded), "judged": judged, "wrong": wrong,
        "freeGb": shutil.disk_usage("/").free / 1e9,
        "projects": [{"name": p, "n": v["n"], "done": v["done"], "fixed": v["fixed"], "judged": v["judged"],
                      "avg": sum(v["secs"]) / len(v["secs"]) if v["secs"] else None}
                     for p, v in sorted(per_proj.items(), key=lambda kv: -kv[1]["n"])],
        "bugs": bugs, "problems": problems, "log": log,
        "doneTimes": sorted(steps[i]["cleanup"]["end"] for i in done if "end" in steps[i].get("cleanup", {})),
        "pipeline": pipeline,
    }, ended and not live


def write(path: Path, text: str) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def main() -> int:
    once = "--once" in sys.argv
    D.mkdir(parents=True, exist_ok=True)
    template = TEMPLATE.read_text(encoding="utf-8")
    if SLOT not in template:
        sys.exit(f"{TEMPLATE} has no run-data slot; rebuild it with `npm run build` in runs/eval_300/web")
    stop_at = None
    while True:
        st, over = state()
        blob = json.dumps(st, separators=(",", ":"))
        write(D / "data.json", blob)
        write(D / "data.js", f"window.__autoseData&&window.__autoseData({blob});\n")
        write(D / "index.html", template.replace(
            SLOT, SLOT.replace(">null<", ">" + blob.replace("</", "<\\/") + "<")))
        if once:
            return 0
        if over:
            stop_at = stop_at or time.time() + 60
            if time.time() >= stop_at:
                return 0
        else:
            stop_at = None
        time.sleep(10)


if __name__ == "__main__":
    sys.exit(main())
