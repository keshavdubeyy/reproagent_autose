"""Layer 4, second edit mode: the model edits through tool calls (Ollama native tool calling).

The edit tools follow the editor tools of SWE-agent / AutoSE-Labs/autose (edit_file with
old_str -> new_str, DR-007): one exact, validated change per call, applied in place to the
working copy, which persists between calls. The model reads, edits, checks and submits in
whatever order it likes, as in mini-swe-agent's loop, but with editing tools instead of a shell.
  view_code(function)                 the current code of a function it may edit
  replace(function, old, new)         exact lines -> new lines, inside that function
  write_function(function, code)      a whole new version, or a new method / helper
  run_check()                         run the report's example and the tests on the current code
  submit()                            finish (the code is checked first if it changed)
Same guards as the JSON mode: only located (or paged-in) code can change, every edit must match
exactly once and leave the file parsing, nothing on disk changes. Each run_check is an attempt;
the best by check.score is kept. Old tool output is evicted when the context fills up.
Used by default for the slm8 / slm14 profiles; the slm4 profile answers in JSON.

With the profile's `enforce` (ADR 0014) the loop's expectations become rules the harness enforces:
  state_cause(function, observed, expected, cause)   required before the first edit: a root-cause
                                      hypothesis with its evidence; it may be restated later
  proportion   an edit that rewrites most of a function (against the original) needs a
               `justification` saying why the stated cause needs that much; else it is refused
  submit       refused while the bug lines (the report's failing lines and the validated
               reproduction tests) do not all pass (check.confirmed); when the turns run out the
               best attempt by check.strict_score is kept, never simply the last
When the original code shows no bug line at all there is nothing to confirm, and submit is allowed.
"""
from __future__ import annotations

import json

from autose.patch import check, prompts
from autose.patch.edits import EditError, Workspace, apply_edits
from autose.live import emit

TOOL_OUT_CHARS = 2000
KEEP_RECENT_TOOL_OUTPUTS = 4
MAX_NUDGES = 3     # turns in a row without a tool call (mini-swe-agent: max_consecutive_format_errors)
# proportion (ADR 0014): an edit is large when it changes more than this share of a function's original
# lines, and at least LARGE_EDIT_LINES of them, in a function of at least SMALL_FUNCTION lines
LARGE_EDIT_SHARE = 0.5
LARGE_EDIT_LINES = 6
SMALL_FUNCTION = 8
MIN_CAUSE_CHARS = 20
TRACE_ARG_CHARS = 4000   # trajectory record: tool arguments and results kept per call
TRACE_OUT_CHARS = 4000


def changed_lines(old: str, new: str) -> int:
    """Lines of `old` replaced or removed, or lines added, whichever is more, by a line diff."""
    import difflib
    a, b = old.splitlines(), new.splitlines()
    n = 0
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag != "equal":
            n += max(i2 - i1, j2 - j1)
    return n


def is_large(old: str, new: str) -> tuple[bool, int, int]:
    """(disproportionate?, changed lines, function lines) for one function's original and new code."""
    total = len(old.splitlines())
    n = changed_lines(old, new)
    return total >= SMALL_FUNCTION and n >= LARGE_EDIT_LINES and n > LARGE_EDIT_SHARE * total, n, total


def tool_specs(names: list[str], enforce: bool = False) -> list[dict]:
    fn = {"type": "string", "description": "function or method name", "enum": names}
    why = {"justification": {"type": "string", "description": "only for a large change: why the stated "
                             "root cause needs this much of the function changed"}} if enforce else {}

    def spec(name, desc, props, req):
        return {"type": "function", "function": {"name": name, "description": desc, "parameters": {
            "type": "object", "properties": props, "required": req}}}
    tools = [
        spec("view_code", "Show the current code of a function you may edit.", {"function": fn}, ["function"]),
        spec("replace", "Replace exact existing lines inside a function (copy them from the code shown).",
             {"function": fn, "old": {"type": "string", "description": "exact existing lines, 1 to 5"},
              "new": {"type": "string", "description": "the lines that replace them"}} | why, ["function", "old", "new"]),
        spec("write_function", "Write a complete new version of a function, or a new method / helper "
             "(function = \"(new method)\" or \"(new function)\").",
             {"function": fn, "code": {"type": "string", "description": "the complete def"}} | why, ["function", "code"]),
        spec("run_check", "Run the bug report's example code and the existing tests on the current code.", {}, []),
        spec("submit", "Finish: the current code is your fix." + (" Accepted only once run_check confirms "
             "the fix." if enforce else ""), {}, []),
    ]
    if enforce:
        text = {"type": "string"}
        tools.insert(1, spec(
            "state_cause", "Before editing: your root-cause hypothesis, with its evidence. You may state a "
            "new one later if the checks show it was wrong.",
            {"function": fn | {"description": "the function whose code is wrong"},
             "observed": text | {"description": "what the code does now (the wrong value or error, and where)"},
             "expected": text | {"description": "what it should do"},
             "cause": text | {"description": "why the current code produces the wrong behaviour: the line "
                              "or value responsible, and the evidence for it"}},
            ["function", "observed", "expected", "cause"]))
    return tools


def _arg(call: dict, key: str) -> str:
    v = (call.get("arguments") or {}).get(key, "")
    return v if isinstance(v, str) else json.dumps(v)


def evict(messages: list[dict], budget_chars: int) -> list[dict]:
    """Shrink old tool outputs once the conversation outgrows the budget (the newest stay whole)."""
    total = sum(len(m.get("content") or "") for m in messages)
    if total <= budget_chars:
        return messages
    tool_idx = [i for i, m in enumerate(messages) if m["role"] == "tool"]
    out = list(messages)
    for i in tool_idx[:-KEEP_RECENT_TOOL_OUTPUTS]:
        if len(out[i]["content"]) > 120:
            out[i] = out[i] | {"content": out[i]["content"][:100] + " [... older output removed to save space]"}
    return out


def tool_loop(job, llm, steps: list[str]) -> tuple[list[dict], int | None]:
    from autose.patch.loop import code_block, record, check_line   # shared with the JSON loop

    prof = job.prof
    ws = Workspace(read=job.original)
    task = prompts.TASK.format(report=job.report, diagnosis=job.diagnosis, code=job.code({}))
    if steps:
        task += prompts.STEPS.format(steps="\n".join(f"{i + 1}. {s}" for i, s in enumerate(steps)))
    enforce = prof.enforce
    system = (prompts.TOOL_SYSTEM_ENFORCED if enforce else prompts.TOOL_SYSTEM) + (prompts.FIX_RULES if prof.fix_rules else "")
    messages = [{"role": "system", "content": system},
                {"role": "user", "content": task + (prompts.TOOL_TASK_ENFORCED if enforce else prompts.TOOL_TASK)}]
    attempts: list[dict] = []
    best, nudges, checked_diff, done = None, 0, None, False
    rank = check.strict_score if enforce else check.score
    # four-state verdict (Experiment 1, docs/check-repair-experiment-1.md): only the bug lines that can judge a
    # fix count; with none left, the check cannot tell and a submit is not refused
    excl = job.exclusions() if prof.verdict4 else {}
    judging = [i for i in check.failing_statements(job.before, job.exp, job.obs)[0] if i not in excl] \
        if prof.verdict4 else []
    if prof.verdict4:
        rank = lambda c: check.verdict_score(c, excl)
        job.log(f"  verdict4: {len(judging)} judging bug line(s), excluded {excl or 'none'}")
    stats = job.enforcement
    if enforce:
        stats.update({"causes": [], "edits_refused_no_cause": 0, "large_edits_refused": 0, "large_edits_justified": [],
                      "submits_refused": 0, "confirmed_at_check": None, "turns_used": 0, "budget_exhausted": False})
    causes: list[dict] = []
    justified: set[str] = set()
    budget = int(prof.num_ctx * 2.6)  # characters, about 3.5 per token, minus room for the answer

    def find(name: str):
        return next((t for t in job.targets if t["name"] == name), None) or \
            next((m for ms in job.members.values() for m in ms if m["name"] == name), None)

    def run_check(step: int) -> str:
        nonlocal best, checked_diff, done
        diff = ws.diff()
        if not diff:
            return "No change has been made yet."
        if diff == checked_diff:
            return "Nothing changed since the last check."
        att = {"n": len(attempts), "step": step, "diff": diff, "edits": list(ws.log), "errors": []}
        attempts.append(att)
        c = job.check(dict(ws.files))
        record(att, c)
        checked_diff = diff
        job.log(f"  check {att['n']} (turn {step}): {check_line(c)}")
        if best is None or rank(c) > rank(attempts[best].get("check_full")):
            best = att["n"]
        if prof.verdict4:
            v = att["verdict"] = check.verdict(c, excl)
            job.log(f"    verdict: {v}")
            fb = check.feedback(c, job.stmts, job.exp, ws.text, job.files) + check.excluded_note(excl, job.stmts)
            if v == "confirmed":
                done = True
                stats["confirmed_at_check"] = att["n"]
                return prompts.VERDICT_CONFIRMED.format(feedback=fb)
            new, note = job.page_faults(c, dict(ws.files))
            att["paged_in"] = [e["id"] for e in new]
            more = note + ("\nUse view_code to read it." if new else "")
            fixed = sum(1 for r in c["rows"] if r.get("was_bug") and r["i"] not in excl and r.get("bug_gone"))
            if v == "partial":
                return prompts.VERDICT_PARTIAL.format(feedback=fb, fixed=fixed, total=len(judging)) + more
            if v == "inconclusive":
                return prompts.VERDICT_INCONCLUSIVE.format(feedback=fb) + more
            return prompts.VERDICT_NOT_FIXED.format(feedback=fb) + more
        if (check.confirmed(c) or (not job.evidence and check.good_enough(c))) if enforce else check.good_enough(c):
            done = True
            if enforce and check.confirmed(c):
                stats["confirmed_at_check"] = att["n"]
            return "The bug is fixed: " + check.feedback(c, job.stmts, job.exp, ws.text, job.files) + "\nCall submit."
        new, note = job.page_faults(c, dict(ws.files))
        att["paged_in"] = [e["id"] for e in new]
        return (check.feedback(c, job.stmts, job.exp, ws.text, job.files) + note
                + ("\nUse view_code to read it." if new else "") + "\nFix what is still wrong, then run_check again.")

    def execute(call: dict, step: int) -> str:
        nonlocal done
        name = call.get("name")
        if name == "run_check":
            return run_check(step)
        if name == "submit":
            out = run_check(step) if ws.diff() and ws.diff() != checked_diff else ""
            # refused while a judging line could still confirm the fix and turns remain; with verdict4 a bug whose
            # check cannot tell (no judging line) may be submitted once it has been checked
            can_confirm = bool(judging) if prof.verdict4 else bool(job.evidence)
            if enforce and not done and can_confirm and step < prof.tool_steps - 1:
                # not confirmed: the submit is refused while turns remain (ADR 0014)
                stats["submits_refused"] += 1
                last = attempts[-1].get("check_full") if attempts and ws.diff() else None
                state = (f"{last['bug_rows_fixed']} of {last['bug_rows']} bug lines now pass"
                         if last else "no change has been checked yet")
                return (out + "\n" + prompts.SUBMIT_REFUSED.format(state=state)).strip()
            done = True
            return (out + "\nSubmitted.").strip()
        fn = _arg(call, "function")
        if name == "state_cause" and enforce:
            rec = {k: _arg(call, k).strip() for k in ("function", "observed", "expected", "cause")}
            missing = [k for k, v in rec.items() if not v]
            if missing or len(rec["cause"]) < MIN_CAUSE_CHARS:
                return ("Error: give function, observed, expected and cause; the cause must say which line or "
                        "value is responsible and why" + (f" (missing: {', '.join(missing)})" if missing else "") + ".")
            if find(rec["function"]) is None and rec["function"] not in job.allowed:
                return f"Unknown function {rec['function']!r}; you may name: {', '.join(job.allowed[:-2])}"
            rec["step"] = step
            causes.append(rec)
            stats["causes"].append(rec)
            return "Root cause recorded. Now make the smallest edit that removes it, then run_check."
        if name == "view_code":
            t = find(fn)
            if t is None:
                return f"Unknown function {fn!r}; you may view: {', '.join(job.allowed[:-2])}"
            code, first, last = code_block(ws.text, t)
            return f"{t['id']} (lines {first}-{last}):\n{code}"
        if name in ("replace", "write_function"):
            edit = {"function": fn, "search": _arg(call, "old") if name == "replace" else "",
                    "code": _arg(call, "new") if name == "replace" else _arg(call, "code")}
            if name == "replace" and not edit["search"].strip():
                return "Error: old is empty; copy the exact lines to change, or use write_function."
            if enforce and not causes:
                stats["edits_refused_no_cause"] += 1
                return "Error: nothing was changed. Call state_cause first: your root-cause hypothesis and its evidence."
            trial = Workspace(read=job.original, files=dict(ws.files))
            try:
                errors = apply_edits(trial, [edit], job.targets, job.classes, job.members, job.others)
            except EditError as e:
                errors = [str(e)]
            if errors:
                return "Error: " + "; ".join(errors) + "\nNothing was changed."
            if trial.files == ws.files:
                return "That edit changes nothing."
            t0 = find(fn) if fn not in ("(new method)", "(new function)") else None
            if enforce and t0 is not None and fn not in justified:
                # proportion against the ORIGINAL function, so many small edits add up (ADR 0014)
                try:
                    before_code, after_code = code_block(job.original, t0)[0], code_block(trial.text, t0)[0]
                except EditError:
                    before_code = after_code = ""
                large, n, total = is_large(before_code, after_code)
                if large:
                    why_text = _arg(call, "justification").strip()
                    if len(why_text) < MIN_CAUSE_CHARS:
                        stats["large_edits_refused"] += 1
                        return prompts.LARGE_EDIT.format(n=n, total=total, function=fn, cause=causes[-1]["cause"][:300])
                    justified.add(fn)
                    stats["large_edits_justified"].append({"function": fn, "changed": n, "of": total,
                                                           "justification": why_text[:400]})
            ws.files, ws.log = trial.files, ws.log + trial.log
            t = find(fn) if fn not in ("(new method)", "(new function)") else None
            shown = code_block(ws.text, t)[0] if t else ""
            return f"Done: {trial.log[-1]}." + (f" The function now reads:\n{shown[:1200]}" if shown else "")
        return f"Unknown tool {name!r}."

    # trajectory (observability only: nothing below changes what the model sees or what is kept)
    turns: list[dict] = []
    viewed: set = set()
    shown_ids = {t["id"] for t in job.targets}          # code already in the task prompt
    stop = "budget"

    def traced(c: dict, step: int) -> tuple[str, dict]:
        """Run one tool call and describe what it did, from the state before and after it."""
        name, fn = c.get("name", ""), _arg(c, "function")
        files0, n_att, n_cause, best0 = dict(ws.files), len(attempts), len(causes), best
        refused0 = {k: stats.get(k, 0) for k in ("edits_refused_no_cause", "large_edits_refused", "submits_refused")}
        out = execute(c, step)
        rec = {"tool": name, "args": {k: (v if isinstance(v, str) else json.dumps(v))[:TRACE_ARG_CHARS]
                                      for k, v in (c.get("arguments") or {}).items()},
               "result": out[:TRACE_OUT_CHARS], "code_changed": ws.files != files0}
        if len(attempts) > n_att:
            a = attempts[-1]
            cf = a.get("check_full") or {}
            rec["check"] = {"n": a["n"], "became_best": best == a["n"] and best0 != a["n"],
                            "bug_rows_fixed": cf.get("bug_rows_fixed"), "bug_rows": cf.get("bug_rows"),
                            "regressions": len(cf.get("regressions") or []), "broke": cf.get("broke"),
                            "confirmed": check.confirmed(cf), "paged_in": a.get("paged_in", [])}
        refused = [k for k, v in refused0.items() if stats.get(k, 0) > v]
        if name == "view_code":
            t = find(fn)
            key = (fn, code_block(ws.text, t)[0]) if t else None
            outcome = "view_unknown" if t is None else "view_repeat" if key in viewed else \
                "view_in_prompt" if t["id"] in shown_ids and t["file"] not in ws.files else "view"
            if key:
                viewed.add(key)
        elif name == "state_cause":
            outcome = "cause_recorded" if len(causes) > n_cause else "cause_rejected"
            if len(causes) > n_cause and n_cause and causes[-1]["cause"] == causes[-2]["cause"]:
                outcome = "cause_repeat"
        elif name in ("replace", "write_function"):
            outcome = ("edit_applied" if rec["code_changed"] else "edit_refused_no_cause" if refused[:1] == ["edits_refused_no_cause"]
                       else "edit_refused_large" if "large_edits_refused" in refused
                       else "edit_noop" if out.startswith("That edit changes nothing") else "edit_error")
        elif name == "run_check":
            outcome = "check_ran" if "check" in rec else "check_nothing_new" if out.startswith("Nothing changed") \
                else "check_no_change_yet"
        elif name == "submit":
            outcome = "submit_refused" if "submits_refused" in refused else "submitted"
        else:
            outcome = "unknown_tool"
        rec["outcome"] = outcome
        return out, rec

    for step in range(prof.tool_steps):
        if enforce:
            stats["turns_used"] = step + 1
        u0 = dict(getattr(llm, "usage", {}) or {})
        r = llm.chat(evict(messages, budget), tools=tool_specs(job.allowed, enforce), max_tokens=prof.answer_tokens)
        u1 = getattr(llm, "usage", {}) or {}
        calls = r.get("tool_calls") or []
        turn = {"turn": step, "content": (r.get("content") or "")[:TRACE_OUT_CHARS],
                "prompt_tokens": r.get("prompt_tokens"),
                "output_tokens": u1.get("output_tokens", 0) - u0.get("output_tokens", 0),
                "seconds": round(u1.get("seconds", 0) - u0.get("seconds", 0), 1),
                "context_shrunk": u1.get("shrunk", 0) > u0.get("shrunk", 0),
                "calls": [], "calls_dropped": max(0, len(calls) - 3)}
        turns.append(turn)
        msg = {"role": "assistant", "content": r.get("content", "")}
        if calls:
            msg["tool_calls"] = [{"function": {"name": c["name"], "arguments": c.get("arguments") or {}}} for c in calls]
        messages.append(msg)
        if not calls:
            emit("fix_turn", turn=step, of=prof.tool_steps, thought=turn["content"][:1500], no_tool=True)
            nudges += 1
            turn["nudged"] = True
            if nudges >= MAX_NUDGES:
                job.log(f"  turn {step}: no tool call {nudges} times in a row, stopping")
                stop = "no_tool_calls"
                break
            messages.append({"role": "user", "content": prompts.TOOL_NUDGE})
            continue
        nudges = 0
        for c in calls[:3]:
            out, rec = traced(c, step)
            turn["calls"].append(rec)
            emit("fix_call", turn=step, of=prof.tool_steps, thought=turn["content"][:1500], **rec)
            messages.append({"role": "tool", "content": out[:TOOL_OUT_CHARS], "tool_name": c.get("name", "")})
            if done:
                break
        if done:
            stop = "submitted" if turn["calls"][-1]["tool"] == "submit" else "fixed_at_check"
            break
    if ws.diff() and ws.diff() != checked_diff:   # edits made but never checked: check them now
        run_check(prof.tool_steps)
        job.trajectory["checked_after_loop"] = True
    if enforce:
        stats["budget_exhausted"] = not done and stats["turns_used"] >= prof.tool_steps
    job.trajectory.update({"turns": turns, "stop": stop, "tool_steps": prof.tool_steps})
    return attempts, best
