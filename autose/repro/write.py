"""Reproduction stage: the model writes small assert-style tests from the bug report, and the
harness keeps only those that fail on the buggy code in the way the report describes.

After MarsCode Agent and Honeycomb (reproduction scripts written by the model, the final patch
chosen among candidates by them) and Agentless's generated reproduction tests, with the warning
of Meng et al. 2024 (arXiv 2411.10213, insight 12) taken as the design rule: an incorrect
reproduction can sink the whole fix, so a test is trusted only after the gate.
  write   one call (a second, sampled, if nothing survives): tests for the report's own case
          ("report") and for one or two nearby inputs of the same kind ("variant"), because the
          benchmark's hidden tests check more cases than the report's example
  gate    each test runs on the untouched snapshot in the sandbox. Kept only if it fails there:
          an AssertionError (the expected value is not what the buggy code gives) or an error
          raised inside the repository. A test that passes on buggy code tests nothing; one that
          fails in its own code (NameError, SyntaxError, a typo in an API name) is broken.
  validate (ADR 0014, --validate) a test that passes the gate must also be about the reported bug:
          it runs the located code (Layer 3's functions), or fails inside the located files, or
          raises the error the report names. Rejected tests are sent back with the reason and
          replacements asked for, until MIN_KEPT tests are kept or VALIDATE_ROUNDS rounds are used.
          Each kept test gets a fingerprint, so the fixing step can tell it reached it unchanged.
Inputs are only public: the bug report, Layer 3's report, the report's code (trace.json) and
the located functions' signatures. Output: workspaces/<id>/repro.json.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from autose.patch import check

ANSWER_TOKENS = 1600
MAX_TESTS = 5
REPORT_CHARS = 2200
BROKEN = ("SyntaxError", "NameError", "ImportError", "ModuleNotFoundError", "IndentationError")
MIN_KEPT = 2
VALIDATE_ROUNDS = 3

SYSTEM = """You write small reproduction tests for a bug report, in Python 3.9. You do not fix
the bug. Each test is a few plain statements ending in one or more `assert` lines that state what
the CORRECT code must do, as the report describes it. Rules:
- Use only the public API used in the report; import what you use in each test.
- No pytest, no fixtures, no prints, no files, no network; each test runs on its own.
- Assert exact values only when the report gives them; otherwise assert what must hold (no
  exception, a type, an equality between two ways of computing the same thing).
Answer in JSON: tests, a list of {name, kind, code}; kind is "report" for the report's own case,
"variant" for the same kind of case with other inputs (the fix must handle those too)."""

TASK = """Bug report:
{report}

The report's own code (as runnable statements):
{code}

{context}Write {n} tests: one or two of kind "report", the rest of kind "variant"."""

REPLACE = """Some tests were rejected:
{why}
{kept}Write {n} new tests to replace them. Each must FAIL on the buggy code because of the reported
bug (its assert does not hold, or the bug's error is raised inside the library), must exercise the
code the bug is in, and must pass once the bug is fixed. Use only names the report uses."""

RETRY = """None of these tests reproduced the bug on the buggy code:
{why}
Write {n} new tests. A test must FAIL on the buggy code (its assert does not hold, or the bug's
error is raised) and pass once the bug is fixed. Use only names the report uses."""


def schema() -> dict:
    return {"type": "object", "required": ["tests"], "properties": {"tests": {
        "type": "array", "minItems": 1, "maxItems": MAX_TESTS, "items": {
            "type": "object", "required": ["name", "kind", "code"], "properties": {
                "name": {"type": "string"}, "kind": {"type": "string", "enum": ["report", "variant"]},
                "code": {"type": "string"}}}}}}


def report_text(report: dict) -> str:
    from autose.patch.loop import report_text as rt
    return rt(report, REPORT_CHARS)


def gate(run: dict, tests: list[dict]) -> tuple[list[dict], list[dict]]:
    """(kept, rejected) from a run of the tests on the buggy code."""
    recs = {r["i"]: r for r in run.get("statements", [])}
    kept, rejected = [], []
    for i, t in enumerate(tests):
        r = recs.get(i)
        if r is None:
            rejected.append(t | {"why": "did not run (time limit)"})
        elif r["ok"]:
            rejected.append(t | {"why": "passes on the buggy code, so it does not test the bug"})
        elif str(r["error"]).startswith("AssertionError") or r.get("frames"):
            if str(r["error"]).startswith(BROKEN) and not r.get("frames"):
                rejected.append(t | {"why": f"broken test: {r['error'][:120]}"})
            else:
                kept.append(t | {"before": r["error"][:200],
                                 "frame_files": sorted({f[0] for f in r.get("frames") or []})})
        else:
            rejected.append(t | {"why": f"fails in the test's own code: {r['error'][:120]}"})
    return kept, rejected


def located(agent: dict, index: dict) -> tuple[list, set]:
    """Layer 3's located code as line ranges ([[file, first, last]]) and its files."""
    ents = {e["id"]: e for e in index["entities"]}
    pl = agent.get("problem_location") or {}
    ids = list(agent.get("edit_locations") or []) + list(pl.get("entities") or [])
    spans = [ents[i] for i in dict.fromkeys(ids) if i in ents and not ents[i]["is_test"]
             and ents[i]["kind"] in ("function", "method", "class")]
    return [[e["file"], e["start_line"], e["end_line"]] for e in spans], {e["file"] for e in spans}


def relevance(repo: str, snapshot: Path, kept: list[dict], agent: dict, index: dict,
              report: str) -> tuple[list[dict], list[dict]]:
    """(related, unrelated) among tests that passed the gate. Related: it runs located code, or fails
    inside a located file, or raises an error the report names. With no located code, or when the
    line run is unavailable, nothing can be told apart and every test counts as related."""
    ranges, files = located(agent, index)
    if not kept or not ranges:
        return kept, []
    run = check.line_run(repo, snapshot, [t["code"] for t in kept], ranges)
    if run.get("status") in ("unavailable", None) and not run.get("lines"):
        return kept, []
    lines = run.get("lines", {})
    related, unrelated = [], []
    for i, t in enumerate(kept):
        err = str(t.get("before", "")).split(":")[0].strip()
        if any(lines.get(str(i), {}).values()) or files & set(t.get("frame_files", [])) or \
                (err and err != "AssertionError" and err in report):
            related.append(t)
        else:
            unrelated.append(t | {"why": "fails without running the code the bug is in, so it does not test "
                                         "the reported bug: " + str(t.get("before", ""))[:80]})
    return related, unrelated


def _reason(why: str) -> str:
    for key in ("passes on the buggy code", "broken test", "fails in the test's own code", "fails without running",
                "did not run", "duplicate", "weak check", "asserts a value the report does not state",
                "fails, but not the way the report describes"):
        if why.startswith(key):
            return key
    return "other"


STRICT_SYSTEM = """You write small reproduction tests for a bug report, in Python 3.9. You do not fix
the bug. A test must FAIL on the buggy code exactly the way the report describes, and pass once the bug is
fixed. Rules:
- Use only the public API used in the report; import what you use in each test.
- Assert only values the report itself states as correct (copy them exactly). Never compute an expected
  value yourself, and never test other inputs whose correct result the report does not give.
- If the report shows an error being raised, a test may simply run the report's code that raises it, with
  no assert: it fails while the error is raised and passes once it is not.
- No weak checks: no `is not None`, `isinstance`, `hasattr`, `in` membership or bare truthiness.
- No pytest, no fixtures, no prints, no files, no network; each test runs on its own.
Answer in JSON: tests, a list of {name, kind, code}; kind is "report"."""

STRICT_REPLACE = """Some tests were rejected:
{why}
{kept}Write {n} new tests to replace them, following the rules: assert only values the report states,
or run the report's code that raises the reported error. Each must fail on the buggy code the way the report
describes."""


def strict_filter(tests: list[dict], report: str, observed: str) -> tuple[list[dict], list[dict]]:
    """(kept, rejected) among tests that passed the gate: a kept test fails as the report describes (strict.symptom)
    and asserts nothing the report does not state and nothing weak (strict.kinds)."""
    from autose.repro.strict import kinds, symptom
    kept, rejected = [], []
    for t in tests:
        ks = kinds(t["code"], report)
        sym = symptom({"error": t.get("before", ""), "frames": t.get("frame_files")}, observed, report)
        if "weak" in ks:
            rejected.append(t | {"why": "weak check (is not None, isinstance, membership): it would pass wrong fixes"})
        elif "invented_value" in ks:
            rejected.append(t | {"why": "asserts a value the report does not state: write only the report's values"})
        elif sym is None:
            rejected.append(t | {"why": f"fails, but not the way the report describes: {t.get('before', '')[:100]}"})
        else:
            kept.append(t | {"symptom": sym, "assert_kinds": ks})
    return kept, rejected


def reproduce(repo: str, original_report: dict, agent: dict, index: dict, snapshot: Path, llm,
              trace: dict | None = None, n_tests: int = 4, log=print, validate: bool = False,
              strict: bool = False) -> dict:
    """strict (implies validate): the stricter writer and filter of autose/repro/strict.py."""
    validate = validate or strict
    t0 = time.time()
    snapshot = Path(snapshot)
    stmts = (trace or {}).get("code") or []
    ents = {e["id"]: e for e in index["entities"]}
    sigs = []
    for i in (agent.get("problem_location") or {}).get("entities", [])[:4]:
        e = ents.get(i)
        if e:
            try:
                line = (snapshot / e["file"]).read_text(encoding="utf-8").splitlines()[e["start_line"] - 1].strip()
            except (OSError, IndexError):
                line = ""
            sigs.append(f"- {e['qualified_name']}: {line}")
    context = ("Code the bug is in (for names and arguments only):\n" + "\n".join(sigs) + "\n\n") if sigs else ""
    from autose.trace.runner import REPOS
    pre = REPOS.get(repo, {}).get("preamble") or []
    if pre:
        context += "Already defined before each test: " + "; ".join(pre)[:300] + "\n\n"
    task = TASK.format(report=report_text(original_report), code="\n".join(stmts)[:1500] or "(none)",
                       context=context, n=n_tests)
    if strict:
        task = task.rsplit("Write ", 1)[0] + f"Write {n_tests} tests of kind \"report\"."
    messages = [{"role": "system", "content": STRICT_SYSTEM if strict else SYSTEM},
                {"role": "user", "content": task}]
    from autose.patch.loop import expectation
    observed = expectation(original_report, {})[1]
    temperature = getattr(llm, "temperature", 0.0)
    kept, rejected, rounds = [], [], 0
    report = report_text(original_report)
    for rounds in range(1, (VALIDATE_ROUNDS if validate else 2) + 1):
        if hasattr(llm, "temperature") and rounds > 1:
            llm.temperature = 0.7
        answer = llm.chat(messages, max_tokens=ANSWER_TOKENS, fmt=schema())["content"]
        try:
            tests = [t for t in json.loads(answer).get("tests", []) if isinstance(t, dict) and str(t.get("code", "")).strip()]
        except (ValueError, AttributeError):
            tests = []
        tests = [{"name": str(t.get("name", f"t{i}"))[:60], "kind": t.get("kind", "report"), "code": t["code"]}
                 for i, t in enumerate(tests[:MAX_TESTS])]
        if strict:   # every assert reports its values when it fails: the symptom check and the fixer read them
            from autose.repro.strict import with_values
            tests = [t | {"code": with_values(t["code"])} for t in tests]
        run = check.report_run(repo, snapshot, [t["code"] for t in tests]) if tests else {"statements": []}
        k, r = gate(run, tests)
        if strict:
            k, off = strict_filter(k, report, observed)
            r += off
        if validate:
            k, unrelated = relevance(repo, snapshot, k, agent, index, report)
            r += unrelated
            from autose.patch.loop import fingerprint
            seen = {x["fingerprint"] for x in kept}
            fresh = []
            for t in k:
                fp = fingerprint(t["code"])
                if fp in seen:
                    r.append(t | {"why": "duplicate of a test already kept"})
                else:
                    seen.add(fp)
                    fresh.append(t | {"fingerprint": fp, "round": rounds})
            k = fresh
        kept += k
        rejected += r
        log(f"  round {rounds}: {len(tests)} written, {len(k)} kept, "
            f"rejected: {[x['why'][:40] for x in r][:4]}")
        if validate:
            if len(kept) >= MIN_KEPT or (not tests and rounds > 1):
                break
        elif kept or not tests and rounds > 1:
            break
        why = "\n".join(f"- {x['name']}: {x['why']}" for x in r[:5]) or "- the answer had no tests"
        if validate and kept:
            have = "These tests were kept (do not repeat them):\n" + "\n".join(f"- {x['name']}" for x in kept) + "\n"
            follow = (STRICT_REPLACE if strict else REPLACE).format(why=why, kept=have, n=max(2, n_tests - len(kept)))
        elif strict:
            follow = STRICT_REPLACE.format(why=why, kept="", n=n_tests)
        else:
            follow = RETRY.format(why=why, n=n_tests)
        messages = messages + [{"role": "assistant", "content": answer}, {"role": "user", "content": follow}]
    if hasattr(llm, "temperature"):
        llm.temperature = temperature
    extra = {}
    if validate:
        import collections
        extra = {"validated": True, "strict": strict,
                 "rejected_by_reason": dict(collections.Counter(_reason(x["why"]) for x in rejected))}
    return {"status": "ok" if kept else "none_kept", "kept": kept, "rejected": rejected, "rounds": rounds, **extra,
            "usage": dict(getattr(llm, "usage", {})), "seconds": round(time.time() - t0, 1)}
