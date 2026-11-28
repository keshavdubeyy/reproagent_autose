# Layer 4 fixer: final state (2026-11-28)

Branch `exp/check-repair`, built on `final-sub` (v2, commit `b801798`). Details are in the documents listed at the
end.

## The final setup

The **v3 fixer**: `python -m autose.patch --model qwen3:14b --enforce --verdict4 --no-repro`
- **Repaired self-test.** A bug line no longer counts against a patch when, on the original code, it fails on an
  environment problem or never runs the located code (`check.exclusions`).
- **Four-state verdict** (`check.verdict`): the fixer hears *fixed / partly fixed / can't tell / not fixed*,
  with the excluded lines named.
- **No model-written reproduction tests.** They made the self-test worse.
- Same model (`qwen3:14b`), 18 turns, and Layer 1–3 outputs as v2.

The strict reproduction tests (`repro --strict`) stay in the code as an option. They are **off**, because they
did not pass the gate.

## What improved

**The self-test, on 114 patches graded by the official hidden tests:**

| | Before (v2) | **Final** |
|---|--:|--:|
| Precision: a "fixed" verdict is right | 45% | **75%** |
| Recall: real fixes recognised | 38% | **69%** |
| Wrong accepts | 6 | **3** |
| 17 discrimination patches judged correctly | 17 | **17** |

**The fixer, on the same 41 hard bugs (all of them failed in the first 14B run):**

| | v2 | **v3 (final)** |
|---|--:|--:|
| Officially fixed | 1 | **2** |
| Wrong hand-ins (self-test said fixed, officially not) | 3 | **1** |
| A "fixed" verdict is right | 1 in 4 | **2 in 3** |
| Turns used | 688 | **539** |

## What is still open

- **"Can't tell" on 23 of the 41 bugs.** The bug report has no line that can judge a fix, so the fixer works
  blind there. None of those 23 was fixed. Strict tests would cover some of them, but they also rejected 2
  correct fixes (`docs/strict-tests-step2.md`).
- **Editing problems:** 70 failed edits, and 41% of tool calls producing nothing new.
- **Small numbers.** One extra fixed bug among 41 is within run-to-run noise. A larger, unseen set of bugs is
  needed to confirm the fixer gain. The self-test gain rests on 114 graded patches.

## Documents

| Document | What it covers |
|---|---|
| `docs/fixer-trajectory-report.md` | where the 18 turns go; Experiments A–C: how reliable the self-test was |
| `docs/check-repair-experiment-1.md` | the self-test repair, and the ablation without reproduction tests |
| `docs/fixer-v3-step1.md` | the v3 fixer run against v2 |
| `docs/strict-tests-step2.md` | the strict tests, stopped at the gate |

Results: `results/check_eval.json`, and `results/layer4_eval.json` (labels `l4_qwen3_14b_v2` and `l4_qwen3_14b_v3`).
