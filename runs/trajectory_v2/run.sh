#!/usr/bin/env bash
# Trajectory re-run of l4_qwen3_14b_v2: same 41 bugs, model, profile (slm14, --enforce) and the v2
# validated repro tests (copied into out/). Patch stage only; writes only runs/trajectory_v2/out/.
cd "$(dirname "$0")/../.."
for iid in $(cat runs/trajectory_v2/ids.txt); do
  echo "=== patch / $iid  ($(date '+%F %T'))"
  .venv/bin/python -m autose.patch --instance "$iid" --model qwen3:14b --enforce --out runs/trajectory_v2/out --skip-existing
done
echo "=== done"
