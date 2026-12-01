# ADR 0021: Harness-driven Layer 3 checkpoints, entity snapping, and Ollama context/reasoning guards

Status: accepted (2026-11-27)

## Context

In `context-engineering-v2`, localization is driven by a free-running ReAct agent with up to 100 steps and an LLM history-compression call. When ported directly to a local small model (`qwen3:4b` in an 8K context window), three failure modes appeared (`autose/agents/pipeline.py`, `autose/agents/llm.py`):
1. **Loop drift:** Small models lose track in long free-running loops, repeat tool calls, or stop early without visiting rival functions in the same file.
2. **Hallucinated or malformed entity names:** Models invent file paths, drop class prefixes, or fail to emit valid JSON problem locations.
3. **Silent prompt truncation and hidden reasoning bloat:** Ollama does not reject prompts exceeding `num_ctx`; instead it silently drops tokens from the *beginning* of the prompt (where the system prompt and bug report live—Layer 3 runs hit 8185/8192 tokens). Even with `think=False`, `qwen3` models can emit `<think>...</think>` blocks that consume output budget and pollute subsequent turns if kept in history.

## Decision

1. **Harness-driven sequential checkpoints (`autose/agents/pipeline.py`):**
   - Replace the 100-step ReAct loop with bounded stages and fixed tool budgets (`BUDGET = {"cp1": 4, "cp23": 3, "cp4": 3, "reviewer": 3}`): explorer checkpoints (1–3), writer (4–5), and reviewer.
   - Start exploration from Layer 2's top candidates, `report_leads` extracted from error lines/tracebacks, the primary file's outline, and execution trace hits; inject rival nearby functions (`rivals()`) directly via `harness_code()` rather than relying on the model to read them.
   - Pass only closing notes between stages instead of full trajectories.
2. **Constrained schemas and entity snapping (`choose_primary`, `choose_edit`, `snap_locations`):**
   - Enforce Ollama structured output (`REPORT_SCHEMA`, `REVIEW_SCHEMA`, `PL_SCHEMA`) and enum-constrained selection lists so primary/edit picks come only from real non-test candidate IDs.
   - Snap model-written names back to real Layer 1 index entities via `snap_locations()`, falling back to the top Layer 2 candidate if no valid primary is named and recording the fallback.
3. **Pre-flight context and reasoning guards (`LLM.chat`, `fit`, `strip_reasoning` in `autose/agents/llm.py`):**
   - Estimate token usage conservatively (`CHARS_PER_TOKEN = 3.0`, `SAFETY_TOKENS = 64`) before every Ollama call; when the prompt + answer budget exceeds `num_ctx`, shorten middle messages (oldest tool outputs first) while keeping the system prompt, initial task, and latest two turns intact, and track `overflow_risk`, `shrunk`, and `trimmed`.
   - Strip `<think>...</think>` blocks via `strip_reasoning()` so hidden reasoning never enters conversation history.
   - Bind `OLLAMA` to `"http://127.0.0.1:11434"` rather than `"localhost"` to avoid 2-second Windows IPv6 resolution delays.

## Consequences

- On the 84-bug development set, Layer 3 agents raised localization accuracy from retrieval top-1 (**52.4%** file, **21.0%** function) to **73.8%** right file and **60.5%** right function (`paper/draft.md`).
- In the 295-bug final run (`qwen3:14b`), the context guard prevented silent overflow on **35 of 295 bugs (11.9%)**, averaging 17.7 calls and 48.3 s per freshly traced/located bug.
- Because the model only sees top candidates, file outlines, and `N_RIVALS = 3` nearby methods unless it searches further, bugs in unindexed code or distant callers not ranked by Layer 2/Trace remain harder to reach.
