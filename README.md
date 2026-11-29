<div align="center">

# Autose

**Autonomous bug fixing with a local small language model**

Give it a bug report and a Python repository. It finds the faulty code, writes a patch and checks it, using only a
model running on your own GPU.

![Python](https://img.shields.io/badge/python-3.11%20%7C%203.12-3776AB?logo=python&logoColor=white)
![Local LLM](https://img.shields.io/badge/LLM-local%20via%20Ollama-000000?logo=ollama&logoColor=white)
![Model](https://img.shields.io/badge/model-qwen3%3A14b-6f42c1)
![Benchmark](https://img.shields.io/badge/benchmark-SWE--bench%20Lite-orange)
![Resolved](https://img.shields.io/badge/resolved-49%2F295%20%2816.6%25%29-2ea44f)
![Grading](https://img.shields.io/badge/grading-official%20SWE--bench%20in%20Docker-2496ED?logo=docker&logoColor=white)

[How it works](#how-it-works) · [Results](#results) · [Quick start](#quick-start) ·
[Evaluation](#evaluation) · [Limitations](#limitations)

</div>

---

## At a glance

| **49 / 295** | **75%** | **100% local** |
|:--:|:--:|:--:|
| SWE-bench Lite bugs resolved, graded by the official hidden tests | of the fixer's "fixed" verdicts are right (up from 45%) | no hosted AI: every model runs in Ollama on one 24 GB GPU |

**The question this project asks:** *how much of a small model's weakness can a well-designed harness make up for?*

Autose answers it with three ideas:

| Idea | In practice |
|---|---|
| **The harness drives, the model fills narrow roles** | Deterministic Python decides the order of steps, the budgets and when to stop. The model only explores, reports, reviews and edits. |
| **Execution over text** | The bug report's own example is actually run, both to find the code and to judge a fix. |
| **Rules, not advice** | "State the cause first", "keep edits small" and "don't submit unverified" are enforced, not just written in the prompt. |

> Course project for **Autonomous Software Engineering (AutoSE)**, *Build Your Own Harness*.
> Team: Keshav Dubey, Rishabh Singh, Aasritha Kalluri. The brief is in
> [docs/course/project-brief.md](docs/course/project-brief.md).

---

## How it works

Four layers, each a separate step. Each one writes a JSON file per bug to `workspaces/<instance_id>/`, which the
next layer reads, so any layer can be re-run, evaluated or swapped out on its own.

```mermaid
flowchart LR
    BR(["Bug report"]):::input
    CODE(["Repository at<br/>the buggy commit"]):::input

    subgraph FIND["Find the faulty code"]
        direction LR
        L1["<b>1 · Index</b><br/>AST entities<br/>+ code graph"]:::step
        L2["<b>2 · Retrieve</b><br/>mentions · BM25<br/>graph · embeddings"]:::step
        TR["<b>Trace</b><br/>run the report's<br/>example in a sandbox"]:::step
        L3["<b>3 · Locate</b><br/>explorer, report<br/>and reviewer agents"]:::step
    end

    subgraph FIX["Fix it"]
        L4["<b>4 · Fix</b><br/>tool-calling loop<br/>with a self-test"]:::fix
    end

    EV["<b>Evaluator</b><br/>SWE-bench<br/>hidden tests"]:::eval

    CODE --> L1 --> L2 --> L3
    BR --> L2
    L1 --> TR --> L3
    L3 -->|problem location| L4 -->|patch.diff| EV

    classDef input fill:#dbeafe,stroke:#2563eb,stroke-width:2px,color:#0b1f44
    classDef step fill:#f1f5f9,stroke:#475569,stroke-width:1.5px,color:#0f172a
    classDef fix fill:#dcfce7,stroke:#16a34a,stroke-width:2px,color:#052e16
    classDef eval fill:#fef3c7,stroke:#d97706,stroke-width:2px,color:#451a03
    style FIND fill:#f8fafc,stroke:#94a3b8,color:#0f172a
    style FIX fill:#f0fdf4,stroke:#86efac,color:#052e16
```

| # | Layer | What it does | Writes |
|:--:|---|---|---|
| 1 | **Index** · [`repo_index/`](autose/repo_index/) | Parses every class, function and method, and how they relate (calls, inheritance, imports). Tags test code. | `repository_index.json` |
| 2 | **Retrieve** · [`retrieval/`](autose/retrieval/) | Ranks code for the report by fusing four signals: names the report mentions, BM25, a graph walk and `nomic-embed-text` embeddings. | `retrieval.json` |
| – | **Trace** · [`trace/`](autose/trace/) | Runs the report's example code (with no network) and records which functions actually ran and where it crashed. | `trace.json` |
| 3 | **Locate** · [`agents/`](autose/agents/) | An explorer agent reads code with tools (`get_code`, `search_codebase`, `get_subgraph`, …). A writer and a reviewer turn its findings into a checked problem location. | `agent_report.json` |
| 4 | **Fix** · [`patch/`](autose/patch/) | The model edits only the located functions, runs a self-test and submits when the self-test confirms the fix. | `patch.diff` |
| ✓ | **Evaluate** · [`evaluation/`](autose/evaluation/) | Grades the patch with SWE-bench's own hidden tests, in each bug's official Docker image. | `results/*.json` |

### Inside the fixer (layer 4)

The fixer is a tool-calling loop. With `--enforce --verdict4` (the final setup), the harness, not the model,
decides when an edit or a submit is allowed ([ADR 0014](docs/adr/0014-enforce-the-fixing-invariants.md)).

```mermaid
flowchart TD
    START(["Located functions + bug report"]):::input --> CAUSE

    CAUSE["<b>state_cause</b><br/>function · observed · expected<br/>cause + evidence"]:::step
    CAUSE --> EDIT{"<b>edit</b><br/>replace or<br/>write_function"}:::step
    EDIT -->|"rewrites over half the function<br/>without a justification"| REFUSE["refused"]:::bad
    REFUSE --> EDIT
    EDIT --> CHECK["<b>run_check</b><br/>report's example + module's tests<br/>on original and patched code"]:::step
    CHECK --> VERDICT{"four-state<br/>verdict"}:::step
    VERDICT -->|"fixed"| SUBMIT(["<b>submit</b>"]):::good
    VERDICT -->|"partly fixed · can't tell · not fixed"| CAUSE
    VERDICT -.->|"turns run out"| BEST(["keep the best-ranked attempt"]):::eval

    classDef input fill:#dbeafe,stroke:#2563eb,stroke-width:2px,color:#0b1f44
    classDef step fill:#f1f5f9,stroke:#475569,stroke-width:1.5px,color:#0f172a
    classDef good fill:#dcfce7,stroke:#16a34a,stroke-width:2px,color:#052e16
    classDef bad fill:#fee2e2,stroke:#dc2626,stroke-width:2px,color:#450a0a
    classDef eval fill:#fef3c7,stroke:#d97706,stroke-width:2px,color:#451a03
```

| Rule | Why |
|---|---|
| **Cause before edit.** No edit is accepted until a root-cause hypothesis is stated. | Stops "try random edits until something passes". |
| **Proportionate edits.** Rewriting more than half a function needs a justification. | Small models tend to rewrite whole functions and break other behaviour. |
| **No unconfirmed submit.** `submit` is refused while the self-test hasn't confirmed the fix and turns remain. | In the earlier run, 38 of 41 wrong fixes were submitted unverified. |
| **Best, not last.** When turns run out, the highest-ranked attempt is kept. | A later attempt is often worse than an earlier one. |
| **Honest verdict.** Report lines that fail for environment reasons, or never reach the located code, are excluded and named. | Otherwise the check rejects correct fixes it cannot judge. |

### What the pipeline can and cannot see

The answer key never reaches the pipeline. Only the evaluator reads it.

```mermaid
flowchart LR
    subgraph PUB["Public: the pipeline sees"]
        A["bug report<br/>issue text, steps,<br/>expected, observed"]:::pub
        B["code snapshot<br/>no git history"]:::pub
    end
    subgraph PRIV["Private: only the evaluator sees"]
        C["developers' fix<br/>gold patch"]:::priv
        D["hidden tests<br/>FAIL_TO_PASS<br/>PASS_TO_PASS"]:::priv
    end
    PUB --> P["<b>Autose pipeline</b>"]:::step -->|patch.diff| E["<b>Evaluator</b>"]:::eval
    PRIV --> E

    classDef pub fill:#dbeafe,stroke:#2563eb,stroke-width:1.5px,color:#0b1f44
    classDef priv fill:#fee2e2,stroke:#dc2626,stroke-width:1.5px,color:#450a0a
    classDef step fill:#f1f5f9,stroke:#475569,stroke-width:2px,color:#0f172a
    classDef eval fill:#fef3c7,stroke:#d97706,stroke-width:2px,color:#451a03
    style PUB fill:#eff6ff,stroke:#93c5fd,color:#0b1f44
    style PRIV fill:#fef2f2,stroke:#fca5a5,color:#450a0a
```

The report's `RootCause` field, which would give away the answer, is removed when the benchmark is built.

---

## Results

All numbers are graded against ground truth the pipeline never sees. Metrics are in [results/](results/), and full
run outputs (patches, fixer trajectories, logs) are in [runs/](runs/).

### End to end on SWE-bench Lite

| Run | Bugs | Resolved | |
|---|--:|--:|---|
| `qwen3:14b`, final setup, all valid bugs | 295 | **49** | `███▎░░░░░░░░░░░░░░░░` 16.6% |
| `qwen3:14b`, 84-bug development set | 84 | 12 | `██▉░░░░░░░░░░░░░░░░░` 14.3% |

The 295-bug run uses `--enforce --verdict4 --no-repro`. Its script, logs and per-bug outputs are in
[runs/eval_300/](runs/eval_300/). Source: `results/layer4_eval.json`.

### Locating the bug (84-bug development set)

**Each retrieval signal alone vs. fused:** how often a fixed function is in the top 10.

| Signal | Hit@10 | |
|---|--:|---|
| Code-graph walk | 8.6% | `██░░░░░░░░░░░░░░░░░░` |
| Names mentioned in the report | 32.1% | `██████░░░░░░░░░░░░░░` |
| BM25 | 34.6% | `███████░░░░░░░░░░░░░` |
| Embeddings (`nomic-embed-text`) | 50.6% | `██████████░░░░░░░░░░` |
| **Fused** | **51.9%** | `██████████░░░░░░░░░░` |

**What the agents add on top of retrieval:**

| | Retrieval's top 1 | **Layer 3 agents** |
|---|---|---|
| Right file | `██████████░░░░░░░░░░` 52.4% | `███████████████░░░░░` **73.8%** |
| Right function | `████░░░░░░░░░░░░░░░░` 21.0% | `████████████░░░░░░░░` **60.5%** |

The **execution trace** ran a fixed function for 72.6% of the traced bugs. That is evidence which doesn't depend on
how the report is worded.

### Repairing the fixer's self-test (the final contribution)

The fixer can only improve if its self-test tells it the truth. Measured on 114 real patches graded by the hidden
tests:

| | v2 | **v3 (final)** |
|---|---|---|
| **Precision:** a "fixed" verdict is right | `█████████░░░░░░░░░░░` 45% | `███████████████░░░░░` **75%** |
| **Recall:** real fixes recognised | `████████░░░░░░░░░░░░` 38% | `██████████████░░░░░░` **69%** |
| **Wrong accepts** | `■■■■■■` 6 | `■■■` **3** |

On the 41 hard bugs that the first 14B run failed, v3 fixed 2 (v2 fixed 1) in 539 turns instead of 688.

### Where bugs are lost

The first stage that lost each bug, on the 52-bug `qwen3:4b` run (`results/failure_eval.json`, label `final`):

| Lost at | Bugs | |
|---|--:|---|
| ✅ Resolved | 6 | `██████` |
| 1 · Index: the fixed code isn't an indexed entity | 2 | `██` |
| 2 · Retrieve: not ranked at all | 6 | `██████` |
| 2 · Retrieve: ranked, but not shown | 2 | `██` |
| 3 · Locate: shown, but the wrong code was chosen | 8 | `████████` |
| 4 · Fix: the patch edits somewhere else | 7 | `███████` |
| **4 · Fix: right function, wrong change** | **21** | `█████████████████████` |

**Writing the change, not finding the code, is the bottleneck.** A trajectory study of the 14B fixer shows where its
18 turns go:

```mermaid
pie showData
    title Fixer turns (qwen3:14b, 41 bugs)
    "Reading and explaining" : 49
    "Editing" : 33
    "Testing" : 15
    "Other" : 3
```

---

## Quick start

### 1. Install

| You need | Notes |
|---|---|
| Python 3.11 or 3.12 | |
| [Ollama](https://ollama.com) | `qwen3:14b` needs about 12 GB of VRAM; `qwen3:4b` fits on a 4 GB GPU |
| Docker | For tracing most projects and for all grading |

```bash
git clone https://github.com/keshavdubeyy/reproagent_autose.git
cd reproagent_autose

python3.12 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]" numpy          # numpy is used by the embedding ranker

ollama pull qwen3:14b                  # or qwen3:4b on a small GPU
ollama pull nomic-embed-text
```

### 2. Get the benchmark

The bug reports are already in the repo. Build the code snapshots and the evaluator's records locally:

```bash
python scripts/build_benchmark.py code --only pallets__flask-4045   # one bug (drop --only for all 300)
python scripts/build_benchmark.py harness                            # evaluator-only SWE-bench records
```

### 3. Fix one bug

```bash
ID=pallets__flask-4045

python -m autose.repo_index --instance $ID                       # 1 · index
python -m autose.retrieval  --instance $ID --embed               # 2 · retrieve
python -m autose.trace      --instance $ID                       #   · trace
python -m autose.agents     --instance $ID --model qwen3:14b     # 3 · locate
python -m autose.patch      --instance $ID --model qwen3:14b \
                            --enforce --verdict4 --no-repro      # 4 · fix (final setup)

python -m autose.evaluation.layer4_eval --ids $ID --label demo   # ✓ grade with the hidden tests
```

What you get:

```
workspaces/pallets__flask-4045/
├── repository_index.json   # 1 · the code, parsed
├── retrieval.json          # 2 · ranked candidates
├── trace.json              #   · what ran when the report's example ran
├── agent_report.json       # 3 · diagnosis and problem location
├── patch.diff              # 4 · the fix
└── patch_report.json       # 4 · every turn, check and verdict
```

> **Watch it live.** Set `AUTOSE_LIVE=events.jsonl` and every agent and fixer tool call is appended to that file as
> it happens. This is useful for demos and doesn't change the pipeline's behaviour.

---

## Running the pipeline at scale

Every stage takes `--instance <id> [...]` or `--repo <owner/name> [...]`, and resumes with `--skip-existing`.

<details>
<summary><b>All pipeline commands</b></summary>

| Stage | Command | Notes |
|---|---|---|
| 1 · Index | `python -m autose.repo_index --repo sympy/sympy` | Any local repository also works: `python -m autose.repo_index <path> -o index.json` |
| 2 · Retrieve | `python -m autose.retrieval --repo sympy/sympy --embed` | `--trace` ranks only the code that ran |
| Trace | `python -m autose.trace --repo sympy/sympy` | sympy, seaborn and flask use local interpreters under `envs/` (or `AUTOSE_TRACE_PYTHON`); other projects run in their SWE-bench image |
| 3 · Locate | `python -m autose.agents --repo sympy/sympy --model qwen3:14b` | `--resnap` reapplies location snapping without calling the model |
| Repro *(optional)* | `python -m autose.repro --repo sympy/sympy --validate` | Off in the final setup; it made the self-test worse |
| 4 · Fix | `python -m autose.patch --repo sympy/sympy --model qwen3:14b --enforce --verdict4 --no-repro` | `--out <dir>` keeps a run separate from `workspaces/` |

</details>

<details>
<summary><b>Model profiles: one strategy per model size</b></summary>

[autose/patch/profiles.py](autose/patch/profiles.py) picks a profile from the size in the model's name. You can
override it with `--profile`.

| Profile | Models | Context | How it edits | Budget |
|---|---|--:|---|--:|
| `slm4` | up to 5B | 8K | JSON: a fresh, complete fix each attempt | 4 attempts |
| `slm8` | up to 10B | 12K | tool calls, building on partial fixes | 14 turns |
| `slm14` | up to 20B | 16K | tool calls, planning first | 18 turns |

Every model is loaded fully onto the GPU ([ADR 0013](docs/adr/0013-all-model-layers-on-the-gpu.md)).

</details>

---

## Evaluation

Each layer has its own evaluator, so a failure can be traced to the layer that caused it. The evaluators are the
only code that reads the private answer key. Grading needs Docker running.

<details>
<summary><b>All evaluators</b></summary>

| Question | Command | Output in `results/` |
|---|---|---|
| Is the benchmark sound? | `python -m autose.evaluation.validate --all` | `benchmark_validation.json` |
| Does the index cover the fixed code? | `python -m autose.evaluation.layer1_eval --built` | `layer1_eval.json` |
| Does retrieval rank it highly? | `python -m autose.evaluation.layer2_eval --built` | `layer2_eval.json` |
| Does the trace run it? | `python -m autose.evaluation.trace_eval` | `trace_eval.json` |
| Do the agents locate it? | `python -m autose.evaluation.layer3_eval` | `layer3_eval.json` |
| Do the patches resolve the bugs? | `python -m autose.evaluation.layer4_eval --label <name>` | `layer4_eval.json` |
| Where was each bug lost? | `python -m autose.evaluation.failure_eval --label <name>` | `failure_eval.json` |
| Did any candidate pass, and was it picked? | `python -m autose.evaluation.candidates_eval --label <name>` | `candidates_eval.json` |
| Is the fixer's self-test trustworthy? | `python -m autose.evaluation.check_eval --mode {gold,agreement,discriminate}` | `check_eval.json` |
| Bugs whose official fix fails here | `python -m autose.evaluation.adjusted_eval --patches <dir> --label <name>` | `adjusted_eval.json` (reported separately, never in the official score) |

</details>

**Tests:** run `python -m pytest`. That runs about 110 unit tests and needs no model, GPU or Docker.

---

## Limitations

| | Limitation | Detail |
|:--:|---|---|
| ❔ | **"Can't tell" bugs** | On 23 of the 41 hard bugs, the report has no runnable line that can judge a fix, so the fixer works blind. None was fixed. |
| ✏️ | **Writing the change** | The fixer usually edits the right function but writes the wrong change, and 41% of its tool calls produce nothing new. |
| 📏 | **Small samples** | One extra fixed bug among 41 is within run-to-run noise. The self-test gain rests on 114 graded patches. |
| 🧪 | **Model-written tests** | Strict reproduction tests rejected 2 correct fixes, so they are off by default. |
| 🐍 | **Scope** | Python repositories and SWE-bench Lite only. Some projects need a dedicated trace environment. |

---

## Repository layout

```
autose/
├── repo_index/    1 · AST index and code graph
├── retrieval/     2 · mentions, BM25, graph walk, embeddings, fusion
├── trace/           · sandboxed execution of the report's code
├── agents/        3 · explorer, report and reviewer agents; Ollama client
├── repro/           · optional reproduction tests
├── patch/         4 · fixer loop, edits, self-test, model profiles
├── evaluation/    ✓ evaluator-only: official grading and per-layer evaluators
└── live.py          · optional live event feed for demos
benchmarks/        public bug reports (code snapshots are built locally)
runs/              run outputs: scripts, logs, patches, trajectories, grading logs
results/           evaluation metrics (JSON)
docs/              final summary, experiment reports, ADRs, course brief
scripts/           build_benchmark.py
tests/             unit tests, one folder per package
```

`workspaces/`, `envs/` and `data/` are generated locally and not committed.

---

## Documentation

| Document | Contents |
|---|---|
| [Final summary](docs/final-summary.md) | Final setup, what improved, what is still open |
| [Fixer trajectory report](docs/fixer-trajectory-report.md) | Where the fixer's 18 turns go; how reliable the self-test is |
| [Self-test repair](docs/check-repair-experiment-1.md) | Repairing the self-test; ablation without reproduction tests |
| [Fixer v3 run](docs/fixer-v3-step1.md) | The v3 fixer against v2 |
| [Strict tests](docs/strict-tests-step2.md) | Strict reproduction tests, stopped at the gate |
| [ADRs](docs/adr/) | Architecture decision records |
| [Course brief](docs/course/project-brief.md) | The project brief |

---

## Acknowledgements

- [SWE-bench](https://www.swebench.com) for the benchmark, Docker images and official grading code.
- *context-engineering-v2*, whose code graph, multi-agent locator and localization metrics are ported, with
  changes, in layers 1 and 3.
- AutoSE-Labs/autose and mini-swe-agent, whose design records informed the fixer's profiles and context guards.
- The bug reports' reproduction fields come from the MiniMax-2.5 ExploreSpec reports published with the bug-report
  refinement study this benchmark builds on.

**Use of AI tools.** AI coding assistants were used during development. As the course requires, the tools, prompts,
outputs and how they were verified are documented separately.
