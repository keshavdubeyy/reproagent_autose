<div align="center">

# ReproAgent

**Autonomous bug fixing with a local small language model**

Give it a bug report and a Python repository. It finds the faulty code, writes a patch and checks it, using only a
model running on your own GPU.

![Python](https://img.shields.io/badge/python-3.11%20%7C%203.12-3776AB?logo=python&logoColor=white)
![Local LLM](https://img.shields.io/badge/LLM-local%20via%20Ollama-000000?logo=ollama&logoColor=white)
![Model](https://img.shields.io/badge/model-qwen3%3A14b-6f42c1)
![Benchmark](https://img.shields.io/badge/benchmark-SWE--bench%20Lite-orange)
![Resolved](https://img.shields.io/badge/resolved-49%2F295%20%2816.6%25%29-2ea44f)
![Grading](https://img.shields.io/badge/grading-official%20SWE--bench%20in%20Docker-2496ED?logo=docker&logoColor=white)

📄 **[Final report (PDF)](ReproAgent_Report.pdf)** · [Submission guide](#submission-guide) · [How it works](#how-it-works) ·
[Results](#results) · [Quick start](#quick-start) · [Demo](#demo) · [Evaluation](#evaluation) · [Limitations](#limitations)

</div>

---

## At a glance

| **49 / 295** | **75%** | **100% local** |
|:--:|:--:|:--:|
| SWE-bench Lite bugs resolved, graded by the official hidden tests | of the fixer's "fixed" verdicts are right (up from 45%) | no hosted AI: every model runs in Ollama on one 24 GB GPU |

**The question this project asks:** *how much of a small model's weakness can a well-designed harness make up for?*

ReproAgent answers it with three ideas:

| Idea | In practice |
|---|---|
| **The harness drives, the model fills narrow roles** | Deterministic Python decides the order of steps, the budgets and when to stop. The model only explores, reports, reviews and edits. |
| **Execution over text** | The bug report's own example is actually run, both to find the code and to judge a fix. |
| **Rules, not advice** | "State the cause first", "keep edits small" and "don't submit unverified" are enforced, not just written in the prompt. |

> Course project for **Autonomous Software Engineering (AutoSE)**, *Build Your Own Harness*.
> Team: Keshav Dubey, Rishabh Singh, Aasritha Kalluri. The brief is in
> [docs/course/project-brief.md](docs/course/project-brief.md).

---

## Submission guide

Where to find each part of the final submission that the [course brief](docs/course/project-brief.md) asks for:

| The brief asks for | Where it is |
|---|---|
| Source code | [autose/](autose/), one package per layer ([layout](#repository-layout)) |
| Configuration | [Configuration](#configuration): CLI flags, model profiles, environment variables, [pyproject.toml](pyproject.toml) |
| Relevant tests | [Testing](#testing): 110 unit tests in [tests/](tests/), no model or GPU needed |
| Setup and execution documentation | [Quick start](#quick-start) and [Running the pipeline at scale](#running-the-pipeline-at-scale) |
| Evaluation: experimental setup | [Evaluation](#evaluation), [docs/final-summary.md](docs/final-summary.md) and the run scripts in [runs/](runs/) |
| Evaluation: results | [Results](#results); metrics in [results/](results/), every patch and trajectory in [runs/](runs/) |
| Evaluation: comparisons | [Run history across model sizes](#run-history-across-model-sizes), retrieval signals, agents vs. retrieval, self-test v2 vs. v3 |
| Evaluation: failures and limitations | [Where bugs are lost](#where-bugs-are-lost), [Limitations](#limitations), [docs/fixer-trajectory-report.md](docs/fixer-trajectory-report.md) |
| Reproducible demonstration on representative tasks | [Demo](#demo): run a live demo or replay any of the 300 bugs |
| GitHub repository | https://github.com/keshavdubeyy/reproagent_autose |
| Final report (ACM format, at most 8 pages): contribution, design decisions, evidence | 📄 [ReproAgent_Report.pdf](ReproAgent_Report.pdf) (8 pages); LaTeX sources in [paper/latex/](paper/latex/); summary in [Key design decisions](#key-design-decisions) |
| Disclosure of AI tool use | [Use of AI tools](#use-of-ai-tools) and the report's *Use of AI Tools* section |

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
    PUB --> P["<b>ReproAgent pipeline</b>"]:::step -->|patch.diff| E["<b>Evaluator</b>"]:::eval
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

### Run history across model sizes

Every Layer 4 run graded with the official hidden tests (`results/layer4_eval.json`). The runs use different bug
sets, so compare rows that have the same set.

| Model | Run (label) | Bugs | Resolved | | What's committed |
|---|---|--:|--:|---|---|
| qwen3:4b | pilot, JSON edits (`l4_4b_json`) | 6 | 2 | `██████▋░░░░░░░░░░░░░` 33% | grades |
| qwen3:8b | pilot (`l4_8b`) | 6 | 2 | `██████▋░░░░░░░░░░░░░` 33% | grades |
| qwen3:4b | A/B: baseline · fix rules · sampling · repro tests (`l4_ab_*`) | 19 | 2 · 0 · 2 · 1 | | grades |
| qwen3:4b | frozen 4B setup, 8 voted candidates (`final`) | 52 | 6 | `██▎░░░░░░░░░░░░░░░░░` 11.5% | grades · candidate scores · failure analysis |
| qwen3:4b | candidates v2 (`v2`) | 52 | 5 | `█▉░░░░░░░░░░░░░░░░░░` 9.6% | grades · candidate scores · failure analysis |
| qwen3:4b | candidates v3: size tie-break, propagation, hypotheses (`v3`) | 83 | 11 | `██▋░░░░░░░░░░░░░░░░░` 13.3% | grades · candidate scores |
| qwen3:14b | development set, tool calls (`l4_qwen3_14b`) | 84 | 12 | `██▉░░░░░░░░░░░░░░░░░` 14.3% | grades · full run in [runs/eval_qwen3_14b](runs/eval_qwen3_14b/) |
| qwen3:14b | enforced rules, 41 hard bugs (`l4_qwen3_14b_v2`) | 41 | 1 | `▌░░░░░░░░░░░░░░░░░░░` 2.4% | grades · full run in [runs/eval_qwen3_14b_v2](runs/eval_qwen3_14b_v2/) |
| qwen3:14b | four-state verdict, same 41 (`l4_qwen3_14b_v3`) | 41 | 2 | `█░░░░░░░░░░░░░░░░░░░` 4.9% | grades · full run in [runs/eval_qwen3_14b_v3](runs/eval_qwen3_14b_v3/) |
| qwen3:14b | pilot of the full run (`pilot`) | 10 | 4 | `████████░░░░░░░░░░░░` 40% | grades · full run in [runs/eval_300/pilot](runs/eval_300/pilot/) |
| **qwen3:14b** | **final setup, all valid bugs (`l4_qwen3_14b_300`)** | **295** | **49** | `███▎░░░░░░░░░░░░░░░░` **16.6%** | grades · full run in [runs/eval_300](runs/eval_300/) |

On nearly the same development set, the 4B candidate pipeline (11 of 83) and the 14B tool-calling fixer (12 of 84)
resolve about the same number of bugs. The 41-bug rows are the hardest bugs of the 84-bug run, all of which it
failed. **What's committed:**
- **grades:** every bug's official result (resolved, hidden tests passed, run time) in
  [results/layer4_eval.json](results/layer4_eval.json), under the run's label.
- **candidate scores:** every candidate patch graded, in [results/candidates_eval.json](results/candidates_eval.json).
- **failure analysis:** the first layer that lost each bug, in [results/failure_eval.json](results/failure_eval.json).
- **full run:** the patches, the fixer's turn-by-turn trajectories, the logs and the Docker grading logs.

The 4B and 8B runs' raw output folders (`runs/layer4_*`) were not committed, so their patches and trajectories
are not in the repository. On `final`, some candidate resolved 10 bugs, but the vote picked it on 6.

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

## Demo

[runs/demo/demo_server.py](runs/demo/demo_server.py) serves the ReproAgent chat ([chat/](chat/)). You pick a
SWE-bench Lite bug and watch it go through every step:

```mermaid
flowchart LR
    S1[environment]:::step --> S2[index code]:::step --> S3[run the report]:::step --> S4[search code]:::step
    S4 --> S5[locate the bug]:::step --> S6[fix]:::fix --> S7[official grading]:::eval
    classDef step fill:#f1f5f9,stroke:#475569,color:#0f172a
    classDef fix fill:#dcfce7,stroke:#16a34a,color:#052e16
    classDef eval fill:#fef3c7,stroke:#d97706,color:#451a03
```

The chat ends with the hidden tests' verdict. When a bug is not fixed, it also says which step lost it and why. The
server starts in one of two modes, depending on what it finds on the machine:

| Mode | What you need | What you see |
|---|---|---|
| **Replay** | Only Python 3 (no Docker, GPU or Ollama) | Any of the 300 bugs, played back from the saved records |
| **Live** | Docker running, the project's Python environment, and the model in Ollama | The pipeline runs the bug from scratch, and every tool call streams onto the page as it happens |

### Replay demo (any laptop)

```bash
python3 runs/demo/demo_server.py --port 8770
# open http://127.0.0.1:8770/  (the results dashboard is at /dashboard)
```

A replay uses a recorded demo session when there is one (see below). Otherwise it uses the saved 295-bug run, where
the fixer's every tool call and result are the real records and only the results of the earlier steps were saved.

### Live demo (runs the pipeline)

1. Install the project and its environment ([Quick start](#quick-start)), start Docker, and pull the models:
   `ollama pull qwen3:14b` and, for retrieval's embedding signal, `ollama pull nomic-embed-text`.
2. Build the code snapshot of the bug you want to show:
   ```bash
   python scripts/build_benchmark.py code --only sympy__sympy-13480
   ```
3. Start the server and open http://127.0.0.1:8770/:
   ```bash
   .venv/bin/python runs/demo/demo_server.py                # on Linux: sg docker -c "..." if Docker needs the group
   .venv/bin/python runs/demo/demo_server.py --model qwen3:8b   # a smaller model on a smaller GPU
   ```
   `--python` points it at another Python environment. At startup the server prints `Live runs on: …`. If a
   requirement is missing, it prints `Replays only. Live runs need: …` with the reason, and serves replays instead.

Each live demo works in its own folder, `runs/demo/sessions/<time>_<bug>/`, so it never touches the saved runs. One
demo runs at a time. After changing `chat/src`, rebuild the chat with `cd chat && npm ci && npm run build` (the built
`chat/dist` is committed).

### Recorded demo sessions

Two representative bugs, recorded with the live demo. Each folder holds the live event stream (`live.jsonl`), the
run log, the patch, the fixer's trajectory and the official grading logs.

| Bug | What it shows | Outcome |
|---|---|---|
| [sympy__sympy-13480](runs/demo/sessions/20261129-093452_sympy__sympy-13480/) | The whole pipeline locating and fixing a real sympy bug | ✅ resolved by the hidden tests |
| [mwaskom__seaborn-2848](runs/demo/sessions/20261129-094134_mwaskom__seaborn-2848/) | A failure case: a patch that applies but doesn't fix the bug's test | ❌ not resolved (0 of 1 failing tests fixed) |

### Browse the 295-bug run

```bash
python runs/eval_300/chat_server.py --port 8765   # open http://127.0.0.1:8765/#ask
```

This serves the saved run's results page. You can see every bug and every pipeline step, overall and per project.
An "Ask" chat, answered by the local model, can explain any bug's result. The official fixes and hidden tests are
never given to the model.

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

## Configuration

ReproAgent has no separate config file. Everything is set by command-line flags, the model profiles and a few
environment variables. Every behaviour change is a flag that is off by default, so earlier runs reproduce exactly.

| What | Where | Default |
|---|---|---|
| Model and context window | `--model`, `--num-ctx` on each stage | `qwen3:4b`; context from the profile |
| Fixer strategy per model size | `--profile` · [autose/patch/profiles.py](autose/patch/profiles.py) | `auto`: picked from the size in the model's name |
| Fixer rules (final setup) | `--enforce`, `--verdict4`, `--no-repro` on `autose.patch` | off |
| Other fixer options | `--mode`, `--candidates`, `--max-attempts`, `--tie-break`, `--propagate`, `--hypotheses`, … (`--help`) | the profile's |
| Ollama endpoint | `OLLAMA` in [autose/agents/llm.py](autose/agents/llm.py) | `http://127.0.0.1:11434` |
| Trace sandbox per project | `REPOS` in [autose/trace/runner.py](autose/trace/runner.py); local interpreters under `envs/` | SWE-bench Docker image |
| `AUTOSE_TRACE_PYTHON` | environment variable: the interpreter for tracing | `envs/<project env>` |
| `AUTOSE_LIVE` | environment variable: a file for the live event feed | unset (no feed) |
| Python dependencies | [pyproject.toml](pyproject.toml) | |
| Data locations | `benchmarks/swe_bench_lite/public/` (inputs), `workspaces/<id>/` (outputs), `--out <dir>` | |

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

---

## Testing

```bash
python -m pytest                 # all 110 tests, about 15 s
python -m pytest tests/patch -q  # one package
```

The unit tests need no model, GPU or Docker. Model calls are stubbed, and small repositories are built inside the
tests. `pytest` collects only from [tests/](tests/), never from the upstream test files inside the code snapshots.

| Package | Tests | Covers |
|---|--:|---|
| [tests/patch/](tests/patch/) | 44 | edits and their guards, the enforced rules, four-state verdict, tool mode, candidate sampling, profiles, suspects, trajectories |
| [tests/agents/](tests/agents/) | 16 | Ollama client context guards, agent tools, location snapping |
| [tests/evaluation/](tests/evaluation/) | 15 | self-test evaluation (gold patches, hunk removal, candidates), Layer 1 metrics |
| [tests/repo_index/](tests/repo_index/) | 11 | AST index, code graph, test detection |
| [tests/retrieval/](tests/retrieval/) | 11 | mentions, BM25, graph walk, embedding cache, fusion |
| [tests/repro/](tests/repro/) | 8 | reproduction tests and the strict rules |
| [tests/trace/](tests/trace/) | 5 | report code extraction, sandboxed tracing |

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
paper/             final report: LaTeX sources in paper/latex/ and the Markdown draft
chat/              the ReproAgent chat used by the live demo (React; chat/dist is committed)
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
| [**Final report**](ReproAgent_Report.pdf) | **The 8-page ACM paper: contribution, design decisions and evidence** |
| [**Project overview**](docs/project-overview.md) | **The whole story: problem, timeline, what we built and tried, results, lessons** |
| [Final summary](docs/final-summary.md) | Final setup, what improved, what is still open |
| [Fixer trajectory report](docs/fixer-trajectory-report.md) | Where the fixer's 18 turns go; how reliable the self-test is |
| [Self-test repair](docs/check-repair-experiment-1.md) | Repairing the self-test; ablation without reproduction tests |
| [Fixer v3 run](docs/fixer-v3-step1.md) | The v3 fixer against v2 |
| [Strict tests](docs/strict-tests-step2.md) | Strict reproduction tests, stopped at the gate |
| [ADRs](docs/adr/README.md) | Architecture decision records (`0013`–`0022`) |
| [Course brief](docs/course/project-brief.md) | The project brief |

---

## Key design decisions

The main design choices, why each was made, and the evidence for it. The final report argues each one in full, and [docs/adr/](docs/adr/README.md) holds the full ADR set.

| Decision | Why | Evidence |
|---|---|---|
| **Four-layer decoupled pipeline** ([ADR 0017](docs/adr/0017-four-layer-pipeline-with-json-workspaces.md)) | Rebuilding from v1 into JSON-coupled layers makes every stage independently testable and resumable | Each layer has its own evaluator and `--skip-existing` reuse |
| **The harness drives Layer 3's checkpoints**, not a free-running agent ([ADR 0021](docs/adr/0021-harness-driven-checkpoints-and-context-guards.md)) | A 4B model in an 8K context cannot keep a 100-step loop on track | The agents find the right function for 60.5% of bugs, against 21.0% for retrieval's top hit |
| **Execution traces as evidence** ([ADR 0020](docs/adr/0020-sandboxed-execution-traces.md)) | Running the report's example doesn't depend on how the report is worded | A fixed function ran for 72.6% of traced bugs |
| **Fuse four retrieval signals** ([ADR 0019](docs/adr/0019-ast-index-and-four-signal-retrieval-fusion.md)) | No single signal is reliable on its own | Fused hit@10 is 51.9%; the signals range from 8.6% to 50.6% |
| **Size-tiered fixer profiles & tool loop** ([ADR 0022](docs/adr/0022-size-tiered-fixer-profiles-and-tool-calling-loop.md)) | Candidate voting lost 4 of 10 fixes found by generation; tool calls let 14B iterate with feedback | Tool-calling `slm14` resolved 49/295 bugs (16.6%) |
| **Enforce the fixer's rules** ([ADR 0014](docs/adr/0014-enforce-the-fixing-invariants.md)) | 38 of 41 wrong fixes were submitted unverified | Wrong hand-ins fell from 3 to 1 on the 41 hard bugs |
| **Four-state verdict** ([ADR 0015](docs/adr/0015-four-state-verdict-and-self-test-exclusions.md), [report](docs/check-repair-experiment-1.md)) | The binary check rejected correct fixes it couldn't judge | Self-test precision rose from 45% to 75%, recall from 38% to 69% |
| **No model-written reproduction tests** ([ADR 0016](docs/adr/0016-disable-model-written-reproduction-tests.md), [report](docs/strict-tests-step2.md)) | They made the self-test worse, and strict ones rejected correct fixes | Ablation in [docs/check-repair-experiment-1.md](docs/check-repair-experiment-1.md) |
| **Every model fully on the GPU** ([ADR 0013](docs/adr/0013-all-model-layers-on-the-gpu.md)) | Ollama's automatic GPU/CPU split made the embedder take days | Run times no longer depend on Ollama's choices |
| **Leak-free split & official Docker grading** ([ADR 0018](docs/adr/0018-leak-free-evaluation-and-official-docker-grading.md), [evaluator.py](autose/evaluation/evaluator.py)) | "Resolved" must mean what published SWE-bench numbers mean | 295 validated bugs; official test specs, log parsers and Docker images |

### Final report

📄 **[ReproAgent_Report.pdf](ReproAgent_Report.pdf)**: *ReproAgent: A Harness That Lets a Local Small Language Model
Resolve Real GitHub Issues* (ACM format, 8 pages). It argues each decision above with the evidence for it. The LaTeX
sources are in [paper/latex/](paper/latex/) (`main.tex`, `references.bib`).

### Use of AI tools

We used **Claude Code**, Anthropic's agentic coding tool, running Claude Opus 5.5. No other AI assistant was used.
Of the 163 commits on all branches of the repository, 124 (6–29 November 2026) carry its `Co-Authored-By` trailer,
and every one of them was committed by a team member. The report's *Use of AI Tools* section breaks these commits
down by part of the repository. The small language models inside the pipeline (`qwen3`, `nomic-embed-text`) are the
system under study, not development assistants.

---

## Acknowledgements

- [SWE-bench](https://www.swebench.com) for the benchmark, Docker images and official grading code.
- *context-engineering-v2*, whose code graph, multi-agent locator and localization metrics are ported, with
  changes, in layers 1 and 3.
- AutoSE-Labs/autose and mini-swe-agent, whose design records informed the fixer's profiles and context guards.
- The bug reports' reproduction fields come from the MiniMax-2.5 ExploreSpec reports published with the bug-report
  refinement study this benchmark builds on.
