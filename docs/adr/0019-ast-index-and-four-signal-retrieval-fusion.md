# ADR 0019: AST entity index and four-signal reciprocal rank fusion

Status: accepted (2026-11-27)

## Context

In large repositories such as `django` or `sympy` (thousands of functions across hundreds of files), a small model cannot browse the filesystem blindly within an 8K–16K context window, and no single retrieval signal reliably surfaces the faulty entity on its own. On the 84-bug development set (`README.md`, `paper/draft.md`):
- Code-graph walk alone achieved **8.6%** hit@10
- Report name mentions alone achieved **32.1%** hit@10
- BM25 lexical matching alone achieved **34.6%** hit@10
- Dense embeddings (`nomic-embed-text`) alone achieved **50.6%** hit@10

## Decision

1. **Structural AST index without duplicated source (`autose/repo_index/build.py`, `cev2_graph.py`, `tests_detect.py`):**
   - Parse every Python file with `ast` into classes, methods, and functions with `path/to/file.py:Class.method` IDs, line ranges, and relationships (`contains`, `imports`, `invokes`, `inherits`).
   - Tag test files, classes, and functions (`is_test`) so downstream retrieval, localization, and editing exclude test code.
   - Store metadata and spans rather than duplicating source code inside `repository_index.json`; readers load source slices directly from the snapshot.
2. **Four-signal reciprocal rank fusion (`autose/retrieval/retrieve.py`):**
   - Compute four ranked lists over non-test entities: `mentions` (`autose/retrieval/mentions.py`), `bm25` (`autose/retrieval/lexical.py`), `graph` expansion from the top `SEEDS_PER_SOURCE = 5` mention and BM25 seeds (`autose/retrieval/graph.py`), and `embedding` via `nomic-embed-text` (`autose/retrieval/semantic.py`).
   - Fuse ranks via reciprocal rank fusion with `RRF_K = 60` and weights `{"mentions": 1.0, "bm25": 1.0, "graph": 0.5, "embedding": 3.0}` (the 3.0 embedding weight raised 84-bug function hit@10 from 0.44 to 0.51).
   - Bound embedding cost per query by scoring a candidate pool (`POOL_MAX = 300`) consisting of prior signal hits plus all entities from the top `POOL_FILES = 5` files, with per-repository embedding caching.
   - Rank files by summing the top 3 entity scores per file.

## Consequences

- Layer 1 covers **93.7%** of gold-patch changed lines inside indexed entities on the 84-bug development set (the remaining 6.3%, such as module-level statements outside functions/classes, form a known recall ceiling).
- Fusing all four signals raised function hit@10 to **51.9%** and file hit@5 to **73.8%**, while keeping retrieval wall time to **2.1 s** per bug once embeddings are cached (`paper/draft.md`).
- Embedding weight (`3.0`) was tuned on the 84-bug `sympy`/`seaborn`/`flask` subset; it remains a single constant in `SOURCE_WEIGHT` for future re-tuning across all 12 projects.
