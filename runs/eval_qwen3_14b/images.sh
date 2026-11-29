#!/usr/bin/env bash
# Pull the official SWE-bench images for this run, grade flask + seaborn (their grading failed
# with ImageNotFound), then pull the sympy images ahead of sympy's grading step.
# Run inside the docker group: sg docker -c "bash runs/eval_qwen3_14b/images.sh"
set -uo pipefail
cd "$(dirname "$0")/../.."
RUN=runs/eval_qwen3_14b
MIN_FREE_GB=25

pull() {  # image -> 0 when present
  local img=$1 try out
  docker image inspect "$img" >/dev/null 2>&1 && return 0
  for try in $(seq 1 12); do
    local free; free=$(df -BG --output=avail /var/lib/docker | tail -1 | tr -dc 0-9)
    if [ "$free" -lt "$MIN_FREE_GB" ]; then echo "$(date +%T) STOP: only ${free} GB free"; return 2; fi
    if out=$(docker pull -q "$img" 2>&1); then echo "$(date +%T) pulled $img (free ${free} GB)"; return 0; fi
    if grep -qiE "429|too many requests|rate limit" <<<"$out"; then
      echo "$(date +%T) rate limited by Docker Hub ($try/12), waiting 10 min"; sleep 600
    else
      echo "$(date +%T) pull failed ($try/12) $img: ${out:0:200}"; sleep 30
    fi
  done
  return 1
}

mapfile -t IMGS < "$RUN/images.txt"
# images.txt is in the order flask (3), seaborn (4), sympy (77)
for img in "${IMGS[@]:0:7}"; do pull "$img" || [ $? -ne 2 ] || exit 2; done

echo "$(date +%T) grading flask + seaborn"
mapfile -t EARLY < <(cat "$RUN/ids_flask.txt" "$RUN/ids_seaborn.txt")
.venv/bin/python -m autose.evaluation.layer4_eval --ids "${EARLY[@]}" --label l4_qwen3_14b

for img in "${IMGS[@]:7}"; do pull "$img" || [ $? -ne 2 ] || exit 2; done
echo "$(date +%T) all images present"
