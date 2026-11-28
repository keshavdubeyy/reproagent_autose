"""Is the fixer's own check a trustworthy judge? Put each bug's gold patch through it.

Evaluator-only: the gold patch and the official test_patch come from the private SWE-bench harness records,
which the patcher and the reproduction stage never see.

For each bug, the gold patch is applied in memory and checked exactly as Layer 4 checks a candidate:
loop.prepare() builds the same Job (the report's lines, the reproduction stage's kept tests, the edited
modules' existing tests), then Job.check() and check.confirmed(). The gold patch is one correct fix, not the
only one, so a pass is evidence the check can recognise a fix and a failure shows it rejects at least one.
Every bug line the gold patch leaves failing gets a reason:
  environment        it fails with an environment or sandbox error (a missing file or module, an option a
                     newer dependency removed) before the bug's code decides anything
  unaffected         it fails exactly as on the buggy code: the line or test checks something the fix does
                     not change (a reproduction test: the test is wrong or off-target; a report line: the
                     example does not reach the fix, or is incomplete)
  assert_fails       a bare `assert` still fails: the message is the same whatever the values were, so it
                     cannot tell whether the fix changed anything (an expectation the fix does not meet)
  still_wrong        its result changes, but the check still calls it wrong (an expectation the fix does
                     not meet, or the report's expected/observed text matching is too strict)
and, for the whole bug:
  regression_official  an existing test "regresses", and the official test_patch updates that test (the fix
                       is meant to change it); regression: one it does not update
  breaks_working       a report line that worked on the buggy code now fails
  no_bug_lines         nothing shows the bug on the original code, so nothing can be confirmed

  python -m autose.evaluation.check_eval [--ids ...] [--repro-from runs/<run>/out] [--label gold_v2]
Reads public/bug_reports.json, public/code/<id>, workspaces/<id>/{agent_report,repository_index,trace}.json and
<repro-from>/<id>/repro.json (default workspaces); writes results/check_eval.json "runs" (no patch text).

Second experiment, --mode agreement: does the check's verdict on the fixer's REAL patches agree with the
official hidden-test verdict (results/layer4_eval.json, read only)? For every graded patch of the given labels:
  check verdict    what the run itself accepted: check.confirmed when it ran with enforce, else verified
                   (check.good_enough), as recorded in its patch_report.json
  official         resolved by the hidden tests (layer4_eval)
  outcome          tp (both say fixed), fp (check says fixed, officially not), fn, tn
A patch counts only when its provenance holds: its grading record runs/layer4/<label>/<id>/report.json
exists and the patch file has not changed since it was graded. Everything else is listed as skipped with the
reason (no patch report, empty patch, no official verdict, grading record missing, patch changed after
grading); nothing is silently counted as a failure.

  python -m autose.evaluation.check_eval --mode agreement [--labels l4_qwen3_14b l4_qwen3_14b_v2]
writes results/check_eval.json "agreement" (patch hashes and verdicts, no patch text).
"""
from __future__ import annotations

import argparse
import collections
import json
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import replace
from pathlib import Path

from autose.patch import check
from autose.patch.loop import prepare
from autose.patch.profiles import PROFILES

PUBLIC = Path("benchmarks/swe_bench_lite/public")
HARNESS = Path("benchmarks/swe_bench_lite/private/swebench_harness.json")
WORKSPACES = Path("workspaces")
OUT = Path("results/check_eval.json")
ENV_ERRORS = ("OptionError", "FileNotFoundError", "ModuleNotFoundError", "ImportError", "PermissionError")


def patched_files(snapshot: Path, diff: str) -> dict[str, str]:
    """{file: patched text} for the files a unified diff changes, applied to copies of the snapshot's files."""
    files = sorted({l[6:].strip() for l in diff.splitlines() if l.startswith("+++ b/")})
    with tempfile.TemporaryDirectory() as tmp:
        for f in files:
            if (snapshot / f).exists():
                (Path(tmp) / f).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(snapshot / f, Path(tmp) / f)
        p = subprocess.run(["patch", "-p1", "--no-backup-if-mismatch", "--batch", "-s"], input=diff, text=True,
                           cwd=tmp, capture_output=True)
        if p.returncode:
            raise ValueError("the patch does not apply: " + (p.stdout + p.stderr)[-300:])
        return {f: (Path(tmp) / f).read_text(encoding="utf-8") for f in files if (Path(tmp) / f).exists()}


def line_reason(before: str, after: str) -> str:
    if after.startswith(ENV_ERRORS):
        return "environment"
    if after == before:
        # a bare `assert` fails with the same message whatever its values were: changed or not, we cannot tell
        return "assert_fails" if after.strip().rstrip(":") == "AssertionError" else "unaffected"
    return "still_wrong"


def judge(job, files: dict[str, str], test_patch: str = "") -> dict:
    """The check's verdict on one patch, with the reason for every bug line it leaves failing."""
    c = job.check(files)
    n_report = len(job.stmts) - job.repro_tests
    rows, reasons = [], collections.Counter()
    for r in c["rows"]:
        kind = "repro" if r["i"] >= n_report else "report"
        row = {"i": r["i"], "kind": kind, "was_bug": bool(r.get("was_bug")), "bug_gone": bool(r.get("bug_gone")),
               "before": str(r["before"])[:200], "after": str(r["after"])[:200]}
        if row["was_bug"] and not row["bug_gone"]:
            row["reason"] = line_reason(row["before"], row["after"])
            reasons[f"{kind}_{row['reason']}"] += 1
        rows.append(row)
    official = [t for t in c["regressions"] if t.split("::")[-1] in test_patch]
    if official:
        reasons["regression_official"] = len(official)
    if len(official) < len(c["regressions"]):
        reasons["regression"] = len(c["regressions"]) - len(official)
    if c["broke"]:
        reasons["breaks_working"] = c["broke"]
    if not c["bug_rows"]:
        reasons["no_bug_lines"] = 1
    return {"confirmed": check.confirmed(c), "good_enough": check.good_enough(c),
            "bug_rows": c["bug_rows"], "bug_rows_fixed": c["bug_rows_fixed"],
            "report_bug_rows": sum(r["was_bug"] and r["kind"] == "report" for r in rows),
            "repro_bug_rows": sum(r["was_bug"] and r["kind"] == "repro" for r in rows),
            "regressions": c["regressions"][:10], "tests_run": c["tests_run"],
            "reasons": dict(reasons), "rows": rows}


def summarise(results: dict, located: set) -> dict:
    ok = [i for i, r in results.items() if "error" not in r]
    conf = [i for i in ok if results[i]["confirmed"]]
    bugs_by_reason = collections.Counter(k for i in ok if not results[i]["confirmed"] for k in results[i]["reasons"])
    return {"instances": len(results), "checked": len(ok), "gold_confirmed": len(conf),
            "gold_confirmed_rate": round(len(conf) / len(ok), 4) if ok else 0,
            "located": sum(i in located for i in ok), "gold_confirmed_when_located": sum(i in located for i in conf),
            "gold_fixes_no_bug_line": sum(1 for i in ok if results[i]["bug_rows"] and not results[i]["bug_rows_fixed"]),
            "bugs_by_reason": dict(bugs_by_reason.most_common()), "confirmed_ids": sorted(conf)}


GRADING = Path("runs/layer4")      # layer4_eval's per-patch grading records


def patch_verdict(label: str, run: dict, iid: str, official: dict, grading: Path = GRADING) -> dict:
    """One graded patch: its hash, the check's verdict and the official one, or why it cannot be counted."""
    rec = {"label": label, "instance_id": iid}
    src = Path(run.get("patches") or "workspaces") / iid
    if official.get("empty"):
        return rec | {"skipped": "empty patch"}
    if official.get("resolved") is None:
        return rec | {"skipped": "no official verdict"}
    rp, diff = src / "patch_report.json", src / "patch.diff"
    if not rp.exists() or not diff.exists():
        return rec | {"skipped": "no patch report"}
    graded = grading / label / iid / "report.json"
    if not graded.exists():
        return rec | {"skipped": "grading record missing (provenance cannot be checked)"}
    if diff.stat().st_mtime > graded.stat().st_mtime:
        return rec | {"skipped": "patch changed after it was graded"}
    rep = json.loads(rp.read_text(encoding="utf-8"))
    rule = "confirmed" if rep.get("enforcement") is not None else "verified"
    says = rep.get(rule)
    if says is None:
        return rec | {"skipped": f"patch report has no '{rule}' verdict"}
    import hashlib
    ok = bool(official["resolved"])
    return rec | {"patch_sha1": hashlib.sha1(diff.read_bytes()).hexdigest()[:16], "check_rule": rule,
                  "check_says_fixed": bool(says), "officially_resolved": ok,
                  "outcome": ("tp" if ok else "fp") if says else ("fn" if ok else "tn")}


def agreement_summary(records: list[dict]) -> dict:
    used = [r for r in records if "outcome" in r]
    n = collections.Counter(r["outcome"] for r in used)
    tp, fp, fn, tn = (n[k] for k in ("tp", "fp", "fn", "tn"))
    div = lambda a, b: round(a / b, 4) if b else None
    ids = lambda k: sorted({r["instance_id"] for r in used if r["outcome"] == k})
    return {"patches": len(used), "bugs": len({r["instance_id"] for r in used}), "tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "precision": div(tp, tp + fp), "recall": div(tp, tp + fn), "specificity": div(tn, tn + fp),
            "accuracy": div(tp + tn, len(used)), "fp_ids": ids("fp"), "fn_ids": ids("fn"),
            "check_rules": dict(collections.Counter(r["check_rule"] for r in used)),
            "skipped": dict(collections.Counter(r["skipped"] for r in records if "skipped" in r))}


def agreement_main(labels: list[str] | None) -> int:
    runs = json.loads(Path("results/layer4_eval.json").read_text(encoding="utf-8"))["runs"]
    records = [patch_verdict(label, runs[label], iid, r)
               for label in (labels or list(runs)) for iid, r in sorted(runs[label]["instances"].items())]
    by_label = {label: agreement_summary([r for r in records if r["label"] == label]) for label in (labels or list(runs))}
    result = {"source": "results/layer4_eval.json", "labels": by_label, "pooled": agreement_summary(records),
              "records": records}
    allruns = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {"runs": {}}
    allruns["agreement"] = result
    OUT.write_text(json.dumps(allruns, indent=1), encoding="utf-8")
    print(json.dumps({"labels": by_label, "pooled": result["pooled"]}, indent=1))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mode", choices=["gold", "agreement"], default="gold")
    ap.add_argument("--labels", nargs="*", help="agreement mode: layer4_eval labels (default: all)")
    ap.add_argument("--ids", nargs="*")
    ap.add_argument("--repro-from", help="directory of <id>/repro.json (default: workspaces)")
    ap.add_argument("--label", default="gold")
    ap.add_argument("--profile", default="slm14", choices=list(PROFILES))
    a = ap.parse_args()
    if a.mode == "agreement":
        return agreement_main(a.labels)
    bugs = {b["instance_id"]: b for b in json.loads((PUBLIC / "bug_reports.json").read_text(encoding="utf-8"))}
    harness = {r["instance_id"]: r for r in json.loads(HARNESS.read_text(encoding="utf-8"))}
    ids = a.ids or sorted(i for i in bugs if (WORKSPACES / i / "agent_report.json").exists())
    prof = replace(PROFILES[a.profile], enforce=True)
    l3 = {r["instance_id"]: r for r in json.loads(Path("results/layer3_eval.json").read_text(encoding="utf-8"))
          .get("instances", [])} if Path("results/layer3_eval.json").exists() else {}
    located = {i for i in ids if ((l3.get(i, {}).get("strict") or {}).get("agent") or {}).get("entity_hit")}
    allruns = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {"runs": {}}
    results: dict = {}
    load = lambda p: json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
    for iid in ids:
        t = time.time()
        ws = WORKSPACES / iid
        repro = load(Path(a.repro_from) / iid / "repro.json") if a.repro_from else load(ws / "repro.json")
        snapshot = PUBLIC / "code" / iid
        try:
            job = prepare(bugs[iid]["repo"], bugs[iid]["bug_report"], load(ws / "agent_report.json"),
                          load(ws / "repository_index.json"), snapshot, prof, load(ws / "trace.json"),
                          lambda m: None, repro)
            if job is None:
                raise ValueError("Layer 3 located no code")
            r = judge(job, patched_files(snapshot, harness[iid]["patch"]), harness[iid].get("test_patch", ""))
        except (ValueError, OSError, KeyError) as e:
            results[iid] = {"error": f"{type(e).__name__}: {e}"}
            print(f"{iid}: {results[iid]['error']}", flush=True)
            continue
        r["seconds"] = round(time.time() - t, 1)
        results[iid] = r
        print(f"{iid}: confirmed={r['confirmed']} bug lines {r['bug_rows_fixed']}/{r['bug_rows']} "
              f"{r['reasons'] or ''}", flush=True)
    summary = summarise(results, located)
    allruns["runs"][a.label] = {"repro_from": a.repro_from or str(WORKSPACES), "profile": a.profile,
                                "summary": summary, "instances": results}
    OUT.write_text(json.dumps(allruns, indent=1), encoding="utf-8")
    print(json.dumps(summary, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
