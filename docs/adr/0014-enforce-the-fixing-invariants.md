# 0014. Enforce the fixing step's invariants

Status: accepted (2026-11-28). The experiment below decides whether it becomes the default.

## Context

The qwen3:14b run on 84 bugs (label `l4_qwen3_14b`) fixed 12. In 41 of the unfixed bugs, the fixing
step (Layer 4) edited the right function but the change was wrong. This is the largest group in
`runs/eval_qwen3_14b/scores/failure_eval.json`.

The step already has the checks it needs:
- reproduction tests that fail on the buggy code (`autose/repro`)
- a run of the report's example and the module's existing tests after each change (`check.py`)
- a ranking of attempts (`check.score`)

None of these is enforced in the tool-call mode:
- `submit` is accepted whatever the last check said. 38 of the 41 were submitted unverified, and
  17 stopped after a single check.
- The model is asked for a plan, but it can edit before saying what is wrong.
- "Make the smallest change" is a prompt line, not a rule.
- `good_enough` accepts a fix when one bug line passes and no line still raises the same error. A
  line that now fails with a *different* error still counts as passing.

## Decision

The expectations become rules the harness enforces. They are switched on by `Profile.enforce`
(`--enforce` on `autose.patch`, `--validate` on `autose.repro`). Both are off by default, so the
earlier run can be reproduced exactly.

1. **Validated, frozen bug tests** (`repro/write.py`, `--validate`). A test that passes the
   existing gate must also be about the reported bug. That means it does one of these:
   - runs Layer 3's located code
   - fails inside a located file
   - raises the error the report names

   Rejected tests are sent back with the reason, and replacements are asked for. This repeats until
   2 tests are kept or 3 rounds are used. Each kept test gets a fingerprint, and the fixing step
   drops any test whose text no longer matches it.

   The tests are held by the harness, as strings it runs. The model's edit tools reach only
   located, non-test repository functions, so it cannot change or weaken them.
2. **A root cause before editing** (`state_cause`). The model must state four things before any
   edit is accepted:
   - the function
   - the observed behaviour
   - the expected behaviour
   - the cause, with its evidence

   This is a hypothesis: it can be restated when a check shows it was wrong.
3. **Proportionate edits.** An edit is refused unless it carries a `justification` when it changes:
   - more than half of a function's *original* lines (measured cumulatively, so many small edits
     add up),
   - and at least 6 of them,
   - in a function of at least 8 lines.

   This is a ratio against the function, not a line limit. A large change is allowed when the
   model says why the stated cause needs it.
4. **No submit before a confirmed fix.** `check.confirmed` requires all of these:
   - *every* line that showed the bug on the original code (report lines and validated tests) now
     runs with no wrong result
   - nothing that worked is newly broken
   - no existing test regressed

   Until then `submit` is refused while turns remain. When the original code shows no bug line,
   there is nothing to confirm and `submit` is allowed.
5. **The best attempt, not the last.** When the turns run out, the attempt ranked highest by
   `check.strict_score` is kept: a confirmed fix first, then no regressions, nothing newly broken,
   and the most bug lines fixed.

The benchmark's hidden tests (FAIL_TO_PASS / PASS_TO_PASS) stay out of the fixing step. They are
read only by the evaluator. Using them while fixing would tune the patch to the answer key, and the
score would no longer measure the system.

## Experiment

Only the 41 wrong-fix bugs are rerun (`runs/eval_qwen3_14b/ids_wrongfix.txt`), under the new label
`l4_qwen3_14b_v2`. These are kept the same as the original run:
- the model (qwen3:14b)
- the profile (slm14) and its turn budget (18)
- the Layer 1–3 outputs and the trace

Only the reproduction tests (`--validate`) and the fixing step (`--enforce`) run again. Outputs go to
`runs/eval_qwen3_14b_v2/out/`, so `workspaces/` and the `l4_qwen3_14b` results are untouched.

The comparison is reported per bug and split by the original failure:
- no failing test fixed (36)
- some fixed (4)
- fix broke other tests (1)

It records:
- bugs fixed
- attempts per bug
- refused submits, edits without a stated cause and refused large edits
- tests rejected, by reason
- regressions
- runs that used up the turns
- patch size

This measures the change on the wrong-fix subset, not overall SWE-bench performance. The model
samples at temperature above 0 on retries, so part of any difference is run-to-run noise.

## Consequences

- Fixing takes longer: refused submits use the remaining turns. The turn budget is unchanged.
- A dry run of the relevance rule on the original run's kept tests for these 41 bugs accepted 97
  of 103, and left 2 bugs without a related test. So most of the original tests were valid: the
  main gap was unconfirmed submits, not bad tests.
- When Layer 3 located the wrong code, the relevance rule can reject correct tests. Those bugs are
  lost earlier in the pipeline either way.
- The JSON edit mode (slm4) is unchanged. `enforce` applies to the tool-call mode only.
