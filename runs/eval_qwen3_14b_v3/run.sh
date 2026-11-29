#!/usr/bin/env bash
# Step 1 of the improvement plan: the v2 fixer with the repaired check (Experiment 1, docs/check-repair-experiment-1.md).
# Same 41 bugs, model (qwen3:14b), profile (slm14, 18 turns, --enforce) and Layer 1-3 outputs as l4_qwen3_14b_v2;
# changed: --verdict4 (four-state verdict over the lines that can judge a fix) and --no-repro (no reproduction tests).
# Per bug: fix, then grade with the hidden tests. Writes runs/eval_qwen3_14b_v3/out/ and label l4_qwen3_14b_v3.
# Run inside the docker group: sg docker -c "bash runs/eval_qwen3_14b_v3/run.sh"
cd "$(dirname "$0")/../.."
OUT=runs/eval_qwen3_14b_v3/out
for iid in $(cat runs/eval_qwen3_14b_v3/ids.txt); do
  echo "=== patch / $iid  ($(date '+%F %T'))"
  .venv/bin/python -m autose.patch --instance "$iid" --model qwen3:14b --enforce --verdict4 --no-repro --out "$OUT" --skip-existing
  echo "=== eval / $iid  ($(date '+%F %T'))"
  .venv/bin/python -m autose.evaluation.layer4_eval --ids "$iid" --label l4_qwen3_14b_v3 --patches "$OUT"
done
echo "=== done"
