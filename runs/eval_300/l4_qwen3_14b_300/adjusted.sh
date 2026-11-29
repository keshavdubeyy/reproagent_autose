# grade the 5 GOLD_FAILS requests bugs with the adjusted rule; pull each image, grade, delete it
cd /home/pdm-gpu/Desktop/AutoSE/reproagent_autose
for n in 1963 2148 2317 2674 863; do
  iid=psf__requests-$n; img=swebench/sweb.eval.x86_64.psf_1776_requests-$n
  echo "##### $iid ($(date '+%F %T'))"
  pulled=0; docker image inspect $img >/dev/null 2>&1 || { docker pull -q $img && pulled=1; }
  .venv/bin/python -m autose.evaluation.adjusted_eval --patches runs/eval_300/l4_qwen3_14b_300/out --label l4_qwen3_14b_300_adj --ids $iid
  [ $pulled -eq 1 ] && docker rmi -f $img >/dev/null 2>&1
done
echo "ALL DONE ($(date '+%F %T'))"
