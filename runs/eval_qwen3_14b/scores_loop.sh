#!/usr/bin/env bash
# Re-score this run every 15 minutes while run.sh or sweep.sh is going, then once more at the end.
cd "$(dirname "$0")/../.."
while pgrep -f "eval_qwen3_14b/[r]un.sh" >/dev/null || pgrep -f "eval_qwen3_14b/[s]weep.sh" >/dev/null; do
  .venv/bin/python runs/eval_qwen3_14b/scores.py >/dev/null 2>&1
  sleep 900
done
.venv/bin/python runs/eval_qwen3_14b/scores.py
.venv/bin/python runs/eval_qwen3_14b/monitor.py --once
