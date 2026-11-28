"""ADR 0014: the fixing step's expectations as enforced rules, with scripted models on a toy repository.
Validated, frozen reproduction tests; a stated root cause before editing; proportionate edits; no
submit before a confirmed fix; the best attempt kept when the turns run out."""
import json
import sys
from dataclasses import replace
from textwrap import dedent

import pytest

from autose.patch import check
from autose.patch.loop import fingerprint, patch_instance, prepare
from autose.patch.profiles import PROFILES
from autose.repo_index import build_index
from autose.repro import reproduce
from autose.trace import runner

FILES = {
    "pkg/__init__.py": "",
    "pkg/calc.py": dedent("""\
        def total(xs):
            s = 0
            for x in xs:
                s += x
            n = len(xs)
            if n == 0:
                return 0
            avg = s / n
            return s - 1
        """),
    "pkg/shape.py": dedent("""\
        class Shape:
            def __init__(self, w, h):
                self.w, self.h = w, h

            def area(self):
                return self.w + self.h
        """),
}
REPORT = {"Description": "total([1, 2, 3]) returns 5", "StepsToReproduce": ["Run `total([1, 2, 3])`"],
          "ExpectedBehavior": "6", "ObservedBehavior": "5"}
AGENT = {"status": "ok", "bug_report": {"RootCause": "1. total is one short"},
         "problem_location": {"entities": ["pkg/calc.py:total"]}}
TRACE = {"code": ["from pkg.calc import total", "total([1, 2, 3])"]}
CAUSE = {"function": "total", "observed": "returns 5 for [1, 2, 3]", "expected": "6, the sum",
         "cause": "the last line returns s - 1, so the sum comes out one short"}


@pytest.fixture()
def repo(tmp_path, monkeypatch):
    for rel, text in FILES.items():
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    monkeypatch.setenv("AUTOSE_TRACE_PYTHON", sys.executable)
    monkeypatch.setitem(runner.REPOS, "toy/toy", {"env": "none", "preamble": [], "baseline": []})
    return tmp_path


class Scripted:
    def __init__(self, replies):
        self.replies, self.seen, self.tools = list(replies), [], []
        self.usage = {"calls": 0}
        self.temperature = 0.0

    def chat(self, messages, max_tokens=None, fmt=None, tools=None, **_):
        self.seen.append([dict(m) for m in messages])
        self.tools.append(tools)
        self.usage["calls"] += 1
        r = self.replies.pop(0)
        return r if isinstance(r, dict) else {"content": r, "tool_calls": []}


def _call(name, **args):
    return {"content": "", "tool_calls": [{"name": name, "arguments": args}]}


def _prof(**kw):
    return replace(PROFILES["slm8"], num_gpu=None, enforce=True, **kw)


def _tool_out(llm):
    return [m["content"] for m in llm.seen[-1] if m["role"] == "tool"]


def test_confirmed_needs_every_bug_line_to_pass_where_good_enough_needs_one():
    before = {"statements": [{"i": 0, "ok": False, "error": "ValueError: bad", "frames": [["pkg/a.py", 3]]},
                             {"i": 1, "ok": False, "error": "KeyError: 'x'", "frames": [["pkg/a.py", 5]]}]}
    after = {"statements": [{"i": 0, "ok": True, "error": "", "value": "1"},
                            {"i": 1, "ok": False, "error": "TypeError: other", "frames": [["pkg/a.py", 6]]}]}
    c = check.compare(before, after)
    assert check.good_enough(c) and not check.confirmed(c)        # line 1 now fails differently
    assert (c["bug_rows"], c["bug_rows_fixed"]) == (2, 1)
    whole = check.compare(before, {"statements": [{"i": 0, "ok": True, "error": "", "value": "1"},
                                                  {"i": 1, "ok": True, "error": "", "value": "2"}]})
    assert check.confirmed(whole) and check.strict_score(whole) > check.strict_score(c)


def test_no_edit_before_a_cause_and_no_submit_before_a_confirmed_fix(repo):
    llm = Scripted([
        _call("replace", function="total", old="return s - 1", new="return s"),      # no cause yet: refused
        _call("state_cause", **CAUSE),
        _call("replace", function="total", old="return s - 1", new="return s - 2"),  # wrong fix
        _call("submit"),                                                             # not confirmed: refused
        _call("replace", function="total", old="return s - 2", new="return s"),
        _call("run_check"),
        "should not be asked",
    ])
    res = patch_instance("toy/toy", REPORT, AGENT, build_index(repo, "x"), repo, llm, TRACE, log=lambda m: None,
                         profile=_prof())
    e = res["enforcement"]
    assert e["edits_refused_no_cause"] == 1 and e["submits_refused"] == 1 and e["causes"][0]["function"] == "total"
    assert res["confirmed"] and res["best"] == 1 and e["confirmed_at_check"] == 1 and not e["budget_exhausted"]
    assert res["evidence_lines"] == 1 and "+    return s\n" in res["diff"]
    out = _tool_out(llm)
    assert out[0].startswith("Error: nothing was changed. Call state_cause first")
    assert "Not submitted: the fix is not confirmed yet (0 of 1 bug lines now pass)" in out[3]
    names = [t["function"]["name"] for t in llm.tools[0]]
    assert "state_cause" in names and "justification" in llm.tools[0][2]["function"]["parameters"]["properties"]


def test_a_disproportionate_rewrite_needs_a_justification(repo):
    rewrite = "def total(xs):\n    if not xs:\n        return 0\n    return sum(xs)\n"
    llm = Scripted([
        _call("state_cause", **CAUSE),
        _call("write_function", function="total", code=rewrite),                    # most of it: refused
        _call("write_function", function="total", code=rewrite,
              justification="the loop and the unused average are dead weight around the wrong subtraction"),
        _call("run_check"),
    ])
    res = patch_instance("toy/toy", REPORT, AGENT, build_index(repo, "x"), repo, llm, TRACE, log=lambda m: None,
                         profile=_prof())
    e = res["enforcement"]
    assert e["large_edits_refused"] == 1 and e["large_edits_justified"][0]["function"] == "total"
    assert "changes 7 of the 9 lines of total" in _tool_out(llm)[1]
    assert res["confirmed"]


def test_the_best_attempt_is_kept_when_the_turns_run_out(repo):
    llm = Scripted([
        _call("state_cause", **CAUSE),
        _call("replace", function="total", old="return s - 1", new="return s - 2"),  # wrong, but nothing breaks
        _call("run_check"),
        _call("replace", function="total", old="return s - 2", new="return s / 0"),  # worse: now it raises
        _call("run_check"),
    ])
    res = patch_instance("toy/toy", REPORT, AGENT, build_index(repo, "x"), repo, llm, TRACE, log=lambda m: None,
                         profile=_prof(tool_steps=5))
    assert len(res["attempts"]) == 2 and res["attempts"][1]["check"]["broke"] == 1
    assert res["best"] == 0 and "+    return s - 2" in res["diff"] and not res["confirmed"]
    assert res["enforcement"]["budget_exhausted"]


def test_without_enforce_the_tool_mode_is_unchanged(repo):
    llm = Scripted([_call("replace", function="total", old="return s - 1", new="return s - 2"),
                    _call("submit")])
    res = patch_instance("toy/toy", REPORT, AGENT, build_index(repo, "x"), repo, llm, TRACE, log=lambda m: None,
                         profile=replace(PROFILES["slm8"], num_gpu=None))
    assert "enforcement" not in res and len(res["attempts"]) == 1 and llm.usage["calls"] == 2
    assert "state_cause" not in [t["function"]["name"] for t in llm.tools[0]]


SHAPE_REPORT = {"Description": "Shape(2, 3).area() returns 5", "StepsToReproduce": ["Run `Shape(2, 3).area()`"],
                "ExpectedBehavior": "6", "ObservedBehavior": "5"}
SHAPE_AGENT = {"status": "ok", "problem_location": {"entities": ["pkg/shape.py:Shape.area"]},
               "bug_report": {"RootCause": "1. Shape.area adds the sides"}}
SHAPE_TRACE = {"code": ["from pkg.shape import Shape", "Shape(2, 3).area()"]}


def _tests(*pairs):
    return json.dumps({"tests": [{"name": n, "kind": "report", "code": c} for n, c in pairs]})


def test_validation_rejects_a_test_that_never_runs_the_located_code_and_asks_for_a_replacement(repo):
    related = "from pkg.shape import Shape\nassert Shape(2, 3).area() == 6"
    llm = Scripted([
        _tests(("report_case", related),
               ("unrelated", "from pkg.shape import Shape\nassert Shape(2, 3).w == 3")),   # fails, area never runs
        _tests(("again", related), ("other_sides", "from pkg.shape import Shape\nassert Shape(4, 5).area() == 20")),
    ])
    res = reproduce("toy/toy", SHAPE_REPORT, SHAPE_AGENT, build_index(repo, "x"), repo, llm, SHAPE_TRACE,
                    log=lambda m: None, validate=True)
    assert [t["name"] for t in res["kept"]] == ["report_case", "other_sides"] and res["rounds"] == 2
    assert res["rejected_by_reason"] == {"fails without running": 1, "duplicate": 1}
    assert all(t["fingerprint"] == fingerprint(t["code"]) for t in res["kept"])
    assert "do not repeat them" in llm.seen[1][-1]["content"] and "- report_case" in llm.seen[1][-1]["content"]


def test_without_validate_the_unrelated_test_is_kept_as_before(repo):
    llm = Scripted([_tests(("report_case", "from pkg.shape import Shape\nassert Shape(2, 3).area() == 6"),
                           ("unrelated", "from pkg.shape import Shape\nassert Shape(2, 3).w == 3"))])
    res = reproduce("toy/toy", SHAPE_REPORT, SHAPE_AGENT, build_index(repo, "x"), repo, llm, SHAPE_TRACE,
                    log=lambda m: None)
    assert len(res["kept"]) == 2 and res["rounds"] == 1 and "validated" not in res


def test_a_test_changed_after_validation_does_not_reach_the_fixing_step(repo):
    good = "from pkg.shape import Shape\nassert Shape(2, 3).area() == 6"
    repro = {"kept": [{"code": good, "fingerprint": fingerprint(good)},
                      {"code": "assert True", "fingerprint": fingerprint("assert Shape(4, 5).area() == 20")}]}
    job = prepare("toy/toy", SHAPE_REPORT, SHAPE_AGENT, build_index(repo, "x"), repo, _prof(), SHAPE_TRACE,
                  lambda m: None, repro)
    assert job.repro_tests == 1 and job.stmts[-1] == good and job.frozen == [fingerprint(good)]
