# Architecture Decision Records (ADRs)

This directory records the key architectural and engineering decisions for **ReproAgent** (`autose/`).

> **Note on numbering:** Records `0001`–`0012` belong to earlier/upstream design records (`AutoSE-Labs/autose` and pre-rebuild development branches, e.g., `ADR 0010` referenced in `0013`) that are not stored in this worktree. Records `0013`–`0022` cover the final ReproAgent architecture.

| ADR | Title | Status | Area |
|---|---|---|---|
| [0013](0013-all-model-layers-on-the-gpu.md) | Every model runs fully on the GPU | accepted (2026-11-27) | Inference / Ollama |
| [0014](0014-enforce-the-fixing-invariants.md) | Enforce the fixing step's invariants | accepted (2026-11-28) | Layer 4 Fixer |
| [0015](0015-four-state-verdict-and-self-test-exclusions.md) | Four-state verdict and public-only exclusions for the fixer's self-test | accepted (2026-11-28) | Layer 4 Self-test |
| [0016](0016-disable-model-written-reproduction-tests.md) | Disable model-written reproduction tests by default | accepted (2026-11-28) | Reproduction / Self-test |
| [0017](0017-four-layer-pipeline-with-json-workspaces.md) | Four-layer decoupled pipeline with per-layer JSON workspaces | accepted (2026-11-27) | Pipeline Architecture |
| [0018](0018-leak-free-evaluation-and-official-docker-grading.md) | Leak-free benchmark split, per-layer evaluators, and official Docker grading | accepted (2026-11-27) | Evaluation & Benchmark |
| [0019](0019-ast-index-and-four-signal-retrieval-fusion.md) | AST entity index and four-signal reciprocal rank fusion | accepted (2026-11-27) | Layer 1 & Layer 2 |
| [0020](0020-sandboxed-execution-traces.md) | Sandboxed execution traces of bug-report examples | accepted (2026-11-27) | Execution Tracing |
| [0021](0021-harness-driven-checkpoints-and-context-guards.md) | Harness-driven Layer 3 checkpoints, entity snapping, and Ollama context/reasoning guards | accepted (2026-11-27) | Layer 3 Agents & LLM Client |
| [0022](0022-size-tiered-fixer-profiles-and-tool-calling-loop.md) | Size-tiered fixer profiles, validated in-memory edits, and tool-calling loop over candidate voting | accepted (2026-11-28) | Layer 4 Editing & Strategy |
