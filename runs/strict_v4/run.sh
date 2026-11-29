#!/usr/bin/env bash
# The strict reproduction tests, end to end (docs/fixer-v3-step1.md, "Next" 1):
#   1 tests    the strict writer for the 75 bugs of Experiments A-C      -> runs/strict_v4/repro/<id>/repro.json
#   2 offline  A (gold, 49 bugs), B (114 graded patches), C (17 patches) with those tests
#   3 gate     runs/strict_v4/gate.py: criteria fixed beforehand; stop here if the tests don't beat no tests
#   4 fixer    the v3 fixer (--enforce --verdict4) WITH the strict tests, 41 bugs, each graded by the hidden tests
# Run inside the docker group: sg docker -c "bash runs/strict_v4/run.sh"
cd "$(dirname "$0")/../.."
P=.venv/bin/python; D=runs/strict_v4; OUT=runs/eval_qwen3_14b_v4/out
echo "=== stage 1 tests  ($(date '+%F %T'))"
for iid in $(cat $D/repro_ids.txt); do
  echo "=== repro / $iid  ($(date '+%F %T'))"
  $P -m autose.repro --instance "$iid" --model qwen3:14b --strict --out $D/repro --skip-existing
done
echo "=== stage 2 offline  ($(date '+%F %T'))"
$P -m autose.evaluation.check_eval --ids $(grep -v '^$' runs/eval_qwen3_14b_v3/ids.txt) mwaskom__seaborn-3010 sympy__sympy-13647 \
   sympy__sympy-14774 sympy__sympy-18057 sympy__sympy-20212 sympy__sympy-21379 sympy__sympy-23262 sympy__sympy-24152 \
   --repro-from $D/repro --label strict_gold
$P -m autose.evaluation.check_eval --mode rejudge --repro-map l4_qwen3_14b=$D/repro l4_qwen3_14b_v2=$D/repro \
   --discrimination provisional_3 --discrimination-repro $D/repro --label strict_v4
echo "=== stage 3 gate  ($(date '+%F %T'))"
if ! $P $D/gate.py; then echo "=== stopped at the gate"; echo "=== done"; exit 0; fi
echo "=== stage 4 fixer  ($(date '+%F %T'))"
mkdir -p $OUT
for iid in $(cat $D/fix_ids.txt); do
  mkdir -p $OUT/$iid; [ -f $D/repro/$iid/repro.json ] && cp $D/repro/$iid/repro.json $OUT/$iid/
  echo "=== patch / $iid  ($(date '+%F %T'))"
  $P -m autose.patch --instance "$iid" --model qwen3:14b --enforce --verdict4 --out $OUT --skip-existing
  echo "=== eval / $iid  ($(date '+%F %T'))"
  $P -m autose.evaluation.layer4_eval --ids "$iid" --label l4_qwen3_14b_v4 --patches $OUT
done
echo "=== done"
