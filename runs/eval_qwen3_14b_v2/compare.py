"""ADR 0014: compare the 41 wrong-fix bugs before (l4_qwen3_14b) and after (l4_qwen3_14b_v2).
  .venv/bin/python runs/eval_qwen3_14b_v2/compare.py      (from the repository root)
Writes runs/eval_qwen3_14b_v2/compare.json and prints a summary. Per bug, split by the original failure."""
import collections
import json
import statistics as st
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "runs/eval_qwen3_14b_v2"
ids = (RUN / "ids.txt").read_text().split()
runs = json.loads((ROOT / "results/layer4_eval.json").read_text())["runs"]
v1, v2 = runs["l4_qwen3_14b"]["instances"], runs.get("l4_qwen3_14b_v2", {}).get("instances", {})
why = {x["instance_id"]: x["why"] for x in json.loads((ROOT / "runs/eval_qwen3_14b/scores/failure_eval.json").read_text())["instances"]}


def load(p):
    return json.loads(p.read_text()) if p.exists() else {}


rows = []
for i in ids:
    a, b = load(ROOT / "workspaces" / i / "patch_report.json"), load(RUN / "out" / i / "patch_report.json")
    r1, r2 = load(ROOT / "workspaces" / i / "repro.json"), load(RUN / "out" / i / "repro.json")
    e = b.get("enforcement", {})
    rows.append({"id": i, "group": why.get(i, "?").split(": ")[-1], "graded": i in v2,
                 "v1_resolved": v1.get(i, {}).get("resolved"), "v2_resolved": v2.get(i, {}).get("resolved"),
                 "v1_f2p": v1.get(i, {}).get("f2p"), "v2_f2p": v2.get(i, {}).get("f2p"),
                 "v1_p2p": v1.get(i, {}).get("p2p"), "v2_p2p": v2.get(i, {}).get("p2p"),
                 "v1_attempts": len(a.get("attempts", [])), "v2_attempts": len(b.get("attempts", [])),
                 "v2_confirmed": b.get("confirmed"), "v1_verified": a.get("verified"),
                 "v1_diff_lines": len(a.get("diff", "").splitlines()), "v2_diff_lines": len(b.get("diff", "").splitlines()),
                 "v1_tests_kept": len(r1.get("kept", [])), "v2_tests_kept": len(r2.get("kept", [])),
                 "v2_tests_rejected": r2.get("rejected_by_reason", {}),
                 "submits_refused": e.get("submits_refused", 0), "edits_refused_no_cause": e.get("edits_refused_no_cause", 0),
                 "large_edits_refused": e.get("large_edits_refused", 0), "causes": len(e.get("causes", [])),
                 "budget_exhausted": e.get("budget_exhausted"), "v2_seconds": b.get("seconds")})


def p2p_broken(x):
    """'25/29' (passed/total): some previously passing test now fails."""
    try:
        got, total = (int(v) for v in str(x).split("/"))
    except ValueError:
        return False
    return got < total


def summary(rs):
    done = [r for r in rs if r["graded"]]
    med = lambda k: st.median([r[k] for r in done]) if done else None
    rej = collections.Counter()
    for r in done:
        rej.update(r["v2_tests_rejected"])
    return {"bugs": len(rs), "graded": len(done),
            "fixed_now": sum(bool(r["v2_resolved"]) for r in done),
            "regressions_v1": sum(p2p_broken(r["v1_p2p"]) for r in done),
            "regressions_v2": sum(p2p_broken(r["v2_p2p"]) for r in done),
            "confirmed_locally_v2": sum(bool(r["v2_confirmed"]) for r in done),
            "median_attempts": [med("v1_attempts"), med("v2_attempts")],
            "median_diff_lines": [med("v1_diff_lines"), med("v2_diff_lines")],
            "budget_exhausted": sum(bool(r["budget_exhausted"]) for r in done),
            "submits_refused": sum(r["submits_refused"] for r in done),
            "edits_refused_no_cause": sum(r["edits_refused_no_cause"] for r in done),
            "large_edits_refused": sum(r["large_edits_refused"] for r in done),
            "tests_kept": [sum(r["v1_tests_kept"] for r in done), sum(r["v2_tests_kept"] for r in done)],
            "tests_rejected_by_reason": dict(rej)}


groups = collections.defaultdict(list)
for r in rows:
    groups[r["group"]].append(r)
# PRIMARY METRIC: of the 38 bugs whose v1 fix was submitted unconfirmed, how many now end as a fix that
# is both confirmed by its own bug tests and resolved by the official grading; the 3 v1-confirmed apart
unconf = [r for r in rows if not r["v1_verified"]]
conf = [r for r in rows if r["v1_verified"]]
primary = {"bugs": len(unconf), "graded": sum(r["graded"] for r in unconf),
           "confirmed_and_resolved": [r["id"] for r in unconf if r["v2_confirmed"] and r["v2_resolved"]],
           "resolved_not_confirmed": [r["id"] for r in unconf if r["v2_resolved"] and not r["v2_confirmed"]],
           "confirmed_not_resolved": [r["id"] for r in unconf if r["v2_confirmed"] and not r["v2_resolved"]],
           "budget_exhausted": [r["id"] for r in unconf if r["budget_exhausted"]]}
out = {"primary_unconfirmed_38": primary, "v1_confirmed_3": summary(conf) | {"ids": [r["id"] for r in conf]},
       "unconfirmed_38": summary(unconf), "all": summary(rows), "by_group": {g: summary(rs) for g, rs in groups.items()}, "bugs": rows}
(RUN / "compare.json").write_text(json.dumps(out, indent=1))
print("PRIMARY (38 previously unconfirmed):", json.dumps(primary, indent=1))
print("previously confirmed (3):", json.dumps(out["v1_confirmed_3"], indent=1))
print(json.dumps({"all": out["all"], "by_group": {g: {k: s[k] for k in ("bugs", "graded", "fixed_now")}
                                                   for g, s in out["by_group"].items()}}, indent=1))
print("fixed now:", [r["id"] for r in rows if r["v2_resolved"]])
