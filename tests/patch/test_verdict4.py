"""The fixer with the four-state verdict (profile.verdict4): only bug lines that can judge a fix count, the
feedback says confirmed / partly fixed / cannot tell / not fixed, and a bug the check cannot judge may be submitted."""
from dataclasses import replace

from autose.patch.loop import patch_instance
from autose.patch.profiles import PROFILES
from autose.repo_index import build_index

from tests.patch.test_enforce import AGENT, CAUSE, Scripted, _call, repo  # noqa: F401

# total([1, 2, 3]) shows 5 (expected 6); Shape(2, 3).area() also shows 5 but runs none of the located code
REPORT = {"Description": "total([1, 2, 3]) returns 5", "ExpectedBehavior": "6", "ObservedBehavior": "5"}
TRACE = {"code": ["from pkg.calc import total", "total([1, 2, 3])", "from pkg.shape import Shape", "Shape(2, 3).area()"]}


def _prof(**kw):
    return replace(PROFILES["slm8"], **({"num_gpu": None, "enforce": True, "repro": False, "verdict4": True} | kw))


def _out(res):
    """Every tool result, in order, from the trajectory record."""
    return [c["result"] for t in res["trajectory"]["turns"] for c in t["calls"]]


def test_a_line_that_never_runs_the_located_code_no_longer_blocks_a_correct_fix(repo):
    llm = Scripted([_call("state_cause", **CAUSE),
                    _call("replace", function="total", old="return s - 1", new="return s"),
                    _call("run_check"), "should not be asked"])
    res = patch_instance("toy/toy", REPORT, AGENT, build_index(repo, "x"), repo, llm, TRACE, log=lambda m: None,
                         profile=_prof())
    assert res["verdict"] == "confirmed" and res["enforcement"]["confirmed_at_check"] == 0
    assert not res["confirmed"]          # the old all-or-nothing rule would still say no (the Shape line)
    out = _out(res)[-1]
    assert out.startswith("FIXED") and "never runs the code you may edit" in out


def test_when_no_line_can_judge_the_fix_the_check_says_so_and_a_submit_is_accepted(repo):
    shape_only = {"status": "ok", "bug_report": {"RootCause": "1. area adds instead of multiplying"},
                  "problem_location": {"entities": ["pkg/shape.py:Shape.area"]}}
    report = {"Description": "total([1, 2, 3]) returns 5", "ExpectedBehavior": "6", "ObservedBehavior": "5"}
    trace = {"code": ["from pkg.calc import total", "total([1, 2, 3])"]}       # never runs Shape.area
    cause = {"function": "area", "observed": "w + h", "expected": "w * h", "cause": "area returns w + h, not w * h"}
    llm = Scripted([_call("state_cause", **cause),
                    _call("replace", function="area", old="return self.w + self.h", new="return self.w * self.h"),
                    _call("run_check"), _call("submit"), "should not be asked"])
    res = patch_instance("toy/toy", report, shape_only, build_index(repo, "x"), repo, llm, trace, log=lambda m: None,
                         profile=_prof())
    assert res["enforcement"]["submits_refused"] == 0 and res["verdict"] == "inconclusive"
    assert _out(res)[2].startswith("CANNOT TELL") and _out(res)[3].endswith("Submitted.")


def test_a_half_fix_is_told_it_is_close_and_a_wrong_one_to_try_something_else(repo):
    report = {"Description": "total is one short", "ExpectedBehavior": "total([1, 2, 3]) is 6 and total([10, 10]) is 20",
              "ObservedBehavior": "5 and 19"}
    trace = {"code": ["from pkg.calc import total", "total([1, 2, 3])", "total([10, 10])"]}
    llm = Scripted([_call("state_cause", **CAUSE),
                    _call("replace", function="total", old="return s - 1", new="return s if n > 2 else s - 1"),
                    _call("run_check"),
                    _call("replace", function="total", old="return s if n > 2 else s - 1", new="return s - 2"),
                    _call("run_check"),
                    _call("replace", function="total", old="return s - 2", new="return s"),
                    _call("run_check"), "should not be asked"])
    res = patch_instance("toy/toy", report, AGENT, build_index(repo, "x"), repo, llm, trace, log=lambda m: None,
                         profile=_prof())
    out = _out(res)
    assert out[2].startswith("PARTLY FIXED: 1 of the 2 lines")
    assert out[4].startswith("NOT FIXED")
    assert out[6].startswith("FIXED") and res["verdict"] == "confirmed" and res["best"] == 2


def test_without_verdict4_the_fixer_is_unchanged(repo):
    llm = Scripted([_call("state_cause", **CAUSE),
                    _call("replace", function="total", old="return s - 1", new="return s"),
                    _call("run_check"), _call("submit"), "x", "x", "x", "x", "x", "x", "x", "x", "x", "x", "x", "x"])
    res = patch_instance("toy/toy", REPORT, AGENT, build_index(repo, "x"), repo, llm, TRACE, log=lambda m: None,
                         profile=_prof(verdict4=False))
    assert "verdict" not in res and not res["confirmed"]       # the Shape line blocks the old rule
    assert res["enforcement"]["submits_refused"] >= 1
