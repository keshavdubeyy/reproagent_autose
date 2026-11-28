"""Where the fixing step's turns go, from the trajectory tool mode writes into patch_report.json.

  python -m autose.patch.trajectory runs/<run>/out [--ids a b ...] [--turns ID]
      -> one row per bug: the turns spent on each kind of work; with --turns, one bug turn by turn

Each tool call has an outcome (toolmode.tool_loop, traced); the buckets group them:
  understanding  reading code and stating causes (view*, cause*)
  implementation edits, applied or not (edit*)
  feedback       checks that ran, or were asked for with nothing new to check (check*)
  control        submits, and turns with no tool call (nudged)
Diagnosis (is the stated cause the real one?) needs the gold patch and is judged by hand.
"""
from __future__ import annotations

import argparse
import collections
import json
import sys
from pathlib import Path

BUCKETS = {"view": "understanding", "cause": "understanding", "edit": "implementation",
           "check": "feedback", "submit": "control", "unknown": "control"}


def bucket(outcome: str) -> str:
    return BUCKETS.get(outcome.split("_")[0], "control")


def counts(report: dict) -> dict:
    """Outcome counts and per-bucket turn shares for one patch report (empty without a trajectory)."""
    tr = report.get("trajectory") or {}
    turns = tr.get("turns") or []
    out = collections.Counter()
    share = collections.Counter()
    for t in turns:
        calls = t.get("calls") or []
        if not calls:
            out["nudged"] += 1
            share["control"] += 1
            continue
        for c in calls:
            out[c["outcome"]] += 1
            share[bucket(c["outcome"])] += 1 / len(calls)   # a turn with several calls is split among them
    return {"turns": len(turns), "stop": tr.get("stop"), "outcomes": dict(out),
            "buckets": {k: round(v, 1) for k, v in share.items()},
            "checks": out["check_ran"] + sum(1 for t in turns for c in t.get("calls") or []
                                             if c["tool"] == "submit" and "check" in c),
            "edits_applied": out["edit_applied"], "edits_failed": sum(v for k, v in out.items()
                                                                      if k.startswith("edit_") and k != "edit_applied"),
            "context_shrunk": sum(1 for t in turns if t.get("context_shrunk")),
            "first_edit_turn": next((t["turn"] for t in turns for c in t.get("calls") or []
                                     if c["outcome"] == "edit_applied"), None)}


def turn_lines(report: dict) -> list[str]:
    lines = []
    for t in (report.get("trajectory") or {}).get("turns") or []:
        head = f"turn {t['turn']:>2} ({t.get('output_tokens', 0)} out tok{', shrunk' if t.get('context_shrunk') else ''})"
        if not t.get("calls"):
            lines.append(f"{head}: no tool call: {t.get('content', '')[:160]!r}")
        for c in t.get("calls") or []:
            arg = c["args"].get("function", "")
            chk = c.get("check")
            extra = f" -> {chk['bug_rows_fixed']}/{chk['bug_rows']} bug lines, regressions={chk['regressions']}" if chk else ""
            lines.append(f"{head}: {c['tool']}({arg}) = {c['outcome']}{extra} | {c['result'][:140]!r}")
    return lines


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out", help="a directory of <id>/patch_report.json")
    ap.add_argument("--ids", nargs="*")
    ap.add_argument("--turns", help="print this bug turn by turn")
    a = ap.parse_args()
    root = Path(a.out)
    if a.turns:
        print("\n".join(turn_lines(json.loads((root / a.turns / "patch_report.json").read_text(encoding="utf-8")))))
        return 0
    total = collections.Counter()
    print(f"{'bug':28} turns stop            underst impl  feedb ctrl  checks edits ok/fail first_edit shrunk")
    for p in sorted(root.glob("*/patch_report.json")):
        if a.ids and p.parent.name not in a.ids:
            continue
        c = counts(json.loads(p.read_text(encoding="utf-8")))
        if not c["turns"]:
            continue
        b = c["buckets"]
        total.update(b)
        print(f"{p.parent.name[:28]:28} {c['turns']:>5} {str(c['stop']):15} {b.get('understanding', 0):>7} "
              f"{b.get('implementation', 0):>5} {b.get('feedback', 0):>5} {b.get('control', 0):>5} {c['checks']:>6} "
              f"{c['edits_applied']:>5}/{c['edits_failed']:<5} {str(c['first_edit_turn']):>10} {c['context_shrunk']:>6}")
    if total:
        n = sum(total.values())
        print("share of turns: " + ", ".join(f"{k} {v / n:.0%}" for k, v in total.most_common()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
