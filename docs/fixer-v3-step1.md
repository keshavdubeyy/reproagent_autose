# Step 1: the fixer with the repaired check (v3)

Branch `exp/check-repair` (code `46f6a50`), 2026-11-28. Label `l4_qwen3_14b_v3` in `results/layer4_eval.json`.
Run: `runs/eval_qwen3_14b_v3/` (script, log, live page).

## What changed from v2

Same 41 bugs, model (`qwen3:14b`), profile (`slm14`, 18 turns, `--enforce`) and Layer 1–3 outputs. Two changes:
- **`--no-repro`**: no model-written reproduction tests. The ablation in `docs/check-repair-experiment-1.md`
  showed the check is better without them.
- **`--verdict4`**: each check is judged by the four-state verdict over the lines that can judge a fix. The
  fixer hears FIXED / PARTLY FIXED / CAN'T TELL / NOT FIXED, with the excluded lines named. A bug whose check
  can't judge any line may be submitted once it has been checked.

## Result

| | v2 | **v3** |
|---|--:|--:|
| Officially resolved (41 bugs) | 1 (24066) | **2** (24066, **15678**) |
| Fixer's check said "fixed" | 4 | 3 |
| … and the hidden tests agreed | 1 | **2** |
| Wrong hand-ins (check said fixed, officially not) | 3 (12454, 17139, 18199) | **1** (17139) |
| Turns used, all bugs | 688 | **539** |
| Tool calls that produced nothing new | 43% | 41% |
| Failed edits | 92 | 70 |

**The fixer's final verdict against the official result:**

| Final verdict | Officially resolved | Not resolved |
|---|--:|--:|
| fixed | 2 | 1 |
| can't tell | 0 | 23 |
| not fixed | 0 | 13 |
| no patch | 0 | 2 |

How the runs ended: 18 handed in, 20 out of turns, 3 fix confirmed.

## What it shows

- **One more bug fixed (sympy-15678), and fewer wrong hand-ins.** When the repaired check says "fixed", it is
  right 2 times in 3, against 1 in 4 before. That matches the offline prediction (Experiment 1).
- **The gain is too small to call an improvement on its own.** One bug among 41 is within run-to-run noise:
  the trajectory re-run of v2 drifted on 13 of 41 bugs at temperature 0. What *is* clear is that nothing got
  worse, and the check now misleads the fixer less.
- **The main limit is now "can't tell".** On 23 of the 41 bugs (56%) no report line can judge a fix, so the
  fixer works blind. None of those 23 was fixed. They are also why fewer turns were used: the fixer hands in a
  patch it can't test.
- **The fixer's editing problems remain.** 70 failed edits and 41% unproductive calls, barely changed. As
  expected, this step didn't touch them.

## Next

1. **Cover the "can't tell" bugs with tests that earn their place.** Write tests only from values the report
   states, never weak checks, and with assertion values shown. Keep a test only if, offline, it leaves
   Experiments A, B and C at least as good as no test. This targets the 23 bugs where the fixer works blind.
2. **Editing guardrails**: block an identical repeat of a failed edit, no silent move to another function, and
   precise error messages. This targets the 70 failed edits.

Measure each step with the same 41-bug run and the official hidden tests. A larger, unseen set of bugs is needed
before calling any step a real improvement.
