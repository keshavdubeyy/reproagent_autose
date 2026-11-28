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


def _graded(tmp_path, iid, report, graded_first=False):
    """A run directory with one patch, and its grading record (written after the patch unless graded_first)."""
    import json
    import os
    src, grading = tmp_path / "run", tmp_path / "grading"
    (src / iid).mkdir(parents=True, exist_ok=True)
    (grading / "lab" / iid).mkdir(parents=True, exist_ok=True)
    (src / iid / "patch_report.json").write_text(json.dumps(report))
    (src / iid / "patch.diff").write_text("--- a/x\n+++ b/x\n")
    (grading / "lab" / iid / "report.json").write_text("{}")
    p, g = src / iid / "patch.diff", grading / "lab" / iid / "report.json"
    first, second = (g, p) if graded_first else (p, g)
    os.utime(first, (1_000_000, 1_000_000))
    os.utime(second, (2_000_000, 2_000_000))
    return {"patches": str(src)}, grading


def test_agreement_uses_the_runs_own_acceptance_rule_and_names_each_outcome(tmp_path):
    enforced = {"enforcement": {}, "confirmed": True, "verified": False}
    run, grading = _graded(tmp_path, "a", enforced)
    r = check_eval.patch_verdict("lab", run, "a", {"resolved": False}, grading)
    assert r["check_rule"] == "confirmed" and r["outcome"] == "fp" and len(r["patch_sha1"]) == 16
    run, grading = _graded(tmp_path, "b", {"verified": False})
    r = check_eval.patch_verdict("lab", run, "b", {"resolved": True}, grading)
    assert r["check_rule"] == "verified" and r["outcome"] == "fn"
    s = check_eval.agreement_summary([
        {"instance_id": "a", "outcome": "tp", "check_rule": "verified"},
        {"instance_id": "b", "outcome": "fp", "check_rule": "verified"},
        {"instance_id": "c", "outcome": "fn", "check_rule": "confirmed"},
        {"instance_id": "d", "outcome": "tn", "check_rule": "verified"},
        {"instance_id": "e", "skipped": "no patch report"}])
    assert (s["patches"], s["precision"], s["recall"], s["specificity"], s["accuracy"]) == (4, 0.5, 0.5, 0.5, 0.5)
    assert s["fp_ids"] == ["b"] and s["fn_ids"] == ["c"] and s["skipped"] == {"no patch report": 1}


def test_agreement_never_counts_a_patch_it_cannot_trace_to_its_grade(tmp_path):
    run, grading = _graded(tmp_path, "a", {"verified": True}, graded_first=True)
    assert check_eval.patch_verdict("lab", run, "a", {"resolved": True}, grading)["skipped"] == \
        "patch changed after it was graded"
    assert "grading record missing" in check_eval.patch_verdict("other", run, "a", {"resolved": True}, grading)["skipped"]
    assert check_eval.patch_verdict("lab", run, "a", {"empty": True}, grading)["skipped"] == "empty patch"
    assert check_eval.patch_verdict("lab", run, "a", {"resolved": None}, grading)["skipped"] == "no official verdict"
    assert check_eval.patch_verdict("lab", run, "zz", {"resolved": True}, grading)["skipped"] == "no patch report"


def test_a_patch_that_does_not_apply_is_an_error(repo):
    import pytest
    with pytest.raises(ValueError):
        check_eval.patched_files(repo, FIX.replace("return s - 1", "return s - 7"))
