"""Grade patches for bugs the benchmark check marked GOLD_FAILS (the official fix itself fails some hidden tests here,
e.g. requests tests that need the internet). Evaluator-only: uses the private SWE-bench records.

Per bug, the hidden tests run three times in the bug's SWE-bench image: buggy code, official fix, our patch.
  bug tests    FAIL_TO_PASS tests that fail on the buggy code and pass with the official fix (they show the bug)
  keep tests   PASS_TO_PASS tests that pass with the official fix (tests broken here anyway are left out)
  resolved_adj our patch applies and passes every bug test and keep test
  gradable     the bug has at least one bug test (otherwise nothing here can tell a fix from no fix)
This is NOT the published SWE-bench metric: report it next to the official score, never inside it.

  python -m autose.evaluation.adjusted_eval --patches runs/eval_300/<label>/out --label <label>_adj [--ids ...]
Writes results/adjusted_eval.json and runs/layer4/<label>/<id>/{no_patch,gold,patch}/ (logs).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import docker

from autose.evaluation.evaluator import evaluate, load_harness

VALIDATION = Path("results/benchmark_validation.json")
OUT = Path("results/adjusted_eval.json")
RUNS = Path("runs/layer4")


def statuses(run_dir: Path, iid: str) -> dict[str, bool]:
    """test name -> passed, from an evaluate() report (FAIL_TO_PASS and PASS_TO_PASS)."""
    try:
        st = json.loads((run_dir / "report.json").read_text(encoding="utf-8"))[iid]["tests_status"]
    except (OSError, ValueError, KeyError):
        return {}
    out = {}
    for group in ("FAIL_TO_PASS", "PASS_TO_PASS"):
        for t in st.get(group, {}).get("success", []):
            out[t] = True
        for t in st.get(group, {}).get("failure", []):
            out[t] = False
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--patches", required=True, help="folder with <id>/patch.diff")
    ap.add_argument("--label", required=True)
    ap.add_argument("--ids", nargs="*", help="default: every GOLD_FAILS bug with a folder under --patches")
    ap.add_argument("--timeout", type=int, default=1800)
    a = ap.parse_args()
    src = Path(a.patches)
    bad = [i for i, b in json.loads(VALIDATION.read_text(encoding="utf-8"))["bugs"].items() if b["status"] == "GOLD_FAILS"]
    ids = a.ids or sorted(i for i in bad if (src / i).is_dir())
    harness = load_harness()
    client = docker.from_env(timeout=a.timeout)
    allruns = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {"runs": {}}
    results = allruns["runs"].setdefault(a.label, {"patches": a.patches, "instances": {}})["instances"]
    for iid in ids:
        rec = harness[iid]
        f2p = json.loads(rec["FAIL_TO_PASS"]) if isinstance(rec["FAIL_TO_PASS"], str) else rec["FAIL_TO_PASS"]
        p2p = json.loads(rec["PASS_TO_PASS"]) if isinstance(rec["PASS_TO_PASS"], str) else rec["PASS_TO_PASS"]
        pf = src / iid / "patch.diff"
        patch = pf.read_text(encoding="utf-8") if pf.exists() else ""
        base = RUNS / a.label / iid
        runs = {}
        for name, p in (("no_patch", None), ("gold", rec["patch"]), ("patch", patch if patch.strip() else None)):
            if name == "patch" and p is None:
                break
            r = evaluate(rec, p, f"{a.label}-{name}", base / name, client, a.timeout).to_dict()
            if (r["error"] or "").startswith("crash"):
                print(f"{iid}: {name} NOT SCORED ({r['error'][:160]})", flush=True)
                break
            runs[name] = (r, statuses(base / name, iid))
        if "gold" not in runs:
            continue
        before, gold = runs["no_patch"][1], runs["gold"][1]
        bug_tests = [t for t in f2p if gold.get(t) and not before.get(t, False)]
        keep = [t for t in p2p if gold.get(t)]
        row = {"gradable": bool(bug_tests), "bug_tests": len(bug_tests), "keep_tests": len(keep),
               "left_out": len(f2p) + len(p2p) - len(bug_tests) - len(keep), "empty": not patch.strip()}
        if "patch" in runs:
            r, ours = runs["patch"]
            row["applied"] = r["patch_applied"]
            row["bug_passed"] = sum(1 for t in bug_tests if ours.get(t))
            row["keep_passed"] = sum(1 for t in keep if ours.get(t))
            row["resolved_adj"] = bool(bug_tests and r["patch_applied"] and row["bug_passed"] == len(bug_tests)
                                       and row["keep_passed"] == len(keep))
        else:
            row["applied"], row["resolved_adj"] = None, False
        results[iid] = row
        print(f"{iid}: {json.dumps(row)}", flush=True)
        OUT.write_text(json.dumps(allruns, indent=1), encoding="utf-8")
    rows = list(results.values())
    allruns["runs"][a.label]["summary"] = {
        "bugs": len(rows), "gradable": sum(r["gradable"] for r in rows),
        "resolved_adj": sum(r["resolved_adj"] for r in rows)}
    OUT.write_text(json.dumps(allruns, indent=1), encoding="utf-8")
    print(json.dumps(allruns["runs"][a.label]["summary"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
