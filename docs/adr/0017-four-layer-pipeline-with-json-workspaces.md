# ADR 0017: Four-layer decoupled pipeline with per-layer JSON workspaces

Status: accepted (2026-11-27)

## Context

Earlier iterations (`v1/*`, `v2/*` in `docs/project-overview.md`) coupled search, program slicing, file blackboards, reproduction, and fixing inside a single pipeline driven largely by the model (`qwen3:8b`), achieving at most 1 of 20 resolved bugs on held-out issues. When a bug failed, it was difficult to isolate which stage failed or to re-run only downstream stages after fixing a bug in localization or patching.

## Decision

1. **Four independent pipeline layers (`autose/`):**
   - Layer 1 (`autose.repo_index`): builds the AST entity index and code graph (`repository_index.json`).
   - Layer 2 (`autose.retrieval`) + Trace (`autose.trace`): ranks entities from the bug report (`retrieval.json`) and records runtime execution traces (`trace.json`).
   - Layer 3 (`autose.agents`): runs bounded explorer, writer, and reviewer checkpoints (`agent_report.json`).
   - Layer 4 (`autose.patch`): edits only located functions and runs the self-test (`patch.diff`, `patch_report.json`).
2. **Deterministic Python control flow:** Python code controls stage order, turn/token budgets, fallback logic, and stopping criteria; the SLM is called only inside bounded Layer 3 checkpoints and Layer 4's tool loop.
3. **File-based per-bug interface (`workspaces/<instance_id>/`):** Each layer reads only the prior layers' JSON artifacts and writes its own JSON artifact (plus `--out <dir>` to keep experimental runs isolated from `workspaces/` and `--skip-existing` to resume).
4. **Opt-in behaviour flags, no separate config file:** All settings live in CLI flags, `autose/patch/profiles.py`, and two environment variables (`AUTOSE_TRACE_PYTHON`, `AUTOSE_LIVE`). New behaviour flags (`--enforce`, `--verdict4`, `--no-repro`, `--trace`, `--validate`) are opt-in so earlier experiments reproduce identically.

## Consequences

- Any layer can be re-run, swapped, or evaluated independently without re-running upstream LLM calls (for example, the 295-bug final run reused Layer 1–3 outputs on ~90 development bugs and re-ran only Layer 4 across `v2` and `v3`).
- Per-layer evaluators (`autose/evaluation/`) map directly to the JSON boundaries, letting us attribute failures to the exact layer that lost each bug.
- Each layer pays a small JSON serialization/deserialization step, and downstream layers depend on the schema of upstream JSON files (`schema_version` in `repository_index.json`).
