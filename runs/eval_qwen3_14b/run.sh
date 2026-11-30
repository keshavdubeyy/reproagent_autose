#!/usr/bin/env bash
# ReproAgent pipeline on SWE-bench Lite: flask, seaborn, sympy with qwen3:14b (profile auto -> slm14).
# One project at a time. Re-running continues where it stopped (--skip-existing; the evaluator
# skips bugs already scored under the label).
#
#   run.sh [projects...]              step by step: each step for all of a project's bugs, then the next step
#   run.sh --bugwise [projects...]    bug by bug: all seven steps for one bug, graded, then the next bug
#
# Each step works on each bug on its own, so the order changes when a bug is finished, not its result.
# Events for the progress page: runs/eval_qwen3_14b/status.jsonl ("bug" is set in bug-by-bug mode)
set -uo pipefail
cd "$(dirname "$0")/../.."
RUN=runs/eval_qwen3_14b
PY=.venv/bin/python
MODEL="qwen3:14b"
LABEL="l4_qwen3_14b"
STATUS=$RUN/status.jsonl
BUGWISE=0
if [ "${1:-}" = "--bugwise" ]; then BUGWISE=1; shift; fi

event() {  # project stage start|end [rc] [bug]
  local bug=""; [ -n "${5:-}" ] && bug=", \"bug\": \"$5\""
  printf '{"t": %s, "project": "%s", "stage": "%s", "event": "%s", "rc": %s%s}\n' \
    "$(date +%s)" "$1" "$2" "$3" "${4:-null}" "$bug" >> "$STATUS"
}

image_of() {  # instance id -> its SWE-bench image (images.txt is in the order of the id files)
  paste -d' ' <(cat "$RUN/ids_flask.txt" "$RUN/ids_seaborn.txt" "$RUN/ids_sympy.txt") "$RUN/images.txt" \
    | awk -v id="$1" '$1 == id {print $2}'
}

run_stage() {  # stage ids...
  local stage=$1; shift
  case $stage in
    repo_index) $PY -m autose.repo_index --instance "$@" --skip-existing ;;
    trace)      $PY -m autose.trace      --instance "$@" --skip-existing ;;
    retrieval)  $PY -m autose.retrieval  --instance "$@" --embed --skip-existing ;;
    agents)     $PY -m autose.agents     --instance "$@" --model "$MODEL" --skip-existing ;;
    repro)      $PY -m autose.repro      --instance "$@" --model "$MODEL" --skip-existing ;;
    patch)      $PY -m autose.patch      --instance "$@" --model "$MODEL" --skip-existing ;;
    eval)       $PY -m autose.evaluation.layer4_eval --ids "$@" --label "$LABEL" ;;
  esac
}

STAGES="repo_index trace retrieval agents repro patch eval"
event all run start
ollama show "$MODEL" >/dev/null 2>&1 || ollama pull "$MODEL"

# projects to run, in order (default: all three); e.g. `run.sh flask sympy` leaves seaborn's timings alone
for proj in ${@:-flask seaborn sympy}; do
  mapfile -t IDS < "$RUN/ids_$proj.txt"
  event "$proj" project start
  if [ $BUGWISE -eq 1 ]; then
    n=0
    for iid in "${IDS[@]}"; do
      n=$((n + 1))
      for stage in $STAGES; do
        echo; echo "=== $proj / $stage / $iid  [$n of ${#IDS[@]}]  ($(date '+%F %T'))"
        if [ "$stage" = eval ]; then   # its image must be here, or the bug goes ungraded
          img=$(image_of "$iid")
          [ -n "$img" ] && { docker image inspect "$img" >/dev/null 2>&1 || docker pull -q "$img" || echo "pull failed: $img"; }
        fi
        event "$proj" "$stage" start "" "$iid"
        run_stage "$stage" "$iid"
        event "$proj" "$stage" end "$?" "$iid"
      done
    done
  else
    for stage in $STAGES; do
      echo; echo "=== $proj / $stage  ($(date '+%F %T'))"
      event "$proj" "$stage" start
      run_stage "$stage" "${IDS[@]}"
      event "$proj" "$stage" end "$?"
    done
  fi
  event "$proj" project end
done
event all run end
echo; echo "=== finished $(date '+%F %T')"
