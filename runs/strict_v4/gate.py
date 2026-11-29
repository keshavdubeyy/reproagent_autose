"""The gate between the offline checks and the fixer run, with criteria fixed BEFORE the results are in.
The strict tests must leave the check at least as good as no tests at all, and judge more bugs:
  B  wrong accepts <= no-repro's, and recall >= no-repro's            (the repaired check, both rules)
  C  no wrong accept and no wrong reject on the 17 discrimination patches
  coverage  fewer 'inconclusive' patches in B than no-repro's
Writes runs/strict_v4/gate.json; exit 0 = pass (run the fixer), 1 = fail (stop)."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
rep = json.loads((ROOT / "results/check_eval.json").read_text())["repair"]
s, base, base_c = rep["strict_v4"]["summary"], rep["repair_no_repro"]["summary"], rep["repair_no_repro_c"]["summary"]
b, b0 = s["experiment_b"]["new_both"], base["experiment_b"]["new_both"]
c = s["experiment_c"]["new_both"]
inc = sum(v for k, v in b["states"].items() if k.startswith("inconclusive"))
inc0 = sum(v for k, v in b0["states"].items() if k.startswith("inconclusive"))
checks = {
    "B wrong accepts": (b["fp"] <= b0["fp"], f"{b['fp']} (no repro tests: {b0['fp']})"),
    "B recall": ((b["recall"] or 0) >= (b0["recall"] or 0), f"{b['recall']} (no repro tests: {b0['recall']})"),
    "C all correct": (c["fp"] == 0 and c["fn"] == 0, f"wrong accepts {c['fp']}, wrong rejects {c['fn']}"),
    "B fewer can't-tell": (inc < inc0, f"{inc} (no repro tests: {inc0})"),
}
ok = all(v[0] for v in checks.values())
out = {"pass": ok, "checks": {k: {"ok": v[0], "value": v[1]} for k, v in checks.items()}}
(ROOT / "runs/strict_v4/gate.json").write_text(json.dumps(out, indent=1))
print(("GATE PASS" if ok else "GATE FAIL") + ": " + "; ".join(f"{k} {'ok' if v[0] else 'NO'} [{v[1]}]" for k, v in checks.items()))
sys.exit(0 if ok else 1)
