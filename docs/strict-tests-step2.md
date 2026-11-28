# Step 2: strict reproduction tests (stopped at the gate)

Branch `exp/check-repair` (code `9200e0a`), 2026-11-28. Chain `runs/strict_v4/run.sh`; live page
`runs/strict_v4/index.html`; gate `runs/strict_v4/gate.py` (criteria fixed before the run); results in
`results/check_eval.json` (`strict_gold`, `repair.strict_v4`).

## What was tried

`repro --strict` (autose/repro/strict.py):
- asserts only values the bug report states
- every assert shows its values when it fails
- no weak checks
- a test is kept only if it fails on the buggy code the way the report describes

On the existing tests these rules raised the gold patch's pass rate from 38% to 57%.

New tests were written for the 75 bugs of Experiments A–C:
- **35 bugs** got at least one kept test (72 tests in all).
- Main reasons for rejecting a test:

| Rejection reason | Tests |
|---|--:|
| passes on the buggy code | 316 |
| fails, but not the way the report describes | 159 |
| fails in the test's own code | 73 |
| asserts a value the report doesn't state | 38 |

## Result (repaired check, both rules)

| | Old repro tests | No repro tests | **Strict tests** |
|---|--:|--:|--:|
| B right / **wrong accepts** / wrong rejects | 7 / 6 / 6 | 9 / 3 / 4 | 8 / **2** / 5 |
| B precision / recall | 54% / 54% | 75% / 69% | **80%** / 62% |
| B "can't tell" (of 114) | 19 | 64 | **52** |
| C wrong accepts / wrong rejects (17) | 0 / 0 | 0 / 0 | 0 / **2** |
| A gold accepted (49) | 11 | 11 | 10 |

**Gate: FAIL.**
- Passed: fewer wrong accepts, and fewer "can't tell".
- Failed: lower recall, and 2 wrong rejects in C.

The fixer run was skipped.

## Why

The wrong rejects (sympy-24066 in B and C, and sympy-18057) come from tests that **run inputs the report never
mentions**. For example, 24066's `log(100 + expr)` test is a no-assert test on a new expression, and the gold
patch fails it as well. The strict rules block invented *expected values* but not invented *inputs*.

## Next

Add one rule: **a test without an assert must be the report's own code.** Then re-filter the existing strict
tests (no new test writing), and re-run the offline checks and the gate with the same criteria.
