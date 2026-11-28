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
writes results/check_eval.json "agreement" (patch hashes and verdicts, no patch text). Grades recorded since
layer4_eval stores each patch's hash are tied to their patch by that hash; older ones by the timestamps above.
Besides the per-patch counts, a bug-weighted matrix (each bug weighs 1, split over its patches).

Third experiment, --mode discriminate: does the check reject patches the hidden tests show to be wrong? For each
bug, every distinct patch the fixer checked in the given runs (attempts and final patches), the gold patch as
a control and, for a gold patch of several hunks, the gold patch minus each hunk (deliberately incomplete),
are each judged by the current check and graded by the hidden tests in the bug's SWE-bench Docker image.
"Known wrong" means the hidden tests say so, never the way the patch was made.

  sg docker -c "python -m autose.evaluation.check_eval --mode discriminate --ids ... --sources runs/a/out ...
               --repro-from runs/<run>/out --label <name>"
writes results/check_eval.json "discrimination" and the grading logs under runs/check_eval/<label>/.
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
ENV_ERRORS = check.ENV_ERRORS
# the repaired check's rules, measured one at a time and together (check.verdict); "none" is the four-state
# verdict with no line excluded, so the verdict's own effect shows apart from the exclusions
RULE_SETS = {"none": (), "environment": ("environment",), "unreached": ("unreached",),
             "both": ("environment", "unreached")}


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
    excl = job.exclusions() if hasattr(job, "exclusions") else {}
    verdicts = {name: check.verdict(c, {i: r for i, r in excl.items() if r in rules}) for name, rules in RULE_SETS.items()}
    return {"confirmed": bool(check.confirmed(c)), "good_enough": bool(check.good_enough(c)),
            "verdicts": verdicts, "exclusions": {str(i): r for i, r in excl.items()},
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
    import hashlib
    sha = hashlib.sha1(diff.read_bytes()).hexdigest()
    if official.get("patch_sha1"):          # graded since layer4_eval records the patch's hash
        if official["patch_sha1"] != sha:
            return rec | {"skipped": "patch differs from the one graded (hash)"}
        provenance = "hash"
    else:                                   # older grades: the grading record must be newer than the patch
        graded = grading / label / iid / "report.json"
        if not graded.exists():
            return rec | {"skipped": "grading record missing (provenance cannot be checked)"}
        if diff.stat().st_mtime > graded.stat().st_mtime:
            return rec | {"skipped": "patch changed after it was graded"}
        provenance = "timestamp"
    rep = json.loads(rp.read_text(encoding="utf-8"))
    rule = "confirmed" if rep.get("enforcement") is not None else "verified"
    says = rep.get(rule)
    if says is None:
        return rec | {"skipped": f"patch report has no '{rule}' verdict"}
    ok = bool(official["resolved"])
    return rec | {"patch_sha1": sha[:16], "provenance": provenance, "check_rule": rule,
                  "check_says_fixed": bool(says), "officially_resolved": ok,
                  "outcome": ("tp" if ok else "fp") if says else ("fn" if ok else "tn")}


def agreement_summary(records: list[dict]) -> dict:
    used = [r for r in records if "outcome" in r]
    n = collections.Counter(r["outcome"] for r in used)
    tp, fp, fn, tn = (n[k] for k in ("tp", "fp", "fn", "tn"))
    div = lambda a, b: round(a / b, 4) if b else None
    ids = lambda k: sorted({r["instance_id"] for r in used if r["outcome"] == k})
    # bug-weighted: every bug weighs 1 in all, split evenly over its patches, so a bug seen in several runs
    # does not count several times
    per_bug = collections.Counter(r["instance_id"] for r in used)
    w = collections.Counter()
    for r in used:
        w[r["outcome"]] += 1 / per_bug[r["instance_id"]]
    wtp, wfp, wfn, wtn = (round(w[k], 2) for k in ("tp", "fp", "fn", "tn"))
    return {"patches": len(used), "bugs": len(per_bug), "tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "precision": div(tp, tp + fp), "recall": div(tp, tp + fn), "specificity": div(tn, tn + fp),
            "accuracy": div(tp + tn, len(used)),
            "bug_weighted": {"tp": wtp, "fp": wfp, "fn": wfn, "tn": wtn, "precision": div(w["tp"], w["tp"] + w["fp"]),
                             "recall": div(w["tp"], w["tp"] + w["fn"]), "specificity": div(w["tn"], w["tn"] + w["fp"])},
            "fp_ids": ids("fp"), "fn_ids": ids("fn"),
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


def split_hunks(diff: str) -> list[tuple[str, str]]:
    """[(file header, hunk)] of a unified diff, one entry per hunk."""
    out, header, hunk = [], "", None
    for line in diff.splitlines(keepends=True):
        if line.startswith("diff --git") or line.startswith("--- "):
            if hunk is not None:
                out.append((header, hunk))
                hunk = None
            header = line if line.startswith("diff --git") else header + line
        elif line.startswith("+++ "):
            header += line
        elif line.startswith("@@"):
            if hunk is not None:
                out.append((header, hunk))
            hunk = line
        elif hunk is not None:
            hunk += line
        else:
            header += line
    if hunk is not None:
        out.append((header, hunk))
    return out


def without_hunk(diff: str, k: int) -> str:
    """The diff with its k-th hunk left out (a deliberately incomplete fix)."""
    parts = [p for j, p in enumerate(split_hunks(diff)) if j != k]
    out, last = "", None
    for header, hunk in parts:
        if header != last:
            out += header
            last = header
        out += hunk
    return out


def candidates(iid: str, sources: list[Path], gold: str) -> list[dict]:
    """Distinct patches for one bug: every checked attempt and final patch the fixer wrote in the given runs,
    the gold patch (control), and the gold patch minus each of its hunks when it has more than one."""
    import hashlib
    out, seen = [], set()

    def add(kind, source, diff):
        if not diff.strip():
            return
        h = hashlib.sha1(diff.encode()).hexdigest()[:16]
        if h not in seen:
            seen.add(h)
            out.append({"kind": kind, "source": source, "patch_sha1": h, "diff": diff})
    add("gold", "harness", gold)
    hunks = split_hunks(gold)
    if len(hunks) > 1:
        for k in range(len(hunks)):
            add(f"gold_without_hunk_{k}", "harness", without_hunk(gold, k))
    for src in sources:
        p = src / iid / "patch_report.json"
        if p.exists():
            rep = json.loads(p.read_text(encoding="utf-8"))
            add("fixer_final", str(src), rep.get("diff", ""))
            for a in rep.get("attempts", []):
                add("fixer_attempt", str(src), a.get("diff", ""))
    return out


def discriminate_main(ids: list[str], sources: list[str], repro_from: str | None, label: str, profile: str) -> int:
    """Does the check reject patches the hidden tests show to be wrong, and accept those they show to be right?"""
    import docker
    from autose.evaluation.evaluator import evaluate, load_harness
    harness, client = load_harness(), docker.from_env(timeout=1800)
    bugs = {b["instance_id"]: b for b in json.loads((PUBLIC / "bug_reports.json").read_text(encoding="utf-8"))}
    prof = replace(PROFILES[profile], enforce=True)
    load = lambda p: json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
    allruns = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {"runs": {}}
    store = allruns.setdefault("discrimination", {}).setdefault(label, {"sources": sources, "repro_from": repro_from,
                                                                        "instances": {}})
    for iid in ids:
        ws, snapshot = WORKSPACES / iid, PUBLIC / "code" / iid
        repro = load(Path(repro_from) / iid / "repro.json") if repro_from else load(ws / "repro.json")
        job = prepare(bugs[iid]["repo"], bugs[iid]["bug_report"], load(ws / "agent_report.json"),
                      load(ws / "repository_index.json"), snapshot, prof, load(ws / "trace.json"), lambda m: None, repro)
        done = {c["patch_sha1"] for c in store["instances"].get(iid, [])}
        rows = list(store["instances"].get(iid, []))
        for c in candidates(iid, [Path(s) for s in sources], harness[iid]["patch"]):
            if c["patch_sha1"] in done:
                continue
            diff = c.pop("diff")
            try:
                verdict = judge(job, patched_files(snapshot, diff), harness[iid].get("test_patch", ""))
                c |= {"check_confirmed": verdict["confirmed"], "check_good_enough": verdict["good_enough"],
                      "bug_lines": f"{verdict['bug_rows_fixed']}/{verdict['bug_rows']}", "reasons": verdict["reasons"]}
            except ValueError as e:
                c |= {"check_error": str(e)[:200]}
            r = evaluate(harness[iid], diff, label, Path("runs/check_eval") / label / iid / c["patch_sha1"], client).to_dict()
            if (r.get("error") or "").startswith("crash"):
                print(f"{iid} {c['kind']}: NOT GRADED ({r['error'][:120]})", flush=True)
                continue
            c |= {"resolved": r["resolved"], "applied": r["patch_applied"], "f2p": f"{r['f2p_passed']}/{r['f2p_total']}",
                  "p2p": f"{r['p2p_passed']}/{r['p2p_total']}"}
            if "check_confirmed" in c:
                c["outcome"] = ("tp" if c["resolved"] else "fp") if c["check_confirmed"] else ("fn" if c["resolved"] else "tn")
            rows.append(c)
            store["instances"][iid] = rows
            OUT.write_text(json.dumps(allruns, indent=1), encoding="utf-8")
            print(f"{iid} {c['kind']:22} {c['patch_sha1']}: check={c.get('check_confirmed')} "
                  f"official={c['resolved']} (f2p {c['f2p']}, p2p {c['p2p']}) {c.get('outcome', c.get('check_error'))}",
                  flush=True)
    return 0


def matrix(rows: list[dict], accept) -> dict:
    """Confusion counts and rates of `accept(row)` against row['resolved'] (the official verdict)."""
    n = collections.Counter(("tp" if r["resolved"] else "fp") if accept(r) else ("fn" if r["resolved"] else "tn")
                            for r in rows)
    tp, fp, fn, tn = (n[k] for k in ("tp", "fp", "fn", "tn"))
    div = lambda a, b: round(a / b, 4) if b else None
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn, "precision": div(tp, tp + fp), "recall": div(tp, tp + fn),
            "specificity": div(tn, tn + fp)}


def rejudge_main(repro_map: dict[str, str], discrimination: str | None, name: str, profile: str,
                 discrimination_repro: str | None = None, only_c: bool = False) -> int:
    """Re-run the check on every patch of Experiment B (and C) and record the old verdict next to the repaired
    one (check.verdict under each RULE_SETS), against the official verdict already stored. No Docker."""
    bugs = {b["instance_id"]: b for b in json.loads((PUBLIC / "bug_reports.json").read_text(encoding="utf-8"))}
    harness = {r["instance_id"]: r for r in json.loads(HARNESS.read_text(encoding="utf-8"))}
    runs = json.loads(Path("results/layer4_eval.json").read_text(encoding="utf-8"))["runs"]
    allruns = json.loads(OUT.read_text(encoding="utf-8"))
    prof = replace(PROFILES[profile], enforce=True)
    load = lambda p: json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
    jobs: dict = {}

    def job_for(iid, repro_dir):
        key = (iid, repro_dir)
        if key not in jobs:
            ws = WORKSPACES / iid
            jobs[key] = prepare(bugs[iid]["repo"], bugs[iid]["bug_report"], load(ws / "agent_report.json"),
                                load(ws / "repository_index.json"), PUBLIC / "code" / iid, prof, load(ws / "trace.json"),
                                lambda m: None, load(Path(repro_dir) / iid / "repro.json"))
        return jobs[key]

    def one(iid, repro_dir, diff, base: dict) -> dict:
        try:
            r = judge(job_for(iid, repro_dir), patched_files(PUBLIC / "code" / iid, diff), harness[iid].get("test_patch", ""))
        except ValueError as e:
            return base | {"error": str(e)[:200]}
        return base | {"old_confirmed": r["confirmed"], "old_good_enough": r["good_enough"], "verdicts": r["verdicts"],
                       "exclusions": r["exclusions"], "bug_lines": f"{r['bug_rows_fixed']}/{r['bug_rows']}"}

    out_b = []
    for rec in [] if only_c else allruns.get("agreement", {}).get("records", []):
        if "outcome" not in rec or rec["label"] not in repro_map:
            continue
        iid = rec["instance_id"]
        diff = (Path(runs[rec["label"]].get("patches") or "workspaces") / iid / "patch.diff").read_text(encoding="utf-8")
        base = {"label": rec["label"], "instance_id": iid, "patch_sha1": rec["patch_sha1"],
                "check_rule": rec["check_rule"], "recorded_accept": rec["check_says_fixed"],
                "resolved": rec["officially_resolved"]}
        row = one(iid, repro_map[rec["label"]], diff, base)
        if "error" not in row:
            # does the re-run reproduce the verdict the run recorded? (the run's own rule)
            row["old_accept"] = row["old_confirmed"] if rec["check_rule"] == "confirmed" else row["old_good_enough"]
        out_b.append(row)
        print(f"B {iid} [{rec['label']}]: old={row.get('old_accept')} new={row.get('verdicts', {}).get('both')} "
              f"official={row['resolved']}", flush=True)
    out_c = []
    if discrimination:
        disc = allruns["discrimination"][discrimination]
        for iid, rows in disc["instances"].items():
            by_sha = {c["patch_sha1"]: c for c in candidates(iid, [Path(s) for s in disc["sources"]], harness[iid]["patch"])}
            for g in rows:
                c = by_sha.get(g["patch_sha1"])
                if c is None or g.get("resolved") is None:
                    continue
                row = one(iid, discrimination_repro or disc["repro_from"], c["diff"], {"instance_id": iid, "kind": g["kind"],
                                                               "patch_sha1": g["patch_sha1"], "resolved": g["resolved"]})
                if "error" not in row:
                    row["old_accept"] = row["old_confirmed"]
                out_c.append(row)
                print(f"C {iid} {g['kind']}: old={row.get('old_accept')} new={row.get('verdicts', {}).get('both')} "
                      f"official={g['resolved']}", flush=True)
    ok_b = [r for r in out_b if "error" not in r]
    ok_c = [r for r in out_c if "error" not in r]
    summary = {"experiment_b": {"patches": len(ok_b), "errors": len(out_b) - len(ok_b),
                                "old_recorded": matrix(ok_b, lambda r: r["recorded_accept"]),
                                "old_rerun": matrix(ok_b, lambda r: r["old_accept"]),
                                "rerun_reproduces_recorded": sum(r["old_accept"] == r["recorded_accept"] for r in ok_b)},
               "experiment_c": {"patches": len(ok_c), "old_rerun": matrix(ok_c, lambda r: r["old_accept"])}}
    for exp, rows in (("experiment_b", ok_b), ("experiment_c", ok_c)):
        for rs in RULE_SETS:
            summary[exp][f"new_{rs}"] = matrix(rows, lambda r, rs=rs: r["verdicts"][rs] == "confirmed") | {
                "states": {f"{v}|{'resolved' if res else 'not'}": sum(1 for r in rows if r["verdicts"][rs] == v
                                                                   and r["resolved"] == res)
                           for v in check.VERDICTS for res in (True, False)}}
    allruns.setdefault("repair", {})[name] = {"repro_map": repro_map, "discrimination": discrimination,
                                              "summary": summary, "experiment_b": out_b, "experiment_c": out_c}
    OUT.write_text(json.dumps(allruns, indent=1), encoding="utf-8")
    print(json.dumps(summary, indent=1))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mode", choices=["gold", "agreement", "discriminate", "rejudge"], default="gold")
    ap.add_argument("--repro-map", nargs="*", default=[], help="rejudge mode: label=folder of <id>/repro.json, per run")
    ap.add_argument("--discrimination", help="rejudge mode: also re-judge this discrimination label's patches")
    ap.add_argument("--discrimination-repro", help="rejudge mode: repro.json folder for those patches instead of the stored one")
    ap.add_argument("--only-c", action="store_true", help="rejudge mode: only the discrimination patches")
    ap.add_argument("--sources", nargs="*", default=[], help="discriminate mode: run folders of <id>/patch_report.json")
    ap.add_argument("--labels", nargs="*", help="agreement mode: layer4_eval labels (default: all)")
    ap.add_argument("--ids", nargs="*")
    ap.add_argument("--repro-from", help="directory of <id>/repro.json (default: workspaces)")
    ap.add_argument("--label", default="gold")
    ap.add_argument("--profile", default="slm14", choices=list(PROFILES))
    a = ap.parse_args()
    if a.mode == "agreement":
        return agreement_main(a.labels)
    if a.mode == "rejudge":
        return rejudge_main(dict(m.split("=", 1) for m in a.repro_map), a.discrimination, a.label, a.profile,
                            a.discrimination_repro, a.only_c)
    if a.mode == "discriminate":
        return discriminate_main(a.ids or [], a.sources, a.repro_from, a.label, a.profile)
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
