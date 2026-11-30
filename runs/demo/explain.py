"""Plain-English story of one bug's run, for the demo chat (runs/eval_300/web, "Live demo" page).

  diagnose(...)       what each step achieved and, when the bug was not fixed, the step that lost it and why
  replay_events(id)   the events of a saved run, in the live demo's event format, so the page can replay any of the
                      300 bugs without a GPU: a recorded demo session (runs/demo/sessions/*) when there is one,
                      else the saved 300-bug run (the fixer's every tool call and result are its real records; of the
                      earlier steps only their results were saved)

The "right file / right function" checks compare the located code with the official fix. They are made only after
grading, for the explanation; nothing of the official fix ever reaches the pipeline."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "runs/eval_300/l4_qwen3_14b_300"
RUN_LABEL = "l4_qwen3_14b_300"
SESSIONS = ROOT / "runs/demo/sessions"
STEPS = [("image", "Get environment"), ("repo_index", "Index the code"), ("trace", "Run the bug report"),
         ("retrieval", "Search the code"), ("agents", "Locate the bug"), ("patch", "Write and test a fix"),
         ("eval", "Official grading"), ("cleanup", "Clean up")]
NAME = dict(STEPS)
SAVED_STEP = {"Get environment": "image", "Index code": "repo_index", "Run the report": "trace", "Search code": "retrieval",
              "Locate the bug": "agents", "Fix": "patch", "Official grading": "eval", "Clean up": "cleanup"}
RESULT_CAP = 3000


def load(p: Path):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def short(eid: str | None) -> str:
    return (eid or "").split(":")[-1] or "?"


def one_line(text: str, n: int = 220) -> str:
    t = " ".join(str(text or "").split())
    return t if len(t) <= n else t[: n - 1] + "…"


def plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


# ---------------------------------------------------------------- reading a patch report

def calls_of(rep: dict) -> list[dict]:
    return [c for t in (rep.get("trajectory") or {}).get("turns") or [] for c in t.get("calls") or []]


def first_rows(rep: dict) -> list[dict]:
    """The report's example lines as they behaved on the ORIGINAL code (from the first self-test)."""
    att = rep.get("attempts") or []
    return (att[0].get("check") or {}).get("rows") or [] if att else []


def last_check(rep: dict) -> dict:
    att = rep.get("attempts") or []
    return (att[-1].get("check") or {}) if att else {}


def last_check_text(rep_or_calls) -> str:
    calls = rep_or_calls if isinstance(rep_or_calls, list) else calls_of(rep_or_calls)
    texts = [c.get("result") or "" for c in calls if c.get("tool") == "run_check" and c.get("outcome") == "check_ran"]
    return texts[-1] if texts else ""


def excluded_lines(check_text: str) -> list[str]:
    """The report lines the self-test left out, with why (check.excluded_note's wording)."""
    m = re.search(r"These lines cannot tell whether your fix works, so they do not count:\n((?:- .*\n?)+)", check_text)
    return [l[2:].strip() for l in m.group(1).splitlines() if l.startswith("- ")] if m else []


def ratio(s: str | None) -> tuple[int, int] | None:
    m = re.match(r"(\d+)/(\d+)", s or "")
    return (int(m.group(1)), int(m.group(2))) if m else None


# ---------------------------------------------------------------- the diagnosis

def diagnose(rep: dict, graded: dict | None, loc: dict | None = None, crashed: dict | None = None,
             statements: int | None = None) -> dict:
    """rep: patch_report.json ({} if the fixer never ran); graded: the official grading record (None if not graded);
    loc: {'file': bool, 'function': bool} against the official fix, or None if unknown; crashed: {'stage', 'line'}
    when a step of the pipeline itself failed. Returns the checks step by step, the step that lost the bug and why."""
    checks: list[dict] = []
    add = lambda key, label, state, text: checks.append({"key": key, "label": label, "state": state, "text": text})  # noqa: E731
    calls = calls_of(rep)
    targets = rep.get("targets") or []
    diff = (rep.get("diff") or "").strip()
    verdict = rep.get("verdict")
    if crashed:
        st = crashed["stage"]
        return {"ok": False, "stage": st, "stage_name": NAME.get(st, st),
                "headline": f"The “{NAME.get(st, st)}” step itself stopped with an error",
                "reasons": [f"The pipeline could not continue after this step. Last thing it printed: {one_line(crashed.get('line') or '(nothing)')}"],
                "checks": checks, "post_mortem": False}

    # 1. did it see the bug happen?
    rows = first_rows(rep)
    n_stmt = statements if statements is not None else rep.get("statements")
    bug_rows = [r for r in rows if r.get("was_bug")]
    env_only = [e for e in excluded_lines(last_check_text(calls)) if "environment problem" in e]
    if n_stmt == 0:
        add("trace", "Saw the bug happen", "warn",
            "The report has no code that can be run, so the pipeline never saw the bug happen. It worked from the report's words alone.")
    elif bug_rows and len(env_only) >= len(bug_rows):
        add("trace", "Saw the bug happen", "warn",
            f"The report's example failed here, but on an environment problem before it reached the buggy code ({one_line(bug_rows[0].get('before'), 120)}), so the real bug was never seen.")
    elif bug_rows:
        add("trace", "Saw the bug happen", "ok", f"The report's example fails here as reported: {one_line(bug_rows[0].get('before'), 160)}")
    elif rows:
        add("trace", "Saw the bug happen", "warn", "The report's example ran, but none of its lines showed the bug, so there was no failing line to aim at.")
    elif n_stmt:
        add("trace", "Saw the bug happen", "unknown", f"The report has {plural(n_stmt, 'runnable line')}.")

    # 2. did it point at the right code? (answer key, after grading only)
    where = ", ".join(short(t) for t in targets[:3]) or "nothing"
    if loc is None:
        add("agents", "Pointed at the right code", "unknown", f"Located: {where}. (Whether that is right can only be checked against the official fix.)")
    elif loc.get("function"):
        add("agents", "Pointed at the right code", "ok", f"Located {where}: a function the official fix also changes.")
    elif loc.get("file"):
        add("agents", "Pointed at the right code", "bad", f"Located {where}: the right file, but not a function the official fix changes.")
    else:
        add("agents", "Pointed at the right code", "bad", f"Located {where}: none of it is in a file the official fix changes.")

    # 3. did it write a change?
    out = {}
    for c in calls:
        out[c.get("outcome")] = out.get(c.get("outcome"), 0) + 1
    applied = out.get("edit_applied", 0)
    failed = out.get("edit_error", 0)
    refused = out.get("edit_refused_no_cause", 0) + out.get("edit_refused_large", 0)
    stop = (rep.get("trajectory") or {}).get("stop")
    budget = (rep.get("trajectory") or {}).get("tool_steps") or 18
    if diff:
        add_n = sum(1 for l in diff.splitlines() if l.startswith("+") and not l.startswith("+++"))
        rem_n = sum(1 for l in diff.splitlines() if l.startswith("-") and not l.startswith("---"))
        files = ", ".join(l[6:].split("/")[-1] for l in diff.splitlines() if l.startswith("+++ b/"))
        add("patch", "Wrote a change", "ok", f"Changed {files}: {plural(add_n, 'line')} added, {rem_n} removed.")
        no_patch_why = None
    else:
        if not rep:
            no_patch_why = "The fixer did not run."
        elif stop == "no_tool_calls":
            no_patch_why = "The model stopped using its tools (several replies in a row with no tool call), so it never made an edit that stuck."
        elif applied == 0 and failed + refused:
            bits = []
            if failed:
                bits.append(f"{plural(failed, 'edit')} rejected by the edit checker (the lines it quoted didn't match the code, or the result didn't parse)")
            if out.get("edit_refused_no_cause"):
                bits.append(f"{out['edit_refused_no_cause']} refused because no root cause had been stated yet")
            if out.get("edit_refused_large"):
                bits.append(f"{out['edit_refused_large']} refused for rewriting too much without a reason")
            no_patch_why = f"Every edit it tried was turned down: {'; '.join(bits)}. It ran out of its {budget} turns." if stop == "budget" else \
                f"Every edit it tried was turned down: {'; '.join(bits)}."
        elif applied:
            no_patch_why = "Its edits ended up changing nothing in the final code."
        else:
            no_patch_why = f"It spent its {budget} turns reading and reasoning and never made an edit." if stop == "budget" else "It never made an edit."
        add("patch", "Wrote a change", "bad", no_patch_why)

    # 4. what did its own self-test say?
    ctext = last_check_text(calls)
    lc = last_check(rep)
    if diff:
        excl = excluded_lines(ctext)
        if verdict == "confirmed":
            add("selftest", "Its own self-test", "ok", "Said fixed: every line that showed the bug now works, and no existing test broke.")
        elif verdict == "partial":
            add("selftest", "Its own self-test", "warn", f"Said partly fixed: {lc.get('bug_rows_fixed', 0)} of {lc.get('bug_rows', 0)} lines that showed the bug now work.")
        elif verdict == "not_fixed":
            wrong = [r for r in lc.get("rows") or [] if r.get("was_bug") and not r.get("fixed")]
            after = f" After the change it still gives: {one_line(wrong[0].get('after'), 160)}" if wrong else ""
            add("selftest", "Its own self-test", "bad", "Said not fixed: the bug still shows up in the report's example." + after)
        elif verdict == "inconclusive":
            why = ("These lines of the report could not judge the fix: " + "; ".join(one_line(e, 140) for e in excl)) if excl \
                else "No line of the report's example showed the bug on the original code, so the self-test had nothing to judge the fix with."
            add("selftest", "Its own self-test", "warn", "Could not tell. " + why)
        regs = lc.get("regressions") or []
        if regs:
            add("selftest", "Existing tests", "bad", f"Its change broke {plural(len(regs), 'existing test')} of the edited module.")

    # 5. the hidden tests
    resolved = bool(graded and graded.get("resolved"))
    if graded is None:
        add("eval", "Hidden tests", "unknown", "Not graded: even the official fix fails some of this bug's hidden tests on this machine.")
    elif graded.get("empty") or not diff:
        add("eval", "Hidden tests", "bad", "Nothing to grade: no change was handed in.")
    elif not graded.get("applied", True):
        add("eval", "Hidden tests", "bad", "The change could not be applied to the project.")
    else:
        f, p = ratio(graded.get("f2p")), ratio(graded.get("p2p"))
        parts = []
        if f:
            parts.append(f"{f[0]} of {f[1]} hidden tests that show the bug now pass")
        if p:
            parts.append(f"{p[0]} of {p[1]} other tests still pass" + (f" ({p[1] - p[0]} broken)" if p[0] < p[1] else ""))
        add("eval", "Hidden tests", "ok" if resolved else "bad", ("Pass: " if resolved else "Fail: ") + "; ".join(parts) + ".")

    post = loc is not None
    if resolved:
        return {"ok": True, "stage": "eval", "stage_name": NAME["eval"], "headline": "Fixed: the project's own hidden tests pass",
                "reasons": [], "checks": checks, "post_mortem": post}
    if graded is None:
        return {"ok": False, "stage": "eval", "stage_name": NAME["eval"], "headline": "Not graded on this machine",
                "reasons": ["This bug's hidden tests fail even with the official fix here (they need the internet), so no result counts."],
                "checks": checks, "post_mortem": post}

    reasons: list[str] = []
    f = ratio((graded or {}).get("f2p"))
    p = ratio((graded or {}).get("p2p"))
    if loc is not None and not loc.get("file"):
        stage, head = "agents", "Lost at “Locate the bug”: it looked in the wrong file"
        reasons.append(f"The locator settled on {where}, but the official fix changes a different file. Every later step worked on the wrong code, so the fix could not land.")
    elif loc is not None and not loc.get("function"):
        stage, head = "agents", "Lost at “Locate the bug”: right file, wrong function"
        reasons.append(f"The locator found the right file but pointed at {where}; the official fix changes a different function in it. The fixer may only edit the located functions.")
    elif not diff:
        stage, head = "patch", "Lost at “Write and test a fix”: no change was written"
        reasons.append(no_patch_why or "No change was written.")
    else:
        stage = "patch"
        head = "Lost at “Write and test a fix”: " + ("it edited the right function, but the change is wrong" if loc else "the change did not fix the bug")
        if f and f[0] < f[1]:
            reasons.append(f"The change ran, but {f[1] - f[0]} of {f[1]} hidden tests that show the bug still fail.")
        if p and p[0] < p[1]:
            reasons.append(f"It also broke {plural(p[1] - p[0], 'test')} that passed before.")
    if diff and verdict == "confirmed":
        reasons.append("Its own self-test said fixed, but the hidden tests disagree: the report's example was too narrow to catch what is still wrong (a “wrong hand-in”).")
    elif diff and verdict == "inconclusive":
        reasons.append("Its own self-test could not tell whether the change worked, so it was working without a reliable signal.")
    elif diff and verdict == "not_fixed":
        reasons.append("Its own self-test already showed the bug was still there; it ran out of turns before finding a better change.")
    if loc is not None and loc.get("function") and stage == "patch" and n_stmt == 0:
        reasons.append("The report had no runnable example, so the fixer could never see whether its change made the bug go away.")
    return {"ok": False, "stage": stage, "stage_name": NAME[stage], "headline": head, "reasons": reasons,
            "checks": checks, "post_mortem": post}


# ---------------------------------------------------------------- replaying a saved run

class Events(list):
    def add(self, **e):
        e.setdefault("seq", len(self))
        e["seq"] = len(self)
        self.append(e)


def _fix_event(c: dict, turn: int, of: int) -> dict:
    res = c.get("result") or ""
    return {"type": "fix", "turn": turn, "of": of, "tool": c.get("tool"), "args": c.get("args") or {},
            "result": res if len(res) <= RESULT_CAP else res[:RESULT_CAP] + "\n…", "outcome": c.get("outcome"),
            "code_changed": c.get("code_changed")}


def _patch_result(rep: dict) -> dict:
    return {"status": rep.get("status"), "verdict": rep.get("verdict"), "plan": rep.get("plan"),
            "diff": (rep.get("diff") or "")[:8000], "seconds": rep.get("seconds")}


def _eval_result(g: dict | None) -> dict:
    if g is None:
        return {"graded": False}
    return {"graded": True, "resolved": g.get("resolved"), "applied": g.get("applied"), "empty": g.get("empty"),
            "f2p": g.get("f2p"), "p2p": g.get("p2p")}


def _trace_result(rep: dict) -> dict:
    rows = first_rows(rep)
    bug = [r for r in rows if r.get("was_bug")]
    return {"status": "ran" if rows else ("no_code" if rep.get("statements") == 0 else "unknown"),
            "statements": rep.get("statements"), "ok": sum(1 for r in rows if not r.get("was_bug")),
            "errors": [one_line(r.get("before"), 300) for r in bug][:3], "frames": [], "code": ""}


def session_for(iid: str) -> Path | None:
    hits = sorted(SESSIONS.glob(f"*_{iid}")) if SESSIONS.exists() else []
    hits = [h for h in hits if (h / "live.jsonl").exists() and (h / "run.log").exists()]
    return hits[-1] if hits else None


def saved_graded() -> dict:
    return (load(ROOT / "results/layer4_eval.json").get("runs", {}).get(RUN_LABEL) or {}).get("instances") or {}


def saved_loc(iid: str) -> dict | None:
    v = (load(RUN / "metrics_cache.json").get(iid) or {}).get("v")
    return v if isinstance(v, dict) and v else None


def replay_events(iid: str) -> list[dict]:
    s = session_for(iid)
    return _from_session(iid, s) if s else _from_run(iid)


def _from_run(iid: str) -> list[dict]:
    st = load(RUN / "data.json")
    b = next((x for x in st.get("bugs", []) if x["id"] == iid), None)
    if b is None:
        return []
    rep = load(RUN / "out" / iid / "patch_report.json")
    g = saved_graded().get(iid)
    secs = {SAVED_STEP.get(s["name"]): s["secs"] for s in b.get("stepTimes") or []}
    ev = Events()
    ev.add(type="start", bug=iid, mode="replay", source="the saved 300-bug run (qwen3:14b)")
    ev.add(type="note", text="Replaying this bug from the saved 300-bug run. The fixer's reasoning and every tool call are its real records; "
                             "for the earlier steps only their results were saved, so the locating agent's step-by-step thinking isn't shown. "
                             "The two recorded demo sessions show that too.")
    for key, name in STEPS:
        if key == "cleanup":
            continue
        ev.add(type="stage", key=key, name=name, state="start")
        if key == "image":
            ev.add(type="line", stage=key, text="The bug's SWE-bench image: the project at the buggy version, with its own Python and packages.")
        elif key in ("repo_index", "retrieval") and secs.get(key) is None:
            ev.add(type="line", stage=key, text="Reused the result of an earlier run.")
        elif key == "trace":
            ev.add(type="result", stage=key, data=_trace_result(rep))
        elif key == "agents":
            t = rep.get("targets") or []
            ev.add(type="result", stage=key, data={"status": "ok" if t else "failed", "primary": t[0] if t else None,
                                                  "files": sorted({x.split(":")[0] for x in t}), "edit": t, "analysis": ""})
        elif key == "patch":
            if rep.get("plan"):
                ev.add(type="plan", steps=rep["plan"])
            of = (rep.get("trajectory") or {}).get("tool_steps") or 18
            for t in (rep.get("trajectory") or {}).get("turns") or []:
                if not t.get("calls"):
                    ev.add(type="fix", turn=t.get("turn", 0), of=of, no_tool=True, tool=None, args={}, result=t.get("content") or "", outcome="nudged")
                for c in t.get("calls") or []:
                    ev.add(**_fix_event(c, t.get("turn", 0), of))
            ev.add(type="result", stage=key, data=_patch_result(rep))
        elif key == "eval":
            ev.add(type="result", stage=key, data=_eval_result(g))
        ev.add(type="stage", key=key, name=name, state="done", secs=secs.get(key))
    ev.add(type="diagnosis", **diagnose(rep, g, saved_loc(iid)))
    ev.add(type="end", stopped=False, resolved=bool(g and g.get("resolved")), graded=g is not None)
    return list(ev)


LOG_HEAD = re.compile(r"^=== (\w+): ")


def _from_session(iid: str, d: Path) -> list[dict]:
    """A recorded live demo, rebuilt from its run.log, live.jsonl (the agents' and fixer's calls) and outputs."""
    blocks: dict[str, list[str]] = {}
    cur = None
    for line in (d / "run.log").read_text(encoding="utf-8", errors="replace").splitlines():
        m = LOG_HEAD.match(line)
        if m:
            cur = m.group(1)
            blocks[cur] = []
        elif cur:
            blocks[cur].append(line)
    live = [json.loads(l) for l in (d / "live.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    rep = load(d / "out" / iid / "patch_report.json")
    g = (load(d / "results/layer4_eval.json").get("runs", {}).get("demo") or {}).get("instances", {}).get(iid)
    ev = Events()
    ev.add(type="start", bug=iid, mode="replay", source=f"a recorded live demo ({d.name[:8]})")
    ev.add(type="note", text="Replaying a recorded live demo of this bug: every step, the locating agent's thinking and every tool call are as they happened.")
    for key, name in STEPS:
        if key == "cleanup" or (key != "image" and key not in blocks):
            continue
        ev.add(type="stage", key=key, name=name, state="start")
        lines = blocks.get(key, [])
        if key == "image":
            ev.add(type="line", stage=key, text="The bug's SWE-bench image was already on the demo computer.")
        elif key == "repo_index":
            m = next((re.search(r"(\d+) files, (\d+) classes, (\d+) methods, (\d+) functions", l) for l in lines if "files," in l), None)
            if m:
                ev.add(type="result", stage=key, data={"files": int(m.group(1)), "classes": int(m.group(2)),
                                                      "functions": int(m.group(3)) + int(m.group(4))})
        elif key == "trace":
            ev.add(type="result", stage=key, data=_trace_result(rep))
        elif key == "retrieval":
            m = next((re.search(r"top3 (\[.*\])", l) for l in lines if "top3" in l), None)
            if m:
                try:
                    top = json.loads(m.group(1).replace("'", '"'))
                    ev.add(type="result", stage=key, data={"top": [{"id": t, "why": []} for t in top]})
                except ValueError:
                    pass
        elif key == "agents":
            for e in live:
                if e.get("kind") != "agent":
                    continue
                if e.get("role") == "tool":
                    ev.add(type="agent_tool", stage_name=e.get("stage"), tool=e.get("tool"), args=e.get("args"), chars=e.get("chars"))
                elif (e.get("content") or "").strip():
                    ev.add(type="agent_say", stage_name=e.get("stage"), text=str(e.get("content"))[:2500])
            t = rep.get("targets") or []
            ev.add(type="result", stage=key, data={"status": "ok" if t else "failed", "primary": t[0] if t else None,
                                                  "files": sorted({x.split(":")[0] for x in t}), "edit": t, "analysis": ""})
        elif key == "patch":
            if rep.get("plan"):
                ev.add(type="plan", steps=rep["plan"])
            for e in live:
                if e.get("kind") == "fix_call":
                    res = e.get("result") or ""
                    ev.add(type="fix", turn=e.get("turn", 0), of=e.get("of", 18), tool=e.get("tool"), args=e.get("args") or {},
                           result=res if len(res) <= RESULT_CAP else res[:RESULT_CAP] + "\n…", outcome=e.get("outcome"))
            ev.add(type="result", stage=key, data=_patch_result(rep))
        elif key == "eval":
            ev.add(type="result", stage=key, data=_eval_result(g))
        ev.add(type="stage", key=key, name=name, state="done")
    same = saved_loc(iid) if (load(RUN / "out" / iid / "patch_report.json").get("targets") == rep.get("targets")) else None
    ev.add(type="diagnosis", **diagnose(rep, g, same))
    ev.add(type="end", stopped=False, resolved=bool(g and g.get("resolved")), graded=g is not None)
    return list(ev)


def live_localization(ws: Path, iid: str) -> dict | None:
    """Right file / function of a live demo's located code against the official fix, if the private records are on this
    machine (they are on the evaluation machine only). Used for the explanation after grading, never by the pipeline."""
    sys.path.insert(0, str(ROOT / "runs/eval_300"))
    try:
        import pipeline_view                                                          # noqa: PLC0415
    except ImportError:
        return None
    rec = pipeline_view.harness().get(iid)
    agent = load(ws / "agent_report.json")
    if not rec or agent.get("status") != "ok":
        return None
    files, funcs = pipeline_view.gold_targets(rec["patch"], load(ws / "repository_index.json"))
    pl = agent.get("problem_location") or {}
    ids = set(agent.get("edit_locations") or []) | set(pl.get("entities") or [])
    found = {i.split(":")[0] for i in ids} | set(pl.get("files") or [])
    return {"file": bool(files & found), "function": bool(funcs & ids)}


if __name__ == "__main__":
    for i in sys.argv[1:]:
        evs = replay_events(i)
        d = next((e for e in evs if e["type"] == "diagnosis"), {})
        print(f"{i}: {len(evs)} events · {d.get('headline')}")
        for r in d.get("reasons", []):
            print("   why:", r)
        for c in d.get("checks", []):
            print(f"   [{c['state']:7}] {c['label']}: {c['text']}")
