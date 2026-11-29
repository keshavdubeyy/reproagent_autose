#!/usr/bin/env bash
# After run.sh ends: grade every bug of this run that has no grade yet (a Docker failure is never
# recorded as a result, so the evaluator grades it again), up to 3 rounds. Anything still ungraded
# is listed in sweep.log and on the progress page.
# Run inside the docker group: sg docker -c "bash runs/eval_qwen3_14b/sweep.sh"
set -uo pipefail
cd "$(dirname "$0")/../.."
RUN=runs/eval_qwen3_14b
LABEL=l4_qwen3_14b
mapfile -t IDS < <(cat "$RUN/ids_flask.txt" "$RUN/ids_seaborn.txt" "$RUN/ids_sympy.txt")

echo "$(date '+%F %T') waiting for run.sh to finish"
while pgrep -f "eval_qwen3_14b/[r]un.sh" >/dev/null; do sleep 60; done

ungraded() {  # bugs with a patch report but no grade under LABEL
  .venv/bin/python - "$LABEL" "${IDS[@]}" <<'EOF'
import json, sys
from pathlib import Path
label, ids = sys.argv[1], sys.argv[2:]
p = Path("results/layer4_eval.json")
done = json.loads(p.read_text())["runs"].get(label, {}).get("instances", {}) if p.exists() else {}
print(" ".join(i for i in ids if i not in done and Path(f"workspaces/{i}/patch_report.json").exists()))
EOF
}

for round in 1 2 3; do
  read -ra TODO <<<"$(ungraded)"
  echo "$(date '+%F %T') round $round: ${#TODO[@]} bug(s) to grade"
  [ ${#TODO[@]} -eq 0 ] && break
  for img in $(.venv/bin/python -c "
import sys; sys.path.insert(0, '.')
from autose.evaluation.evaluator import load_harness, make_test_spec
h = load_harness(); print(' '.join(make_test_spec(h[i]).image for i in sys.argv[1:]))" "${TODO[@]}"); do
    docker image inspect "$img" >/dev/null 2>&1 || docker pull -q "$img" || echo "pull failed: $img"
  done
  .venv/bin/python -m autose.evaluation.layer4_eval --ids "${TODO[@]}" --label "$LABEL"
  .venv/bin/python $RUN/monitor.py --once   # the monitor has stopped by now: refresh the page
  sleep 60
done

read -ra LEFT <<<"$(ungraded)"
if [ ${#LEFT[@]} -eq 0 ]; then
  echo "$(date '+%F %T') ALL GRADED: every bug with a fix report has a grade"
else
  echo "$(date '+%F %T') STILL UNGRADED after 3 rounds: ${LEFT[*]}"
fi
# bugs that never reached grading (no patch report: an earlier step failed) are listed too
.venv/bin/python - "${IDS[@]}" <<'EOF'
import sys
from pathlib import Path
miss = [i for i in sys.argv[1:] if not Path(f"workspaces/{i}/patch_report.json").exists()]
print(f"no fix report (an earlier step did not finish): {' '.join(miss) if miss else 'none'}")
EOF
.venv/bin/python $RUN/monitor.py --once
