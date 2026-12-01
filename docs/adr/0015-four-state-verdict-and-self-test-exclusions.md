# ADR 0015: Four-state verdict and public-only exclusions for the fixer's self-test

Status: accepted (2026-11-28)

## Context

Even after enforcing the fixer's invariants in [ADR 0014](0014-enforce-the-fixing-invariants.md), the `qwen3:14b` fixer (`l4_qwen3_14b_v2`) struggled on the 41 hard bugs (`docs/fixer-trajectory-report.md`). Measuring the fixer's own self-test (`autose/patch/check.py`) against developers' gold patches and 114 patches graded by the official hidden tests (`docs/check-repair-experiment-1.md`) showed that the checker itself was broken:

- On 41 bugs, the old `check.confirmed` accepted the developers' gold patch on only 8 bugs.
- On 114 graded patches, precision of a "fixed" verdict was **45%** (5 right accepts, 6 wrong accepts) and recall was **38%** (5 of 13 real fixes recognised).
- A binary pass/fail check could not distinguish "the patch broke something", "some lines work now", and "no report line can judge this fix". In 43 of 47 inspected cases, a failed check led to no progress on the next turn.

Two public failure modes caused false rejections on valid patches:
1. A report line failed *on the original code* due to an environment issue (missing module, file, or option) before reaching the buggy logic.
2. A report line never executed any of Layer 3's located code on the original snapshot, so a patch in the located functions could never affect its outcome.

## Decision

When `--verdict4` is enabled (`Profile.verdict4` in `autose/patch/profiles.py`, off by default to preserve reproducibility of earlier runs):

1. **Public-only exclusions (`check.exclusions` and `Job.exclusions()` in `autose/patch/loop.py`).** Using evidence from the *original* snapshot only:
   - **Environment rule:** exclude any failing report line whose error starts with `ENV_ERRORS` (`OptionError`, `FileNotFoundError`, `ModuleNotFoundError`, `ImportError`, `PermissionError`).
   - **Unreached rule:** run `check.line_run()` over Layer 3's located line ranges and exclude any failing report line that executes none of the located code.
   - Any failure that appears only after the patch is never excused.
2. **Four-state verdict (`check.verdict`).** Over the remaining judging bug lines:
   - `confirmed`: every judging line is fixed, and nothing broke or regressed.
   - `partial`: some judging lines are fixed, not all, and nothing broke or regressed.
   - `inconclusive`: no judging line remains (the fixer is told `CAN'T TELL`, and excluded lines are named via `check.excluded_note`).
   - `not_fixed`: an existing test regressed, a working line newly broke, or no judging line was fixed.
3. **Honest submission and ranking (`check.verdict_score`).**
   - `submit` is accepted when `verdict` is `confirmed`, or when `verdict` is `inconclusive` (once checked) so the fixer does not spin against an uninformative signal.
   - Attempts are ranked by `verdict_score` (`confirmed > partial > inconclusive > not_fixed`, then fewer regressions/broken lines, then more judging lines fixed).

## Consequences

- On the 114 graded patches (`docs/check-repair-experiment-1.md`, combined with `--no-repro` per [ADR 0016](0016-disable-model-written-reproduction-tests.md)), self-test precision rose from **45% to 75%** and recall from **38% to 69%**, while wrong accepts fell from **6 to 3** and the 17 discrimination patches stayed **17/17** correct.
- On the 41 hard bugs (`docs/fixer-v3-step1.md`, `l4_qwen3_14b_v3` vs `v2`), resolved bugs went from 1 to 2, wrong hand-ins fell from 3 to 1, and turns used dropped from 688 to 539.
- Exposing `inconclusive` surfaced the main remaining bottleneck: on **210 of 266** patched bugs (79%) in the final 295-bug run, no report line could judge the fix, leaving the fixer without test feedback (`paper/draft.md`).
