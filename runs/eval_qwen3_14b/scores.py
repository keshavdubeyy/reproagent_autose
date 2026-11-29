"""Score this run's step outputs with the project's own scorers, into runs/eval_qwen3_14b/scores/
instead of results/ (which holds the earlier "final" run and stays untouched).

  .venv/bin/python runs/eval_qwen3_14b/scores.py            (from the repository root)

Each scorer gets the bugs of this run that already have that step's output, so it can be run any time
during the run and again at the end. Evaluator-only: the scorers read the gold patches.
"""
from __future__ import annotations

import contextlib
import importlib
import io
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "runs/eval_qwen3_14b"
OUT = RUN / "scores"
WS = ROOT / "workspaces"
LABEL = "l4_qwen3_14b"
# scorer module, the step output it needs, extra arguments
SCORERS = [("layer1_eval", "repository_index.json"), ("trace_eval", "trace.json"),
           ("layer2_eval", "retrieval.json"), ("layer3_eval", "agent_report.json"), ("failure_eval", None)]


def main() -> int:
    sys.path.insert(0, str(ROOT))
    OUT.mkdir(exist_ok=True)
    ids = [i for k in ("flask", "seaborn", "sympy") for i in (RUN / f"ids_{k}.txt").read_text().split()]
    graded = json.loads((ROOT / "results/layer4_eval.json").read_text())["runs"].get(LABEL, {}).get("instances", {})
    log = []
    for name, needs in SCORERS:
        mod = importlib.import_module(f"autose.evaluation.{name}")
        mod.OUT = OUT / f"{name}.json"
        if needs:
            todo = [i for i in ids if (WS / i / needs).exists()]
            argv = ["--ids", *todo]
        else:   # failure analysis: every graded bug of this run
            todo = [i for i in ids if i in graded]
            argv = ["--label", LABEL]
        if not todo:
            log.append(f"{name}: nothing to score yet")
            continue
        sys.argv = [name, *argv]
        buf = io.StringIO()
        t = time.time()
        try:
            with contextlib.redirect_stdout(buf):
                rc = mod.main()
        except Exception as e:   # one scorer failing must not stop the others
            log.append(f"{name}: FAILED {type(e).__name__}: {e}")
            continue
        log.append(f"{name}: {len(todo)} bugs scored in {time.time() - t:.0f}s (exit {rc})")
    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
    with (OUT / "scores.log").open("a", encoding="utf-8") as f:
        f.write("".join(f"{stamp} {l}\n" for l in log))
    print("\n".join(log))
    return 0


if __name__ == "__main__":
    sys.exit(main())
