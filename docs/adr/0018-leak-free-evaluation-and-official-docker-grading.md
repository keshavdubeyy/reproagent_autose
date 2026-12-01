# ADR 0018: Leak-free benchmark split, per-layer evaluators, and official Docker grading

Status: accepted (2026-11-27)

## Context

Benchmarking an autonomous repair harness on SWE-bench Lite introduces two validity risks:
1. **Answer-key leakage:** Repository git history contains fix commits, and refined bug reports (`brsr_data` / MiniMax-2.5 ExploreSpec) include a `RootCause` field written with knowledge of the problem, plus `Title` and `Description` written by the refining agent.
2. **Grading divergence and environment drift:** Rebuilding 300 historical Python/conda environments by hand is slow and error-prone, and calling `swebench.run_instance` on Windows writes `eval.sh` with CRLF line endings that fail inside Linux containers (`autose/evaluation/evaluator.py`). Moreover, grading only end-to-end resolution hides *where* unresolved bugs are lost.

## Decision

1. **Strict public/private separation (`scripts/build_benchmark.py`):**
   - `benchmarks/swe_bench_lite/public/` contains only `bug_reports.json` (the original GitHub issue text as `Description`, plus `StepsToReproduce`, `ExpectedBehavior`, and `ObservedBehavior`, explicitly dropping `Title`, refined `Description`, and `RootCause`) and `code/<instance_id>/` exported via `git archive` with no `.git` history (recording commit metadata only in `.autose_snapshot`).
   - `benchmarks/swe_bench_lite/private/` holds `test_specs.json` (`FAIL_TO_PASS`, `PASS_TO_PASS`, `test_patch`, `gold_patch`, `hints_text`), bare git clones, and `swebench_harness.json`. No pipeline package (`repo_index`, `retrieval`, `trace`, `agents`, `repro`, `patch`) reads `private/`.
2. **Pre-run benchmark validation (`autose.evaluation.validate`):** Check every instance by verifying `FAIL_TO_PASS` fails on the buggy snapshot and passes with the gold patch; restrict official end-to-end counts to the **295** validated instances out of 300.
3. **Official SWE-bench grading via a custom container runner (`autose/evaluation/evaluator.py`):** Reuse the official prebuilt SWE-bench Docker images, `make_test_spec`, log parsers, `get_eval_report`, and patch-application fallback order (`APPLY_CMDS`), while copying files via `put_file` as raw UTF-8 bytes in tar archives to prevent CRLF corruption.
4. **Per-layer evaluators (`autose/evaluation/`):** Maintain dedicated evaluators (`layer1_eval`, `layer2_eval`, `trace_eval`, `layer3_eval`, `layer4_eval`, `failure_eval`, `candidates_eval`, `check_eval`, `adjusted_eval`) as the only code allowed to read `private/`. Report `adjusted_eval` separately and never include it in the official resolved score.

## Consequences

- Published resolution numbers (49/295 = 16.6%, or 49/300 = 16.3% counting the 5 invalid instances as unresolved) match official SWE-bench grading semantics with zero answer-key leakage.
- `failure_eval` and `check_eval` directly exposed the real bottlenecks—shifting work from localization (v1) to patch writing (52-bug 4B run) and then to self-test repair (114-patch study).
- The evaluator depends on local Docker availability and pulling per-instance SWE-bench images (~66.3 s per bug on average in the 295-bug run).
