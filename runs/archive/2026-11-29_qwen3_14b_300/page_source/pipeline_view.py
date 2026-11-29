"""Data for the "Pipeline & results" view of the 300-bug live page (rendered by runs/eval_300/web): how many bugs
pass each step, overall and per project.

Step results per bug come from the run's own outputs. "Right file / function found" compare Layer 3's located code with
the code the official fix changes (private SWE-bench records): grading only, nothing of it reaches the pipeline. Each
bug's results are cached in <run>/metrics_cache.json, keyed by the files they come from, so the page stays fast."""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HARNESS = ROOT / "benchmarks/swe_bench_lite/private/swebench_harness.json"
_harness: dict | None = None

# (key, title, plain-English description) in pipeline order; every count is over the bugs done so far
STAGES = [
    ("reproduced", "Report reproduced", "The bug report's own code ran in the bug's environment"),
    ("understood", "Bug understood", "The locating step wrote a diagnosis of the bug"),
    ("file", "Right file found", "The located code includes a file the official fix changes"),
    ("function", "Right function found", "The located code includes a function the official fix changes"),
    ("patch", "Fix written", "The fixer produced a change to the code"),
    ("judged", "Self-test could judge", "The fixer's own check could tell whether its fix works"),
    ("selftest", "Self-test said fixed", "The fixer's own check said its fix works"),
    ("resolved", "Officially fixed", "The project's real hidden tests pass"),
]


def harness() -> dict:
    global _harness
    if _harness is None:
        try:
            _harness = {r["instance_id"]: r for r in json.loads(HARNESS.read_text(encoding="utf-8"))}
        except (OSError, ValueError):
            _harness = {}
    return _harness


def _load(p: Path):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def gold_targets(patch: str, index: dict) -> tuple[set, set]:
    """(files, function/method ids) the official fix changes: the non-test files of its diff, and the innermost
    indexed function around each changed line of the original file."""
    changed: dict[str, set] = {}
    f, old = None, 0
    for line in patch.splitlines():
        if line.startswith("--- "):
            continue
        if line.startswith("+++ "):
            f = line[6:].strip() if line.startswith("+++ b/") else None
            continue
        m = re.match(r"@@ -(\d+)", line)
        if m:
            old = int(m.group(1))
            continue
        if f is None:
            continue
        if line.startswith("-"):
            changed.setdefault(f, set()).add(old)
            old += 1
        elif line.startswith("+"):
            changed.setdefault(f, set()).add(max(old - 1, 1))   # an insertion belongs to the line before it
        else:
            old += 1
    files = {f for f in changed if "/tests/" not in f and not f.split("/")[-1].startswith("test_")}
    funcs = set()
    by_file: dict[str, list] = {}
    for e in index.get("entities", []):
        if e["file"] in files and e["kind"] in ("function", "method") and not e.get("is_test"):
            by_file.setdefault(e["file"], []).append(e)
    for fl in files:
        for ln in changed[fl]:
            inside = [e for e in by_file.get(fl, []) if e["start_line"] <= ln <= e["end_line"]]
            if inside:
                funcs.add(min(inside, key=lambda e: e["end_line"] - e["start_line"])["id"])
    return files, funcs


def localization(iid: str, cache: dict) -> dict:
    """{'file': bool, 'function': bool} for Layer 3's located code against the official fix (cached)."""
    ws = ROOT / "workspaces" / iid
    ar = ws / "agent_report.json"
    if not ar.exists():
        return {}
    key = f"{ar.stat().st_mtime_ns}"
    hit = cache.get(iid)
    if hit and hit.get("key") == key:
        return hit["v"]
    agent = _load(ar)
    rec = harness().get(iid)
    if not rec or agent.get("status") != "ok":
        v = {"file": False, "function": False}
    else:
        index = _load(ws / "repository_index.json")
        files, funcs = gold_targets(rec["patch"], index)
        pl = agent.get("problem_location") or {}
        ids = set(agent.get("edit_locations") or []) | set(pl.get("entities") or [])
        found_files = {i.split(":")[0] for i in ids} | set(pl.get("files") or [])
        v = {"file": bool(files & found_files), "function": bool(funcs & ids)}
    cache[iid] = {"key": key, "v": v}
    return v


def bug_metrics(iid: str, out: Path, graded: dict, cache: dict) -> dict:
    ws = ROOT / "workspaces" / iid
    tr = _load(ws / "trace.json")
    agent = _load(ws / "agent_report.json")
    rep = _load(out / iid / "patch_report.json")
    g = graded.get(iid) or {}
    v = rep.get("verdict")
    loc = localization(iid, cache)
    return {"reproduced": tr.get("status") == "ran" and (tr.get("ok_statements") or 0) + len(tr.get("errors") or []) > 0,
            "understood": agent.get("status") == "ok", "file": loc.get("file", False),
            "function": loc.get("function", False), "patch": bool((rep.get("diff") or "").strip()),
            "judged": v in ("confirmed", "partial", "not_fixed"), "selftest": v == "confirmed",
            "resolved": bool(g.get("resolved"))}


def project(iid: str) -> str:
    return iid.split("__")[1].rsplit("-", 1)[0] if "__" in iid else iid


def data(ids: list[str], done: list[str], out: Path, graded: dict, cache: dict) -> dict:
    """The pipeline view as data: how many finished bugs got through each step, overall and per project."""
    m = {i: bug_metrics(i, out, graded, cache) for i in done}
    per: dict = {}
    for i in ids:
        v = per.setdefault(project(i), {"n": 0, "done": 0, "counts": {k: 0 for k, _, _ in STAGES}})
        v["n"] += 1
        if i in m:
            v["done"] += 1
            for k, _, _ in STAGES:
                v["counts"][k] += m[i][k]
    return {"stages": [{"key": k, "title": t, "desc": d, "count": sum(1 for i in done if m[i][k])} for k, t, d in STAGES],
            "per_project": [{"name": p, **v} for p, v in sorted(per.items(), key=lambda kv: -kv[1]["n"])]}
