# ADR 0020: Sandboxed execution traces of bug-report examples

Status: accepted (2026-11-27)

## Context

Text-based retrieval and agent search depend on how a bug report is phrased: users often omit internal function names, rename variables, or describe symptoms without naming the implementation module. However, `StepsToReproduce` in SWE-bench Lite reports often contain short runnable Python snippets. Running those snippets directly on the buggy snapshot reveals which repository functions actually execute and where exceptions originate, independent of report wording.

Running arbitrary issue-report snippets safely requires isolating them from the host environment, separating generic import/setup calls from bug-specific calls, and matching each project's pinned dependencies across 12 repositories.

## Decision

1. **Statement extraction and isolated execution (`autose/trace/snippets.py`, `runner.py`, `child.py`):**
   - Extract executable statements from the bug report and run them in a separate child process (`child.py`) with a cleared environment, scratch working directory, `DEADLINE = 60` s timeout, and network disabled.
   - Map executed frames back to Layer 1 index entity IDs.
2. **Baseline subtraction (`REPOS[repo]["baseline"]` in `autose/trace/runner.py`):**
   - Execute a trivial library baseline first in the same process so generic startup/formatting/plotting calls can be flagged and separated from bug-specific calls.
3. **Hybrid local/Docker trace environments (`REPOS` in `autose/trace/runner.py`):**
   - Use local virtual environments under `envs/` (`trace-sympy`, `trace-seaborn`, `trace-flask20`, `trace-flask23`, overridable via `AUTOSE_TRACE_PYTHON`) for `sympy`, `seaborn`, and `flask`, pinned to match SWE-bench's testbed dependencies.
   - Run the remaining 9 projects (`django`, `matplotlib`, `scikit-learn`, `pytest`, `sphinx`, `astropy`, `requests`, `pylint`, `xarray`) inside each bug's prebuilt SWE-bench Docker image using `DOCKER_PYTHON = "/opt/miniconda3/envs/testbed/bin/python"` and only the public `/testbed` repository (never hidden `eval_script` tests).
4. **Consume traces as evidence in retrieval and localization:**
   - Pass trace results (`trace.json`) into Layer 3 agents (`autose/agents/`) and optionally restrict Layer 2 retrieval via `Retriever.retrieve(..., restrict=...)` (`--trace`).

## Consequences

- On traced bugs in the 84-bug development set, a developers' fixed function ran during the trace for **72.6%** of bugs (`README.md`, `paper/draft.md`).
- Tracing averages **1.2 s** per bug once local environments or Docker images are available.
- Version/dependency mismatches between local trace environments and a specific snapshot can cause pre-bug environment failures (e.g., `mwaskom__seaborn-2848` hitting pandas `OptionError` before reaching the bug), which motivated the environment exclusion rule in [ADR 0015](0015-four-state-verdict-and-self-test-exclusions.md).
