# ADR 0013: Every model runs fully on the GPU

Status: accepted (27 Nov 2026)

## Context
Runs moved from the laptop in ADR 0010 to a desktop with one RTX 3090 Ti (24 GB). Two places left the
GPU/CPU split to Ollama:
- the retrieval embedder (`nomic-embed-text`, `autose/retrieval/semantic.py`) sent no `num_gpu`;
- the `slm8` and `slm14` patch profiles had `num_gpu=None`.

On the first qwen3:14b run, Ollama 0.20 placed the embedder at 0 of 13 layers on the GPU. One batch of
32 texts took about 2 minutes on the CPU, so embedding sympy's snapshots would have taken days. The chat
models and the embedder all fit in 24 GB: qwen3:14b at 16K context is about 12 GB, and the embedder is
0.6 GB.

## Decision
- The embedder sends `options.num_gpu = 99` with every request.
- `slm8` and `slm14` use `num_gpu = 99`, like `slm4` and the `LLM` default. The agents and repro stages
  already used that default.
- `None` stays available as a profile override for models that do not fit in GPU memory.

## Consequences
- Run time and results no longer depend on how Ollama splits a model between the GPU and the CPU.
- If a model does not fit, Ollama fails to load it instead of quietly running slowly. The fix is a smaller
  model, a smaller `num_ctx` or `num_gpu=None`, chosen on purpose.
- `ollama ps` should show `100% GPU` during a run. The progress page in `runs/eval_qwen3_14b/` shows the
  same.
