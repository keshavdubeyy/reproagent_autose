"""check_eval: a reference patch through the fixer's own check, with a reason for every bug line it leaves failing."""
from dataclasses import replace

from autose.evaluation import check_eval
from autose.patch.loop import fingerprint, prepare
from autose.patch.profiles import PROFILES
from autose.repo_index import build_index

from tests.patch.test_enforce import AGENT, REPORT, TRACE, repo  # noqa: F401

FIX = """--- a/pkg/calc.py
+++ b/pkg/calc.py
@@ -6,4 +6,4 @@ def total(xs):
     if n == 0:
         return 0
     avg = s / n
-    return s - 1
+    return s
"""
WRONG = FIX.replace("+    return s\n", "+    return s - 2\n")
# a "validated" test that fails on the buggy code but checks something the fix does not change
OFF_TARGET = "from pkg.shape import Shape\nassert Shape(2, 3).area() == 6, Shape(2, 3).area()"
ON_TARGET = "from pkg.calc import total\nassert total([2, 2]) == 4"


def _job(repo, kept=()):
    rp = {"kept": [{"name": f"t{i}", "code": c, "fingerprint": fingerprint(c)} for i, c in enumerate(kept)]}
    return prepare("toy/toy", REPORT, AGENT, build_index(repo, "x"), repo, replace(PROFILES["slm8"], num_gpu=None,
                   enforce=True), TRACE, lambda m: None, rp)


def test_the_correct_fix_is_confirmed(repo):
    r = check_eval.judge(_job(repo, [ON_TARGET]), check_eval.patched_files(repo, FIX))
    assert r["confirmed"] and r["bug_rows"] == 2 and r["bug_rows_fixed"] == 2 and r["reasons"] == {}


def test_a_wrong_fix_is_still_wrong(repo):
    r = check_eval.judge(_job(repo, [ON_TARGET]), check_eval.patched_files(repo, WRONG))
    assert not r["confirmed"] and r["bug_rows_fixed"] == 0
    # the report line's value changed (5 -> 4), the bare assert cannot say whether it did
    assert r["reasons"] == {"report_still_wrong": 1, "repro_assert_fails": 1}


def test_an_off_target_test_makes_the_correct_fix_fail_and_is_named(repo):
    r = check_eval.judge(_job(repo, [ON_TARGET, OFF_TARGET]), check_eval.patched_files(repo, FIX))
    assert not r["confirmed"] and r["bug_rows_fixed"] == 2 and r["bug_rows"] == 3
    assert r["reasons"] == {"repro_unaffected": 1}
    bad = [x for x in r["rows"] if x.get("reason")]
    assert bad[0]["kind"] == "repro" and bad[0]["before"] == bad[0]["after"]


def test_a_regression_in_a_test_the_official_fix_updates_is_told_apart():
    job = type("J", (), {"stmts": [], "repro_tests": 0, "check": lambda self, f: {
        "rows": [], "regressions": ["t.py::test_old", "t.py::test_other"], "broke": 0, "bug_rows": 0,
        "bug_rows_fixed": 0, "tests_run": 2, "wrong": [], "fixed": 0, "expected": 0, "observed_gone": 0,
        "same_error": 0, "still_observed": 0, "changed": 0}})()
    r = check_eval.judge(job, {}, test_patch="-def test_old():\n+def test_old():\n")
    assert r["reasons"] == {"regression_official": 1, "regression": 1, "no_bug_lines": 1}


def test_a_patch_that_does_not_apply_is_an_error(repo):
    import pytest
    with pytest.raises(ValueError):
        check_eval.patched_files(repo, FIX.replace("return s - 1", "return s - 7"))
