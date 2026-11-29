#!/usr/bin/env bash
# All 300 SWE-bench Lite bugs (12 projects) with qwen3:14b and the final Layer 4 setup (docs/final-summary.md):
# the fixer with --enforce --verdict4 --no-repro; the self-test runs in each bug's own SWE-bench image for the
# projects without a local environment (autose/trace/runner.py). Bug by bug:
#   image -> repo_index -> trace -> retrieval -> agents -> patch -> eval -> cleanup
# image: pull the bug's image if it is not here; cleanup: remove it again unless it was here before (disk).
# Layer 1-3 outputs that exist are reused (--skip-existing). Patches go to runs/eval_300/<label>/out.
#   sg docker -c "bash runs/eval_300/run.sh <label> <ids file>"
cd "$(dirname "$0")/../.."
LABEL=$1; IDS=$2; MODEL=qwen3:14b; PY=.venv/bin/python
D=runs/eval_300/$LABEL; OUT=$D/out; EV=$D/status.jsonl; mkdir -p $OUT
ev() { printf '{"t": %s, "bug": "%s", "stage": "%s", "event": "%s", "rc": %s}\n' "$(date +%s)" "$1" "$2" "$3" "${4:-null}" >> $EV; }
ev "" run start
for iid in $(cat "$IDS"); do
  img="swebench/sweb.eval.x86_64.$(echo "${iid/__/_1776_}" | tr 'A-Z' 'a-z')"
  echo; echo "##### $iid  ($(date '+%F %T'))"
  if [ -f $OUT/$iid/done ]; then echo "already done"; continue; fi
  pulled=0
  ev $iid image start
  if ! docker image inspect "$img" >/dev/null 2>&1; then docker pull -q "$img" && pulled=1; fi
  docker image inspect "$img" >/dev/null 2>&1; ev $iid image end $?
  for stage in repo_index trace retrieval agents patch eval; do
    echo "=== $stage / $iid  ($(date '+%F %T'))"
    ev $iid $stage start
    case $stage in
      repo_index) $PY -m autose.repo_index --instance "$iid" --skip-existing ;;
      trace)      $PY -m autose.trace      --instance "$iid" --skip-existing ;;
      retrieval)  $PY -m autose.retrieval  --instance "$iid" --embed --skip-existing ;;
      agents)     $PY -m autose.agents     --instance "$iid" --model $MODEL --skip-existing ;;
      patch)      $PY -m autose.patch      --instance "$iid" --model $MODEL --enforce --verdict4 --no-repro --out $OUT --skip-existing ;;
      eval)       $PY -m autose.evaluation.layer4_eval --ids "$iid" --label "$LABEL" --patches $OUT ;;
    esac
    ev $iid $stage end $?
  done
  ev $iid cleanup start
  [ $pulled -eq 1 ] && docker rmi -f "$img" >/dev/null 2>&1
  ev $iid cleanup end 0
  touch $OUT/$iid/done 2>/dev/null || { mkdir -p $OUT/$iid; touch $OUT/$iid/done; }
done
ev "" run end
echo "=== done"
