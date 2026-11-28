# Experiment 1: repairing the fixer's check

Branch `exp/check-repair`, 2026-11-28. Baseline: `docs/fixer-trajectory-report.md` (Experiments A–C, branch
`exp/fixer-trajectory`). Data: `results/check_eval.json`, labels `repair_gold_l4_qwen3_14b_v2`,
`repair_gold_false_rejects` and `repair.repair_v1`. Live page: `runs/check_eval/repair.html`.

## Summary

- Two rules, both using public information only, plus a four-state verdict.
- They raise the check's recall on real patches from **38% to 54%** and its precision from **45% to 54%**, with
  **no new wrong accepts**: 6 before, 6 after. The 17 discrimination patches stay 17 of 17 correct.
- **All of the gain comes from the unreached rule.** The environment rule changes no accept decision; it moves
  lines that can't judge a fix to *inconclusive*, and none of those 19 patches was officially resolved.
- **The 6 wrong accepts are untouched.** They need a different fix (Section 5).
- The fixer itself is unchanged. This experiment changes only how patches are judged.
- **Ablation (Section 6): the check is better without the reproduction tests.** Precision rises to 75% and recall
  to 69%, wrong accepts fall from 6 to 3, and C stays 17 of 17. The price is that 64 of the 114 patches become
  *inconclusive*.

## 1. What changed

In `autose/patch/check.py` and `Job.exclusions()` in `autose/patch/loop.py`:

| Change | Rule | Public signal |
|---|---|---|
| **Environment rule** | a bug line that fails *on the original code* with an environment error (missing file, module or option) can't judge a fix | the error type on the original snapshot |
| **Unreached rule** | a bug line that runs none of the located code on the original code can't judge a fix | one line-coverage run over Layer 3's located code |
| **Four-state verdict** (`check.verdict`) | `confirmed`: every judging line fixed, nothing broken. `partial`: some fixed. `inconclusive`: no judging line left. `not_fixed`: otherwise | the above |

The safeguards:
- **No judging line left means inconclusive, never confirmed.**
- A regression or a newly broken line is still `not_fixed`.
- A failure that appears only after the patch is never excused.
- The old rules (`check.confirmed`, `check.good_enough`) are kept, and the fixer still uses them.

Each rule was measured alone and together (`RULE_SETS` in `check_eval.py`).

## 2. Experiment A: gold patch, 49 bugs

| Check | Gold accepted | Partial | Inconclusive | Not fixed |
|---|--:|--:|--:|--:|
| Old (`confirmed`) | 8 | — | — | — |
| Four states only | 8 | 13 | 3 | 25 |
| + environment rule | 8 | 12 | 4 | 25 |
| + unreached rule | 11 | 10 | 4 | 24 |
| **Both rules** | **11** | 9 | 6 | 23 |

The 3 new gold accepts are sympy-18057, 21379 and 23262. In Experiment C these were blocked by one report line
the fix never reaches. A higher gold acceptance means little on its own; B and C below are the real test.

## 3. Experiment B: 114 graded patches, against the hidden tests

The old check, re-run (`check_eval --mode rejudge`), reproduces the verdict each run recorded on **114 of 114**
patches. So the comparison is like for like.

| Check | Right accepts | Wrong accepts | Wrong rejects | Right rejects | Precision | Recall |
|---|--:|--:|--:|--:|--:|--:|
| Old (as each run used it) | 5 | 6 | 8 | 95 | 45% | 38% |
| Four states only | 4 | 6 | 9 | 95 | 40% | 31% |
| + environment rule | 4 | 6 | 9 | 95 | 40% | 31% |
| + unreached rule | 7 | 6 | 6 | 95 | 54% | 54% |
| **Both rules** | **7** | **6** | **6** | **95** | **54%** | **54%** |

**Where the repaired check decides differently (4 patches):**

| Bug | Old | Repaired | Official | Change |
|---|---|---|---|---|
| sympy-18057 | not fixed | confirmed | resolved | better: an unreached report line no longer vetoes |
| sympy-21379 | not fixed | confirmed | resolved | better: same |
| sympy-23262 | not fixed | confirmed | resolved | better: same |
| sympy-23117 | fixed | **partial** | resolved | worse |

**Why sympy-23117 got worse.** The earlier run accepted it under the looser `good_enough` rule: one line fixed and
no line still raising the same error. The four-state verdict is strict like `confirmed`, so a patch that fixes
some lines is `partial`. "Four states only" loses this patch too, without any exclusion. That is the cost of a
strict `confirmed`.

**The repaired verdicts, split by the official result:**

| Repaired verdict | Officially resolved | Not resolved |
|---|--:|--:|
| confirmed | 7 | 6 |
| partial | 3 | 2 |
| inconclusive | 0 | 19 |
| not_fixed | 3 | 74 |

- **`partial` carries real information.** 3 of its 5 patches were officially correct. A fixer told "partial"
  knows it is close; under the old check it heard only "not fixed".
- **`inconclusive` hid no correct fix.** All 19 were officially wrong. Telling the fixer "this line can't judge
  your patch" rather than "not fixed" is the honest signal, and it costs nothing here.
- **`not_fixed` still contains 3 real fixes** (wrong rejects). These need the reproduction-test change, which is
  next (Section 5).

## 4. Experiment C: 17 discrimination patches

| Check | Right accepts | Wrong accepts | Wrong rejects | Right rejects |
|---|--:|--:|--:|--:|
| Old | 5 | 0 | 0 | 12 |
| Every repaired variant | 5 | 0 | 0 | 12 |

The repair keeps the check's perfect separation on the three sound bugs, including the near-identical cut-down
gold patches.

## 5. What it doesn't fix

- **The 6 wrong accepts: sympy-12454 and 18199 (in both runs), 17655 and 17139.** No exclusion rule can remove
  these, because the check accepts a patch whose judging lines really do pass. The tests are too weak to catch
  the patch's mistake. That is the reproduction-test problem: the bare `assert` tests, and tests that check too
  little of what the bug report says.
- **3 wrong rejects remain** (`not_fixed` but officially resolved). Experiment C found bare-`assert` repro tests
  that the real fix doesn't pass on these bugs.
- **The small numbers.** The gain is 3 patches on 114, and the patches aren't independent (Section 11 of the
  baseline report).

## 6. Ablation: the same check without the reproduction tests

**Why run it.** Across the 116 kept reproduction tests of the 49 bugs, **the gold patch passes only 38%**. No test
kind is reliable:
- Tests whose expected value comes from the bug report pass about 28% of the time.
- Hand-computed "variant" expectations pass 0–18%.
- Only weak tests (`is not None`, membership, "no exception") always pass, and those are the ones behind the
  wrong accepts.

Running sympy-13647's test by hand on a gold-patched copy confirmed that the *test* is wrong, not the harness:
the gold patch's matrix is correct, and the test asserts a wrong row and a flat list where sympy returns a nested
one.

**What was run.** Every check in Sections 2–4 was repeated with the reproduction tests removed, so only the bug
report's own lines judge a patch. Labels: `repair_gold_no_repro`, `repair.repair_no_repro` and
`repair.repair_no_repro_c`.

**Experiment B, 114 graded patches:**

| Check | Right accepts | Wrong accepts | Wrong rejects | Right rejects | Precision | Recall |
|---|--:|--:|--:|--:|--:|--:|
| Old, with repro tests | 5 | 6 | 8 | 95 | 45% | 38% |
| Repaired, with repro tests | 7 | 6 | 6 | 95 | 54% | 54% |
| Old, without repro tests | 6 | 4 | 7 | 97 | 60% | 46% |
| + environment rule only | 6 | 3 | 7 | 98 | 67% | 46% |
| + unreached rule only | 9 | 4 | 4 | 97 | 69% | 69% |
| **Repaired (both rules), without repro tests** | **9** | **3** | **4** | **98** | **75%** | **69%** |

| Repaired verdict, without repro tests | Officially resolved | Not resolved |
|---|--:|--:|
| confirmed | 9 | 3 |
| inconclusive | 3 | 61 |
| not_fixed | 1 | 37 |

**Experiment C, 17 patches:** still 17 of 17 correct (5 right accepts, 12 right rejects).

**Experiment A, gold patch on 49 bugs:**
- Accepted on 11, the same as with repro tests.
- Inconclusive on 26, up from 6.

**What it shows.**
- **The reproduction tests make the check worse.** Without them it accepts more real fixes (9 instead of 7) and
  fewer wrong ones (3 instead of 6), and it still separates the 17 discrimination patches perfectly.
- **Without repro tests, the environment rule pays off.** It removes one wrong accept that the unreached rule
  alone keeps.
- **The wrong accepts change.** Without repro tests, the check no longer wrongly accepts sympy-12454 and 18199
  (4 patches). They were accepted only because their weak repro tests passed; their reports have no line that
  shows the bug. One **new** wrong accept appears, sympy-15308, which a repro test had been catching. Remaining:
  15308, 17655 and 17139.
- **The cost is coverage.** 64 of the 114 patches, and 26 of the 49 gold patches, are inconclusive: their report
  has no line that can judge a fix. The check stays honest there (3 of the 64 were real fixes), but it tells the
  fixer nothing. Remaining wrong rejects: seaborn-3010 (`not_fixed`), and 13647, 20212, 24152 (inconclusive).

**So the reproduction tests' job changes.** The aim is to cover the bugs that are inconclusive without making the
check worse. A repro test should earn its place: it is worth adding only if it leaves the check at least as good
as without it on A, B and C. The bar is no longer "fails on the buggy code".

## 7. Next

1. **Reproduction-test change** (Section 6 sets the bar: a test must leave A, B and C at least as good as no test), scored the same way:
   - no bare `assert` (tests must report values)
   - stricter relevance
   - measured by recall and wrong accepts in B, A, and C
2. **Then wire the four-state verdict into the fixer.** Feedback would say *confirmed / partial / inconclusive /
   not fixed*, with the excluded lines named. Submission would be accepted on `confirmed`. That is when the
   official resolution rate can move. It is a fixer change, measured by a new 41-bug run plus hidden tests.

## Reproducing

```bash
git switch exp/check-repair
P=.venv/bin/python
$P -m autose.evaluation.check_eval --ids $(cat runs/trajectory_v2/ids.txt) --repro-from runs/trajectory_v2/out \
   --label repair_gold_l4_qwen3_14b_v2
$P -m autose.evaluation.check_eval --ids mwaskom__seaborn-3010 sympy__sympy-13647 sympy__sympy-14774 \
   sympy__sympy-18057 sympy__sympy-20212 sympy__sympy-21379 sympy__sympy-23262 sympy__sympy-24152 \
   --repro-from runs/archive/2026-11-28_qwen3_14b/workspaces --label repair_gold_false_rejects
$P -m autose.evaluation.check_eval --mode rejudge --discrimination provisional_3 --label repair_v1 \
   --repro-map l4_qwen3_14b=runs/archive/2026-11-28_qwen3_14b/workspaces l4_qwen3_14b_v2=runs/eval_qwen3_14b_v2/out
$P runs/check_eval/repair_monitor.py          # live page: runs/check_eval/repair.html
```
