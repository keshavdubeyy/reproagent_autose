#!/usr/bin/env bash
# ADR 0014 experiment: the 41 wrong-fix bugs of l4_qwen3_14b, bug by bug, with validated bug tests
# (repro --validate) and the enforcing fixing step (patch --enforce). Same model, profile and turn
# budget; Layer 1-3 outputs reused from workspaces/. Writes only runs/eval_qwen3_14b_v2/out/ and the
# new label l4_qwen3_14b_v2 in results/layer4_eval.json.
# Run inside the docker group: sg docker -c "bash runs/eval_qwen3_14b_v2/run.sh"
set -uo pipefail
cd "$(dirname "$0")/../.."
RUN=runs/eval_qwen3_14b_v2
OUT=$RUN/out
PY=.venv/bin/python
MODEL="qwen3:14b"
LABEL="l4_qwen3_14b_v2"
STATUS=$RUN/status.jsonl
mapfile -t IDS < "$RUN/ids.txt"
event() { printf '{"t": %s, "stage": "%s", "event": "%s", "rc": %s, "bug": "%s"}\n' "$(date +%s)" "$1" "$2" "${3:-null}" "${4:-}" >> "$STATUS"; }
event run start
n=0
for iid in "${IDS[@]}"; do
  n=$((n + 1))
  for stage in repro patch eval; do
    echo; echo "=== $stage / $iid  [$n of ${#IDS[@]}]  ($(date '+%F %T'))"
    event "$stage" start "" "$iid"
    case $stage in
      repro) $PY -m autose.repro --instance "$iid" --model "$MODEL" --validate --out "$OUT" --skip-existing ;;
      patch) $PY -m autose.patch --instance "$iid" --model "$MODEL" --enforce --out "$OUT" --skip-existing ;;
      eval)  $PY -m autose.evaluation.layer4_eval --ids "$iid" --label "$LABEL" --patches "$OUT" ;;
    esac
    event "$stage" end "$?" "$iid"
  done
done
event run end
echo; echo "=== finished $(date '+%F %T')"
$PY $RUN/compare.py
