# ADR 0016: Disable model-written reproduction tests by default

Status: accepted (2026-11-28)

## Context

ReproAgent's original proposal and mid-term prototype (6 Nov 2026, `docs/project-overview.md`) followed a reproduce-first workflow: generate a test that reproduces the bug, require that test to fail on the buggy code, and use it to drive and verify the fix.

Scaling that design to real SWE-bench Lite repositories failed at two points:
1. **v1 reproduce-first gate (`v1/*` branches):** Requiring a valid reproduction test before fixing lost most bugs before the fixer ran. On 20 held-out bugs, the full reproduce-first pipeline resolved **1 of 20**, whereas letting the fixer skip the reproduction gate resolved **3 of 20**.
2. **Optional reproduction tests in Layer 4 (`autose/repro/write.py`):** Even after making reproduction optional and adding validation in Layer 4, evaluating 116 kept reproduction tests across 49 bugs (`docs/check-repair-experiment-1.md`, Section 6) showed that developers' gold patches passed only **38%** of them. Model-invented expected values were frequently wrong (passing 0–28% of the time), while weak assertions (`is not None`, membership, or no assertion) passed on wrong patches too.

An ablation on 114 graded patches compared the repaired check (`--verdict4`) with and without the reproduction tests (`docs/check-repair-experiment-1.md`), and a stricter generator (`repro --strict` in `autose/repro/strict.py`) was tested against a pre-registered acceptance gate (`docs/strict-tests-step2.md`).

## Decision

1. **Drop the reproduce-first gate:** `autose.repro` is decoupled from Layer 4 so fixing does not block on generating a reproduction test.
2. **Disable model-written reproduction tests in the final setup (`--no-repro`, `Profile.repro = False`):** Layer 4 judges candidate patches using only the bug report's own example lines and the edited modules' existing repository tests (`autose/patch/check.py`).
3. **Keep `repro --strict` (`autose/repro/strict.py`) off by default:** Although `with_values`, `kinds`, and `symptom` checks raised gold-patch pass rates on existing tests from 38% to 57%, running `repro --strict` across 75 bugs failed the pre-registered gate in `docs/strict-tests-step2.md`: it lowered recall from 69% to 62%, dropped gold acceptance from 11 to 10, and caused 2 wrong rejections on the 17-patch discrimination suite (`sympy-24066` and `sympy-18057`) by running model-invented inputs not stated in the bug report.

## Consequences

- Removing model-written reproduction tests from the repaired self-test raised precision from **54% to 75%**, recall from **54% to 69%**, and cut wrong accepts from **6 to 3** on 114 graded patches (`docs/check-repair-experiment-1.md`).
- The trade-off is coverage: without generated tests, 64 of 114 patches in Experiment B and 210 of 266 patched bugs in the 295-bug run became `inconclusive` (`can't tell`) when the bug report itself lacked a runnable judging line.
- `autose.repro` and `repro --strict` remain in the codebase behind explicit CLI flags so any earlier configuration remains reproducible and future test-generation rules (e.g., disallowing no-assert tests that invent new inputs) can be tested against the same gate.
