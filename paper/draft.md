# ReproAgent: A Harness That Lets a Local Small Language Model Resolve Real GitHub Issues

**Keshav Dubey**, **Rishabh Singh**, **Aasritha Kalluri**

International Institute of Information Technology (IIIT) Hyderabad, India

keshav.dubey@students.iiit.ac.in, rishab.singh@students.iiit.ac.in, aasritha.kalluri@students.iiit.ac.in

---

## Abstract

Repository-level issue-resolution agents are usually built around large hosted language models, which receive the code, are billed per call, and make it hard to separate the model's contribution from the harness's. We ask how much a well-designed harness can make up for the weaknesses of a small language model (SLM). We present *ReproAgent*, a harness for automated issue resolution in which every model runs locally in Ollama on a single 24 GB GPU. *ReproAgent* puts control flow in deterministic Python and gives the model only narrow, checked roles. It locates the faulty code with a structural index, four fused retrieval signals, and an execution trace of the bug report's own example, and harness-driven explorer, writer, and reviewer agents turn this evidence into a problem location. A tool-calling fixer then edits only the located functions under rules the harness enforces: state a root cause before editing, keep edits proportionate, and do not submit until the self-test confirms the fix. Measuring the fixer's self-test against the developers' fixes showed that it was the weakest link: it confirmed the developers' own fix on only 8 of 41 bugs. Excluding report lines that cannot judge any fix, reporting a four-state verdict, and dropping model-written reproduction tests raised its precision from 45% to 75% and its recall from 38% to 69% on 114 patches graded by the hidden tests. On all 295 valid SWE-Bench Lite instances, *ReproAgent* with `qwen3:14b` resolves 49 (16.6%), graded by the official hidden tests in each instance's Docker image. Per-layer evaluators show that most bugs are lost after the faulty code is found, when the model writes the change, and that for 210 of the 266 patched bugs (79%) no line of the report could show whether the patch fixed the bug.

***Keywords*** — Automated Program Repair, Issue Resolution, Small Language Models, Agent Harness, Local SLMs, SWE-Bench

---

## I. Introduction

Large language models (LLMs) have enabled repository-level automated program repair (APR) agents [1, 2, 3, 4] that search a repository, reason about a bug report, and produce a patch validated against tests. SWE-Bench [5] and its 300-instance subset SWE-Bench Lite are the standard testbed for this setting: an instance counts as resolved only when the patch passes hidden tests that the agent never sees.

Almost all strong results in this setting rely on large hosted models, at three costs. The repository is sent to a third-party service, which many organisations cannot allow. Every agent step is billed. And it is hard to tell how much of a result comes from the model and how much from the harness around it. Small language models (SLMs) that run on a single local GPU remove the first two costs but make the third pressing, because a small model is weak at the long, self-directed loops these agents rely on.

Most recent work improves search, localization, planning, or patch generation [2, 4, 6, 7] around a frontier model that drives the loop: it decides what to read next, when it has understood the bug, and when its fix is done. Little work asks how much of a small model's weakness a well-designed harness can make up for.

A harness can take over much of what a small model does badly. Deterministic code can fix the order of steps, the budgets, and when to stop. Running code can supply evidence independent of the model's reasoning: executing the report's example shows which functions run, and re-running it on a patch shows whether the bug is gone. And the harness can enforce a careful engineer's habits as rules, instead of advice in a prompt that the model may ignore.

This is hard: small models fail in specific, repeated ways, and every rule depends on a check that can itself be wrong. With `qwen3` models in Ollama we observed four failure modes. *Short context:* Ollama silently drops the beginning of a prompt longer than the 8K–16K window; in our final run, 35 of 295 bugs needed a prompt shortened to fit. *Losing track:* on 41 bugs, 43% of the fixer's 678 tool calls produced nothing new. *Overconfidence:* in our first 14B run, 38 of the 41 wrong fixes made in the right function were submitted without a passing check. *Oversized edits:* asked to change one line, the model may rewrite much of a function. Worse, the fixer's self-test confirmed the developers' own fixes on only 8 of 41 bugs.

We present *ReproAgent*, a harness in which every model runs locally in Ollama on a single 24 GB GPU. Given a bug report $b$ and the repository at the buggy commit $R_c$, *ReproAgent* indexes every class, function, and method with their calls, inheritance, and imports; ranks code by fusing four retrieval signals (report mentions, BM25, a code-graph walk, and embeddings); runs the report's example in a sandbox to record which functions execute; and lets explorer, writer, and reviewer agents, whose short checkpoints the harness drives, turn this evidence into a problem location. A tool-calling fixer then edits only the located functions and produces a patch $p$.

The harness enforces the fixer's rules: a root cause before any edit, no rewrite of more than half a function without a justification, no `submit` until the self-test confirms the fix, and the best-ranked attempt, not the last, kept when turns run out. In the final run it refused 26 edits made before a cause and 8 oversized edits. To make these rules worth enforcing, we repaired the self-test using only public information: report lines that fail for environment reasons or never reach the located code are excluded, the fixer receives a four-state verdict (*fixed*, *partly fixed*, *can't tell*, *not fixed*), and model-written reproduction tests, which made the check less accurate, are left out. Per-layer evaluators, the only code that reads the gold patch and hidden tests, shaped the design: our first, reproduce-first design lost 15 of 20 held-out bugs at reproduction and resolved 1; a later pipeline lost its largest group of bugs (21 of 52) with the right function located but the wrong change written; and finally, the fixer's own check was the weakest link.

On all 295 valid SWE-Bench Lite instances, *ReproAgent* with `qwen3:14b` [8] and `nomic-embed-text` [9] resolves 49 (16.6%) under SWE-Bench's official hidden tests, with no hosted model at any step. On an 84-bug development set, its agents find a function the developers changed for 60.5% of bugs, against 21.0% for retrieval's top candidate. The self-test repair raises the precision of a *fixed* verdict from 45% to 75% and its recall from 38% to 69% on 114 graded patches; on 41 hard bugs, the fixer resolves 2 (previously 1), hands in 1 wrong fix (previously 3), and uses 539 turns (previously 688).

In summary, this paper makes the following contributions:

- *ReproAgent*, a local-only harness that resolves 49 of 295 valid SWE-Bench Lite instances with `qwen3:14b` under official grading.
- A layered localization pipeline that feeds a structural index, fused retrieval, and an execution trace to harness-driven agents, raising function-level localization from 21.0% to 60.5%.
- An enforced fixer in which the harness, not the prompt, guarantees cause-before-edit, proportionate edits, verified submission, and best-attempt selection.
- A measurement and public-information repair of the fixer's self-test, raising its precision from 45% to 75% and its recall from 38% to 69%.
- Leak-free evaluators for every layer that show where each bug is lost, including that for 79% of patched bugs no line of the report can show whether a patch works.

Our findings suggest that a small local model can resolve real issues when the harness does the work the model is bad at: running the steps, gathering evidence by execution, and enforcing checks that have themselves been checked.

**Paper Organization.** Section II discusses related work, Section III walks through one bug end to end, Section IV describes *ReproAgent*, Section V reports the evaluation, Section VI discusses threats to validity, and Section VII concludes.

## II. Related Work

This section discusses prior work on agents for repository-level repair, on repository context and localization, and on validating candidate patches, and states what *ReproAgent* takes from each.

**Agents and Pipelines for Repository-Level Repair.** SWE-Agent [1] showed that an agent-computer interface of search, view, and edit commands lets an LLM resolve real GitHub issues, and mini-swe-agent [10] shows that a minimal loop around a strong model is competitive. AutoCodeRover [2] adds structure-aware code search, RepairAgent [3] lets the model choose among repair tools, and OpenHands [7] offers a general platform for such agents. Agentless [4] takes the opposite view: a fixed localize–repair–validate pipeline, with many sampled patches filtered by tests and chosen by a majority vote. *ReproAgent* borrows from both sides. Its fixer edits through exact old-to-new replacements as in SWE-Agent's editor tools, and lets the model call its tools in any order as in mini-swe-agent's loop. Its earlier 4B pipeline sampled and voted among candidates as Agentless does. Unlike these systems, it is designed around a local model with an 8K–16K context, so the harness fixes the order of steps and every model call is a short, bounded checkpoint rather than one long conversation.

**Repository Context and Localization.** Localization ranks code by its similarity to the report, classically with BM25 [11], more recently with dense embeddings, and increasingly with agents that explore the repository [6]. LocAgent [13] represents a repository as a dependency graph of files, classes, and functions that an agent can traverse. *context-engineering-v2* [14] builds such a graph, ranks candidates with BM25 and embeddings, and runs a multi-agent locator — an explorer, a report writer, and a reviewer — with a large hosted model. *ReproAgent* ports its graph builder, retrieval code, agents, and localization metrics, and changes how they are driven: the harness runs the five checkpoints in order with their own budgets, instead of one 100-step agent re-prompted when it stops early; checkpoints pass on their closing notes rather than the whole trajectory; the explorer starts from fused retrieval and an execution trace of the report's example; and prompts are measured and shortened before they overflow the context, a guard that follows the design records of AutoSE-Labs/autose [17].

**Reproduction and Validation of Candidate Patches.** Many systems judge a candidate patch with tests the model writes. Agentless generates reproduction tests to filter and select patches [4], and MarsCode Agent [15] reproduces the bug and validates candidate patches with model-written reproduction scripts. Meng et al. [16] study why such agents fail, and warn that an incorrect reproduction can sink the whole fix. Our own first design made a reproduction test a precondition for any fix, and lost most bugs at that step. *ReproAgent* instead measures how often the fixer's own check is right, using gold patches and hidden tests, and repairs the check itself. Doing so showed that model-written reproduction tests made the check less accurate, so the final setup leaves them out.

**Bug Reports as Task Specifications.** TrajSpec [12] shows that refining the bug report with repository-supported evidence substantially improves downstream repair, and the reproduction fields of our benchmark's reports come from the reports published with that study. Its work improves the input to the agent, while ours improves the harness and the check around it; the two are complementary.

***ReproAgent* in Relation to Prior Work.** Prior agents mostly assume a strong model that can drive its own exploration and judge its own fix. *ReproAgent* asks what the harness must do when the model cannot: it moves control flow into deterministic code, gathers evidence by execution, enforces the fixer's rules, and checks the checker. It reuses localization components from *context-engineering-v2* and editing conventions from SWE-Agent and mini-swe-agent, and differs from them in who drives the loop and in how a fix is judged.

## III. A Motivating Example

Consider `sympy__sympy-13480`, one of the 300 SWE-Bench Lite issues, which we use in the live demonstration. Figure 1(a) shows the report as the pipeline receives it. It contains a runnable example and the exact error, but nothing else. A small model asked to "fix this issue" in a free loop must find one line among thousands of functions, and must decide by itself whether its change works.

---

**Figure 1(a) — Bug report for `sympy__sympy-13480` (as given to *ReproAgent*)**

> **Description.** `.subs` on `coth(log(tan(x)))` errors for certain integral values.
>
> **StepsToReproduce.**
> ```
> from sympy import *
> x = Symbol('x')
> e = coth(log(tan(x)))
> e.subs(x, 2)
> ```
> **ExpectedBehavior.** The substitution should complete without raising a `NameError`.
>
> **ObservedBehavior.** `NameError: name 'cotm' is not defined`

---

In *ReproAgent*, the harness first runs the four `StepsToReproduce` lines in a sandbox and records which repository functions executed; `coth.eval` is among them, and is also where the traceback ends. Retrieval ranks it among the candidates, and the explorer agent confirms it with two `get_code` calls (checkpoint 1). The writer agent produces a problem location, and the reviewer agent checks it against the code with `search_codebase("cotm")` and `get_subgraph`. The fixer then receives only `coth.eval`. Listing 1 shows its complete trajectory: it views the function, states the cause (the harness refuses any edit before this), replaces one line, and runs the self-test, which re-runs the report's example on the original and patched code and returns *fixed*. Only then does the harness accept `submit`. The fixer used 5 model calls and 16.8K prompt tokens, and the official hidden tests resolve the patch.

**Listing 1:** The fixer's trajectory on `sympy__sympy-13480` (abridged from `patch_report.json`).

```text
turn 0  view_code(function="eval")                -> coth.eval, lines 556-607
turn 1  state_cause(observed="NameError: name 'cotm' is not defined",
                    cause="'cotm' is used but 'cothm' is the variable defined above")
turn 2  replace(old="if cotm is S.ComplexInfinity:",
                new="if cothm is S.ComplexInfinity:")
turn 3  run_check()  -> FIXED: every line that showed the bug now works and nothing else broke.
turn 4  submit()     -> accepted (self-test confirmed)
```

This bug is easy for a human, but it shows the three properties *ReproAgent* relies on. The evidence for *where* to look comes from execution, not from the model's reading of the report. The model's role at each step is narrow and checked. And the decision that the fix *works* is made by running code, not by the model's opinion. The rest of this paper is about what happens when these properties fail: when the report has no runnable line, when the right function is found but the change is wrong, and when the self-test itself is wrong.

**A contrasting example.** `mwaskom__seaborn-2848` shows what happens when the last property fails. Its report says that `pairplot` with a `hue_order` that omits some hue values raises `TypeError: ufunc 'isnan' not supported`, and it gives one runnable line: `sns.pairplot(iris, hue='species', hue_order=['setosa', 'versicolor'])` (Figure 1(b)). In our seaborn trace environment, this line fails on the original code before it reaches the bug, with pandas' `OptionError: No such keys(s): 'mode.use_inf_as_null'` raised at `_oldcore.py` line 1096. The environment rule therefore excludes it, no judging line is left, and every `run_check` returns *can't tell*. A check that cannot tell can never confirm, so the harness lets the fixer submit once its change has been checked.

---

**Figure 1(b) — Bug report for `mwaskom__seaborn-2848` (as given to *ReproAgent*, abridged)**

> **Description.** `pairplot` fails with `hue_order` not containing all hue values in seaborn 0.11.1. In seaborn < 0.11, one could plot only a subset of the values in the hue column by passing a `hue_order` list containing only the desired values. [...] Passing a `hue_order` list that does not contain some of the values in the hue column raises a long, ugly error traceback.
>
> **StepsToReproduce.**
> 1. Load seaborn and the iris dataset: `iris = sns.load_dataset('iris')`
> 2. Attempt to plot only a subset of species using `hue_order`: `sns.pairplot(iris, hue='species', hue_order=['setosa', 'versicolor'])`
> 3. Observe that this raises a `TypeError` about ufunc `'isnan'` not supported
>
> **ExpectedBehavior.** `pairplot` should only plot the data points for the hue values specified in `hue_order`, ignoring other values in the hue column.
>
> **ObservedBehavior.** `pairplot` raises a `TypeError: ufunc 'isnan' not supported for the input types, and the inputs could not be safely coerced to any supported types according to the casting rule 'safe'`, preventing any plot from being generated.

**Fig. 1:** Bug reports for the two SWE-Bench Lite issues in this section, as the pipeline receives them (the `RootCause` field is removed when the benchmark is built). (a) gives runnable code whose error points at the faulty line. (b) gives one runnable line, which in our seaborn environment fails for an unrelated reason before it reaches the bug.

---

Localization worked: the fixer was given `HueMapping._lookup_single`, the function that the developers' fix changes. Listing 2 shows the patch that *ReproAgent* kept in two runs of the same configuration, the 295-bug run and the recorded demo. In both runs, the fixer edited several functions in turn (two attempts in the 295-bug run, three in the demo), each answered with *can't tell*, and the harness kept the first attempt because no later one ranked higher. The two first attempts differ in one decision: what to do when a hue value is not a float. The 295-bug run maps it to a transparent colour, as the developers' fix does, and the hidden test passes. The demo re-raises the error, and the hidden test fails (0 of 1). The self-test gave the same answer to both patches, so whether the bug was resolved depended on the model's first guess. In the final run, 210 of the 266 patched bugs ended with this verdict (Section V, RQ1).

**Listing 2:** The patch to `HueMapping._lookup_single` that *ReproAgent* kept for `mwaskom__seaborn-2848` in two runs of the same configuration. The self-test answered *can't tell* to both.

```diff
# 295-bug run: resolved (FAIL_TO_PASS 1/1)
-                if np.isnan(key):
+                if isinstance(key, float):
+                    if np.isnan(key):
+                        value = (0, 0, 0, 0)
+                    else:
+                        raise err
+                else:
+                    # Handle non-float keys gracefully
                     value = (0, 0, 0, 0)
-                else:
-                    raise err

# Recorded demo: not resolved (FAIL_TO_PASS 0/1)
-                if np.isnan(key):
+                if isinstance(key, float) and np.isnan(key):
                     value = (0, 0, 0, 0)
                 else:
                     raise err
```

## IV. *ReproAgent*: A Harness for Small Local Models

*ReproAgent* takes a bug report $b$ and a snapshot of the repository at the buggy commit $R_c$, and produces a patch $p$. The snapshot has no git history, and the report's `RootCause` field is removed when the benchmark is built, so no part of the pipeline can see the answer. Only the evaluator reads the gold patch and the hidden `FAIL_TO_PASS` and `PASS_TO_PASS` tests. *ReproAgent* has four layers. Each one writes a JSON file per bug that the next layer reads, so any layer can be re-run, evaluated, or swapped on its own. Figure 2 gives an overview.

---

**Figure 2 (diagram, rendered as text).** Legend: *Input* · *Deterministic step* · *SLM component* · *Evaluator only*.

```text
Inputs: [Bug report b] + [Repository snapshot R_c]                     (Input)
   │
   ▼
[1 · Index]  AST entities + call/inheritance/import graph               (Deterministic)
   │
   ├──────────────► [Trace]  run the report's example in a sandbox       (Deterministic)
   ▼                          └─ functions that ran, crash location
[2 · Retrieve]  mentions · BM25 · graph walk · embeddings → fused rank   (Deterministic + embedder)
   │
   ▼
[3 · Locate]  explorer → writer → reviewer, harness-driven checkpoints  (SLM component)
   │  problem location: functions to edit + diagnosis
   ▼
[4 · Fix]  state_cause → edit → run_check → submit, rules enforced      (SLM component)
   │  patch.diff
   ▼
[Evaluator]  SWE-Bench hidden tests in the instance's Docker image      (Evaluator only)
```

**Fig. 2: Overview of *ReproAgent*.** Control flow, budgets, and stopping decisions are deterministic Python. The model is called only inside Layer 3's checkpoints and Layer 4's tool loop. The evaluator is the only code that reads the gold patch and hidden tests.

---

### A. Indexing and Retrieval

**Index.** Layer 1 parses every class, function, and method in $R_c$ with Python's `ast` module and records how they relate: calls, inheritance, and imports. It tags test code so that later layers can exclude it. On the 84-bug development set, 93.7% of the gold patch's changed lines fall inside an indexed entity, which bounds what any later layer can find.

**Retrieval.** Layer 2 ranks entities for $b$ by fusing four signals: (1) *mentions*, entity and file names that appear in the report or its traceback; (2) *BM25* over entity source and docstrings [11]; (3) a *graph walk* from mentioned entities along calls and inheritance; and (4) *embeddings* from `nomic-embed-text` [9], cached per repository. The signals are fused by rank. No single signal is reliable on its own (Section V-RQ2), so fusion is the design choice.

### B. Execution Traces as Evidence

The bug reports include `StepsToReproduce`, which often contain runnable code. *ReproAgent* extracts that code and runs it in a sandbox with no network: in a local interpreter for projects that have one (sympy, seaborn, flask), and otherwise inside the instance's SWE-Bench Docker image. A tracer records which repository functions executed and where an exception was raised. The trace serves two purposes. It narrows retrieval to code that actually ran, and it gives the locating agents evidence that does not depend on how the report is worded. A gold-patch function ran in the trace for 72.6% of traced bugs.

### C. Harness-Driven Localization Agents

Layer 3 turns ranked candidates and the trace into a *problem location*: the functions to edit and a diagnosis. A small model in an 8K–16K context cannot keep a 100-step exploration on track, so the harness splits the work into short checkpoints, each with its own budget and an expected output format:

1. *Explorer* (checkpoints 1–3): given the top candidates and the trace, it reads code with tools (`get_code`, `search_codebase`, `get_subgraph`, `get_file_context`) and names a primary suspect and the bug it sees.
2. *Writer* (checkpoints 4–5): it chooses which functions to edit and writes a structured problem report.
3. *Reviewer*: it re-checks the report against the code with the same read-only tools and corrects it.

Between checkpoints, the harness — not the model — selects which candidates to show, snaps names the model writes to real index entities, and guards the context: prompts that would overflow are shrunk before they are sent, because Ollama would otherwise silently truncate their beginning.

### D. The Enforced Fixer and Its Self-Test

Layer 4 is a tool-calling loop with five tools: `view_code`, `state_cause`, `replace` / `write_function`, `run_check`, and `submit`. The model may edit only the located functions. A per-size *profile* sets the context and budget: 18 turns and 16K context for 14B models (smaller profiles exist for 4B and 8B). In our first 14B run, 38 of the 41 wrong fixes on the hard bugs had been submitted without a passing check, so the final fixer enforces four rules [ADR 0014]:

- **Cause before edit.** No edit is accepted until `state_cause` gives the function, the observed and expected behaviour, and a cause with evidence.
- **Proportionate edits.** An edit that rewrites more than half of a function is refused unless the model justifies it.
- **No unconfirmed submit.** `submit` is refused while the self-test has not confirmed the fix and turns remain.
- **Best, not last.** When turns run out, the harness keeps the highest-ranked attempt rather than the final one.

**Self-test.** `run_check` runs the report's example lines and the located module's existing tests on the original and on the patched code, and compares them. Section V-RQ3 shows that our first version of this check was wrong more often than it was right. The final version adds two rules that use only public information. The *environment rule* excludes a report line that fails on the original code for environment reasons, such as a missing module or a removed option, because it cannot judge any fix. The *unreached rule* excludes a report line that never executes the located code. The check then returns a **four-state verdict** — *fixed*, *partly fixed*, *can't tell*, or *not fixed* — and names the excluded lines, so the model is never told "not fixed" when the check simply cannot tell.

**Evaluation infrastructure.** Every layer has its own evaluator, which is the only code allowed to read the private answer key: index coverage, retrieval hit@k, trace coverage, Layer 3 file and function hits, Layer 4 resolution, a loss analysis that names the first layer to lose each bug, and a self-test evaluator that runs gold patches through `run_check`. Final grading reuses SWE-Bench's official test specifications, log parsers, and Docker images, so "resolved" means what published SWE-Bench numbers mean.

## V. Evaluation

We evaluate *ReproAgent* on SWE-Bench Lite [5], a 300-instance subset of SWE-Bench drawn from 12 open-source Python projects. Before any experiment, we validated every instance by checking that its `FAIL_TO_PASS` tests fail on the buggy code and pass with the gold patch in our grading environment; 295 instances are valid, and all end-to-end numbers use these 295. An instance is *resolved* when the patch makes all `FAIL_TO_PASS` and `PASS_TO_PASS` tests pass. All models run locally in Ollama on one NVIDIA RTX 3090 Ti (24 GB): `qwen3:14b` [8] for all SLM roles in the final setup and `nomic-embed-text` [9] for embeddings. Development used an 84-bug set and a 41-bug subset of it (the "hard" bugs the first 14B run failed with the right function located); the final run uses all 295. We ask four research questions.

### RQ1: How effective is *ReproAgent* at resolving real issues with a local 14B model?

**Motivation.** The central question of this work is whether a harness can make a small local model useful on real issues at all. RQ1 measures end-to-end resolution under the official SWE-Bench grading.

**Approach.** We run the final setup (`qwen3:14b`, `--enforce --verdict4 --no-repro`) once on all 295 valid instances, with no retries and no selection among runs, and grade each patch with the hidden tests in its official Docker image. We report resolved instances per project and, to understand the role of the self-test, group bugs by the self-test's final verdict.

**Results.** ***ReproAgent* resolves 49 of 295 SWE-Bench Lite instances (16.6%) with every model running locally.** Table I breaks this down by project. The fixer produced a non-empty patch for 266 bugs (90.2%). Resolution is concentrated in the two largest projects, django (24 of 114) and sympy (10 of 77), and is zero on flask, pylint, pytest, and requests.

**TABLE I:** Resolved instances per project for the final 295-bug run (`qwen3:14b`, final setup). Source: `results/layer4_eval.json`, label `l4_qwen3_14b_300`.

| Project      | Instances | Resolved |      Rate |
| ------------ | --------: | -------: | --------: |
| astropy      |         6 |        1 |     16.7% |
| django       |       114 |       24 |     21.1% |
| flask        |         3 |        0 |      0.0% |
| matplotlib   |        23 |        2 |      8.7% |
| pylint       |         6 |        0 |      0.0% |
| pytest       |        17 |        0 |      0.0% |
| requests     |         1 |        0 |      0.0% |
| scikit-learn |        23 |        4 |     17.4% |
| seaborn      |         4 |        3 |     75.0% |
| sphinx       |        16 |        4 |     25.0% |
| sympy        |        77 |       10 |     13.0% |
| xarray       |         5 |        1 |     20.0% |
| **Total**    |   **295** |   **49** | **16.6%** |

***For context, published results with other models (not run by us).*** Table II places our result next to two published SWE-Bench Lite numbers. Mini-SWE-Agent V2 with the hosted GPT-5-mini resolves 41.00% using the original reports [12]. OpenHands with the open-weight Qwen2.5-Coder-14B-Instruct, a model of the same size as ours, resolves 2.7% zero-shot and 12.7% after fine-tuning on SWE-Gym trajectories [18]. These numbers come from other papers, with different agents, model versions, and grading runs, so they are context rather than a controlled comparison. They also use all 300 instances, while we grade the 295 that pass our validation; counting the 5 others as unresolved, our rate is 49/300 = 16.3%.

**TABLE II:** *ReproAgent* next to published SWE-Bench Lite results. Rows marked † are copied from the cited papers and were **not run by us**.

| System                                  | Model                       | Open weights | Local | Instances |          Resolved |
| --------------------------------------- | --------------------------- | :----------: | :---: | --------: | ----------------: |
| Mini-SWE-Agent V2 [12] †                | GPT-5-mini (hosted)         |      no      |  no   |       300 |            41.00% |
| OpenHands, zero-shot [18] †             | Qwen2.5-Coder-14B-Instruct  |     yes      |   —   |       300 |              2.7% |
| OpenHands, fine-tuned on SWE-Gym [18] † | Qwen2.5-Coder-14B-Instruct  |     yes      |   —   |       300 |             12.7% |
| ***ReproAgent*** (this paper)           | `qwen3:14b`, no fine-tuning |     yes      |  yes  | 295 (300) | **16.6%** (16.3%) |

***For most bugs, the report gives the self-test nothing to judge with.*** Table III groups the 295 bugs by the self-test's verdict on the submitted patch. When the self-test confirmed the fix, the patch was officially resolved for 13 of 23 bugs (57%). But for 210 of the 266 patched bugs (79%), the verdict was *can't tell*: no report line was left that could show whether the patch works. The fixer still resolved 34 of them, which is 69% of all resolved bugs, by working without a usable signal.

**TABLE III:** Final self-test verdict versus official outcome on the 295-bug run. Source: per-bug `patch_report.json` in `runs/eval_300/l4_qwen3_14b_300/`.

| Self-test verdict   |    Bugs | Resolved | Resolved rate |
| ------------------- | ------: | -------: | ------------: |
| *fixed* (confirmed) |      23 |       13 |         56.5% |
| *can't tell*        |     210 |       34 |         16.2% |
| *not fixed*         |      33 |        2 |          6.1% |
| no patch produced   |      29 |        0 |          0.0% |
| **Total**           | **295** |   **49** |     **16.6%** |

> *ReproAgent* resolves 49 of 295 SWE-Bench Lite instances (16.6%) with a local 14B model. A *fixed* verdict is right 57% of the time, but 79% of patched bugs end with *can't tell*, which makes the lack of a usable check the largest open problem.

### RQ2: How much does each localization layer contribute to finding the faulty code?

**Motivation.** A small model cannot fix code it never sees. RQ2 measures how well each layer finds the code that the developers changed, so that we can attribute lost bugs to a layer.

**Approach.** On the 84-bug development set, we run each layer's evaluator against the gold patch: index coverage (the share of changed lines inside an indexed entity), retrieval hit@10 for each signal alone and fused, trace coverage (a gold function ran), and Layer 3's file and function hits compared with retrieval's top-ranked candidate. On a 52-bug run of the earlier `qwen3:4b` pipeline, we also name the first layer at which each unresolved bug was lost.

**Results.** ***Fusion and agents both matter.*** Table IV shows that the four retrieval signals differ widely, from 8.6% hit@10 for the graph walk to 50.6% for embeddings; fused, they reach 51.9%. The agents of Layer 3 then turn ranking into location. Retrieval's top candidate is in the right file for 52.4% of bugs and is a fixed function for 21.0%. After the explorer, writer, and reviewer, these rise to 73.8% and 60.5%. The execution trace ran a fixed function for 72.6% of traced bugs.

**TABLE IV:** Localization on the 84-bug development set. Source: `results/layer2_eval.json`, `results/layer3_eval.json`, `results/trace_eval.json`.

| Stage                    | Measure                                     |             Value |
| ------------------------ | ------------------------------------------- | ----------------: |
| 1 · Index                | gold changed lines inside an indexed entity |             93.7% |
| 2 · Retrieve, graph walk | fixed function in top 10                    |              8.6% |
| 2 · Retrieve, mentions   | fixed function in top 10                    |             32.1% |
| 2 · Retrieve, BM25       | fixed function in top 10                    |             34.6% |
| 2 · Retrieve, embeddings | fixed function in top 10                    |             50.6% |
| 2 · Retrieve, **fused**  | fixed function in top 10                    |         **51.9%** |
| Trace                    | a fixed function ran                        |             72.6% |
| Retrieval top 1          | right file / right function                 |     52.4% / 21.0% |
| 3 · Locate (agents)      | right file / right function                 | **73.8% / 60.5%** |

***Writing the change, not finding the code, is the bottleneck.*** Table V attributes each of the 52 bugs of the `qwen3:4b` run to the first layer that lost it. Ten bugs were lost before the fixer saw the right code (index, retrieval), and 8 were lost when the agents chose the wrong code. The largest group, 21 bugs, was lost with the right function located but the wrong change written. Scoring every candidate patch of that run showed that the model had written a correct fix for 10 bugs, but the vote among candidates picked it for only 6, which led us to drop voting for the tool-calling fixer.

**TABLE V:** First layer to lose each bug, 52-bug `qwen3:4b` run. Source: `results/failure_eval.json`, label `final`.

| Lost at                                           |   Bugs |
| ------------------------------------------------- | -----: |
| Resolved                                          |      6 |
| 1 · Index: fixed code is not an indexed entity    |      2 |
| 2 · Retrieve: not ranked                          |      6 |
| 2 · Retrieve: ranked, but not shown to the agents |      2 |
| 3 · Locate: shown, but the wrong code chosen      |      8 |
| 4 · Fix: the patch edits somewhere else           |      7 |
| 4 · Fix: right function, wrong change             | **21** |

> Fused retrieval reaches 51.9% hit@10, and the harness-driven agents raise function-level localization from 21.0% to 60.5%. Most bugs are lost after localization, when the model writes the wrong change.

### RQ3: How do the enforced rules and the repaired self-test contribute?

**Motivation.** Since most bugs are lost in the fixer, RQ3 asks whether the fixer's two main mechanisms — enforced rules and the self-test that drives them — do what they are meant to do. A rule such as "no unconfirmed submit" is only as good as the check that confirms.

**Approach.** We run three experiments. (1) *Rules in the prompt versus enforced:* with `qwen3:4b` on 19 bugs, we compare a baseline prompt with a prompt that adds fix guidelines. (2) *Is the self-test right?* We put the gold patch of each of the 41 hard bugs through `run_check` unchanged, and compare the check's verdicts on 114 real fixer patches with the official outcome. (3) *Repair:* we add the environment and unreached rules and the four-state verdict, re-measure the check on the same 114 patches, and re-run the fixer on the same 41 bugs (v2 → v3). We also ablate model-written reproduction tests in the check.

**Results.** ***Advice in the prompt did not help; enforcement changed behaviour.*** Adding fix guidelines to the prompt resolved 0 of 19 bugs, against 2 of 19 for the baseline. In the first 14B run, 38 of the 41 wrong fixes had been submitted without a passing check, which is what the enforced rules prevent.

***The original self-test was wrong more often than right.*** It confirmed the gold patch on only 8 of the 41 hard bugs: on most bugs a report line failed for environment reasons, or never reached the located code, and so counted against any patch. On 114 graded patches, only 45% of its *fixed* verdicts were right, and it recognised 38% of real fixes. The fixer was therefore often working against a broken signal: in 43 of 47 cases, a failed check led to no progress in the next one.

**TABLE VI:** The fixer's self-test before (v2) and after (v3) the repair. Top: verdict quality on 114 patches graded by the hidden tests. Bottom: the fixer on the 41 hard bugs. Source: `results/check_eval.json`, `results/layer4_eval.json` (labels `l4_qwen3_14b_v2`, `l4_qwen3_14b_v3`).

| Measure                                            |   v2 | v3 (final) |
| -------------------------------------------------- | ---: | ---------: |
| Precision: a *fixed* verdict is right              |  45% |    **75%** |
| Recall: real fixes recognised                      |  38% |    **69%** |
| Wrong accepts                                      |    6 |      **3** |
| Resolved (of 41 hard bugs)                         |    1 |      **2** |
| Wrong hand-ins (self-test *fixed*, officially not) |    3 |      **1** |
| Turns used                                         |  688 |    **539** |

***The repair made the check trustworthy, and the fixer cheaper and more honest.*** Table VI shows that precision rose from 45% to 75% and recall from 38% to 69%, with wrong accepts halved. On the 41 hard bugs, the v3 fixer resolved 2 (v2: 1), used 22% fewer turns, and handed in one wrong fix instead of three. One extra resolved bug among 41 is within run-to-run noise; the self-test gain, measured on 114 patches, is the stronger result. The ablation showed that model-written reproduction tests made the self-test *worse*, and a stricter variant rejected 2 correct fixes at a gate we set before running it, so the final setup disables them.

> Enforcement, not prompt advice, changes what a small model does — but only once the check it relies on is right. Two public-information rules and a four-state verdict raise self-test precision from 45% to 75% and recall from 38% to 69%.

### RQ4: What does it cost to run *ReproAgent* locally?

**Motivation.** Running locally removes API cost but not compute cost. RQ4 reports the resources the final setup uses, so that its practicality can be judged.

**Approach.** We measure three things for the 295-bug run. *Wall time per stage* comes from `runs/eval_300/l4_qwen3_14b_300/status.jsonl`, where the run script records the start and end of every stage for every bug. *Layer 3's model usage* (calls and tokens) comes from the agents' summary line for each bug in the run's `run.log`. *The fixer's usage* comes from each bug's `patch_report.json`. The run script reuses Layer 1–3 outputs that already exist (`--skip-existing`), and about 90 bugs had them from earlier development runs; their Layer 1–3 times are therefore near zero, and Layer 3's usage is reported over the 205 bugs whose agents ran fresh. All of these are *measured*. Separately, we *estimate* what the run would cost on rented hardware, by multiplying the measured wall time by an hourly rental rate for a comparable 24 GB GPU.

**Results.** ***A bug takes about three minutes end to end on one consumer GPU, with no API calls.*** Table VII breaks the run down by stage. A bug took 175.8 s on average (median 171 s), and the whole run took 14.6 hours of wall-clock time. The two model-driven layers dominate the pipeline's own time: Layer 3 took 48.3 s per freshly run bug, with 17.7 model calls, 36.4K prompt tokens, and 2.7K output tokens, and the fixer took 34.3 s, with 10.6 calls, 51.5K prompt tokens, and 1.3K output tokens. Indexing took 19.0 s on average, and tracing and retrieval took about 1–2 s each, with embeddings cached per repository. The largest single item is not *ReproAgent* itself but pulling each bug's SWE-Bench Docker image (66.3 s on average, 5.4 hours in total), which the run needs for tracing and grading. The fixer's context guard shrank a prompt that would otherwise have overflowed the 16K window in 35 of 295 bugs (11.9%). No step calls a hosted API, but the run is not free: it occupies a 24 GB GPU for its whole duration.

**TABLE VII:** Cost per bug on the 295-bug run (`qwen3:14b` and `nomic-embed-text`, one RTX 3090 Ti). Stage rows give the mean per bug: wall time is the mean (median) from `status.jsonl`, and model calls and tokens are the mean per bug. The last row gives totals for the whole run, summed over all bugs. † Layer 3's row is over the 205 bugs whose agents ran fresh; the other 90 bugs reused Layer 3 outputs from earlier runs and spent no Layer 3 tokens in this run. For the other stages, bugs that reused earlier outputs are included.

| Stage                            |   Wall time per bug | Model calls per bug | Prompt tokens per bug | Output tokens per bug |
| -------------------------------- | ------------------: | ------------------: | --------------------: | --------------------: |
| Pull the bug's Docker image      |       66.3 s (57 s) |                   – |                     – |                     – |
| 1 · Index                        |        19.0 s (9 s) |                   – |                     – |                     – |
| Trace                            |         1.2 s (0 s) |                   – |                     – |                     – |
| 2 · Retrieve (embeddings cached) |         2.1 s (2 s) |                   – |                     – |                     – |
| 3 · Locate (agents) †            |       48.3 s (47 s) |                17.7 |                 36.4K |                  2.7K |
| 4 · Fix                          |       34.3 s (22 s) |                10.6 |                 51.5K |                  1.3K |
| Official grading                 |        18.5 s (7 s) |                   – |                     – |                     – |
| **Whole bug**                    | **175.8 s (171 s)** |                     |                       |                       |
| **Whole run, total (295 bugs)**  |          **14.6 h** |         6,772 total |           22.7M total |           0.93M total |

***Estimated cloud cost.*** These figures are estimates from the measured wall time, not measurements. A rented RTX 3090 or 3090 Ti costs about \$0.13–\$0.50 per hour [19, 20]. At a representative \$0.25 per hour, a bug costs about \$0.012, the 14.6-hour run about \$3.65 (\$3.95 if the 90 bugs that reused Layer 3 outputs are charged a fresh run), and each resolved bug about \$0.075; at \$0.50 per hour, every figure doubles. The estimates exclude storage, network, provisioning, and idle time.

Table VIII places this cost next to the per-instance cost of a hosted-model agent reported in the reference study [12]. These rows are copied from that study and were **not run by us**. The token counts come from different tokenizers, so they show the order of magnitude rather than a direct comparison.

**TABLE VIII:** Average per-instance tokens and cost on SWE-Bench Lite. † Copied from [12] (Table V there), **not run by us**; hosted GPT-5-mini, whose API price includes the compute. ‡ **Estimate**: 175.8 s per bug at \$0.25 per GPU-hour [19, 20]. *ReproAgent*'s tokens are for one bug with every layer run fresh (Layer 3 plus the fixer, Table VII); this is above the run's total divided by 295 (≈77K), because 90 bugs reused Layer 3 outputs and spent no Layer 3 tokens.

| System                                       | Model       | Runs on               | Input tokens per instance | Output tokens per instance | API cost per instance | Est. GPU rental per instance |
| -------------------------------------------- | ----------- | --------------------- | ------------------------: | -------------------------: | --------------------: | ---------------------------: |
| Mini-SWE-Agent V2, original reports †        | GPT-5-mini  | hosted API            |                      331K |                         6K |               \$0.027 |                            – |
| Mini-SWE-Agent V2 + *Agentic-Base* reports † | GPT-5-mini  | hosted API            |                      327K |                        10K |               \$0.052 |                            – |
| Mini-SWE-Agent V2 + TrajSpec reports †       | GPT-5-mini  | hosted API            |                      475K |                        21K |               \$0.110 |                            – |
| ***ReproAgent*** (this paper)                | `qwen3:14b` | one local RTX 3090 Ti |                      ≈88K |                      ≈4.0K |                   \$0 |                   ≈\$0.012 ‡ |

> The whole 295-bug run took 14.6 hours on a single 24 GB GPU, about three minutes per bug, with no API calls; per bug, Layer 3 and the fixer together use about 28 model calls and 88K prompt tokens. On a rented GPU at an assumed \$0.25 per hour, we estimate the run would cost about \$3.65 (\$0.012 per attempted bug, \$0.075 per resolved bug), excluding storage and provisioning.

## VI. Threats to Validity

**Internal Validity.** Our results depend on the correctness of the benchmark build, the sandboxed traces, and our grading runner. To guard against leakage, the code snapshots carry no git history, the reports' `RootCause` field is removed, and only the evaluator reads the gold patches and hidden tests. Our grading reuses SWE-Bench's official test specifications, log parsers, and Docker images, and we validated every instance with its gold patch, keeping the 295 that pass. The self-test experiments use gold patches only to *measure* the check; the repaired rules use only public information. Model-level memorisation of public SWE-Bench issues by `qwen3:14b` remains a possible threat, as for any study built on pretrained language models.

**External Validity.** We evaluate only Python projects from SWE-Bench Lite, and resolution is concentrated in django and sympy. The tracing step needs a working environment per project, which we provide locally for three projects and via SWE-Bench images for the rest. Our results are for the Qwen3 family in Ollama; other open-weight models may respond differently to the same harness. The 4B and 14B runs used different bug sets, so only rows on the same set compare directly.

**Construct Validity.** "Resolved" follows the official SWE-Bench definition. The fixer comparisons in RQ3 rest on 41 bugs, where one bug is within run-to-run noise; we therefore treat the self-test measurement on 114 graded patches as the main evidence for the repair. Each configuration was run once, so we report no variance.

## VII. Conclusion

Repository-level issue resolution is usually studied with large hosted models, which hides how much the harness contributes. We presented *ReproAgent*, a harness in which every model runs locally on one GPU, control flow is deterministic, execution supplies the evidence, and the habits of a careful engineer are enforced rather than advised. Per-layer evaluators moved our attention from reproduction, to writing the change, to the fixer's own self-test, whose repair raised its precision from 45% to 75%. On all 295 valid SWE-Bench Lite instances, *ReproAgent* with `qwen3:14b` resolves 49 (16.6%) under the official grading. The evaluation also shows where a small model still falls short: it usually edits the right function but writes the wrong change, and for 79% of patched bugs the report gives no runnable line that can judge a fix. Future work should give the fixer a reliable signal in exactly those cases.

**Artifact availability.** Code, run scripts, every patch, trajectory, and grading log, and the per-layer metrics are available at https://github.com/keshavdubeyy/reproagent_autose.

## Use of AI Tools

As the course brief requires, we disclose the AI coding assistants used to build *ReproAgent* and to write this paper. The small language models inside the pipeline (`qwen3`, `nomic-embed-text`) are the system under study, not development assistants, and are not covered here.

**Tools.** We used **Claude Code**, Anthropic's agentic coding tool, running Claude Opus 5.5. Of the 163 commits on all branches of the repository, 124 (6–29 November 2026) carry its `Co-Authored-By` trailer; every one of them was committed by a team member. No other AI assistant was used.

**What it was used for.** Table IX counts the AI-assisted commits that touch each part of the repository (a commit can touch several).

**TABLE IX:** AI-assisted commits by area, from `git log --all` (commits with the Claude Code `Co-Authored-By` trailer).

| Area                               | Commits | Examples of the work                                                                                                                    |
| ---------------------------------- | ------: | --------------------------------------------------------------------------------------------------------------------------------------- |
| Pipeline code (`autose/`)          |      85 | porting and adapting the *context-engineering-v2* localization code, the enforced fixer, the self-test repair, the per-layer evaluators |
| Unit tests (`tests/`)              |      66 | the 110 tests that run without a model, GPU, or Docker                                                                                  |
| Result files (`results/`)          |      59 | evaluator outputs and experiment write-ups, e.g. the held-out statistics with Wilson intervals                                          |
| Run and build scripts (`scripts/`) |      33 | benchmark build and run scripts                                                                                                         |
| Documentation (`docs/`, README)    | 33 / 14 | ADRs, experiment reports, the README                                                                                                    |
| Benchmark (`benchmarks/`)          |      10 | the leak-free benchmark build                                                                                                           |
| Demo interface (`ui/`, `chat/`)    |       3 | the web interface for the live demonstration                                                                                            |

## References

1. J. Yang, C. E. Jimenez, A. Wettig, K. Lieret, S. Yao, K. Narasimhan, and O. Press, "SWE-agent: Agent-computer interfaces enable automated software engineering," *Advances in Neural Information Processing Systems*, vol. 37, 2024.
2. Y. Zhang, H. Ruan, Z. Fan, and A. Roychoudhury, "AutoCodeRover: Autonomous program improvement," in *Proc. 33rd ACM SIGSOFT Int. Symp. on Software Testing and Analysis (ISSTA)*, 2024, pp. 1592–1604.
3. I. Bouzenia, P. Devanbu, and M. Pradel, "RepairAgent: An autonomous, LLM-based agent for program repair," in *Proc. IEEE/ACM 47th Int. Conf. on Software Engineering (ICSE)*, 2025, pp. 2188–2200.
4. C. S. Xia, Y. Deng, S. Dunn, and L. Zhang, "Demystifying LLM-based software engineering agents," *Proc. ACM on Software Engineering*, vol. 2, no. FSE, 2025, pp. 801–824 (Agentless; arXiv:2407.01489).
5. C. E. Jimenez, J. Yang, A. Wettig, S. Yao, K. Pei, O. Press, and K. Narasimhan, "SWE-bench: Can language models resolve real-world GitHub issues?" in *Int. Conf. on Learning Representations (ICLR)*, 2024.
6. Z. Yu, H. Zhang, Y. Zhao, H. Huang, M. Yao, K. Ding, and J. Zhao, "OrcaLoca: An LLM agent framework for software issue localization," *arXiv preprint arXiv:2502.00350*, 2025.
7. X. Wang, B. Li, Y. Song, F. F. Xu, X. Tang, M. Zhuge, J. Pan, Y. Song, B. Li, J. Singh *et al.*, "OpenHands: An open platform for AI software developers as generalist agents," in *Int. Conf. on Learning Representations (ICLR)*, 2025.
8. Qwen Team, "Qwen3 technical report," *arXiv preprint arXiv:2505.09388*, 2025.
9. Z. Nussbaum, J. X. Morris, B. Duderstadt, and A. Mulyar, "Nomic Embed: Training a reproducible long context text embedder," *Transactions on Machine Learning Research*, 2025 (arXiv:2402.01613).
10. SWE-agent team, "mini-swe-agent: The minimal AI software engineering agent," https://github.com/SWE-agent/mini-swe-agent, 2025.
11. S. Robertson and H. Zaragoza, "The probabilistic relevance framework: BM25 and beyond," *Foundations and Trends in Information Retrieval*, vol. 3, no. 4, pp. 333–389, 2009.
12. S. M. F. Al Fahim, M. N. Rafi, M. Ahasanuzzaman, Z. Ma, D. J. Kim, S. Wang, and T.-H. Chen, "Bug report specification refinement with trajectory guidance for automated program repair," *arXiv preprint arXiv:2607.07882*, 2026.
13. Z. Chen *et al.*, "LocAgent: Graph-guided LLM agents for code localization," in *Proc. 63rd Annual Meeting of the Association for Computational Linguistics (ACL)*, 2025 (arXiv:2503.09089).
14. S. M. F. Al Fahim, "context-engineering-v2," GitHub repository, https://github.com/FarahAlFahim/context-engineering-v2, commit 1c65307, 2026.
15. Y. Liu, P. Gao, X. Wang, J. Liu, Y. Shi, Z. Zhang, and C. Peng, "MarsCode Agent: AI-native automated bug fixing," *arXiv preprint arXiv:2409.00899*, 2024.
16. X. Meng, Z. Ma, P. Gao, and C. Peng, "An empirical study on LLM-based agents for automated bug fixing," *arXiv preprint arXiv:2411.10213*, 2024.
17. AutoSE-Labs, "autose," GitHub repository, https://github.com/AutoSE-Labs/autose, design records DR-007, DR-016, and DR-022, 2026.
18. J. Pan, X. Wang, G. Neubig, N. Jaitly, H. Ji, A. Suhr, and Y. Zhang, "Training software engineering agents and verifiers with SWE-Gym," in *Proc. 42nd Int. Conf. on Machine Learning (ICML)*, 2025 (arXiv:2412.21139).
19. RunPod, "GPU cloud pricing," https://www.runpod.io/pricing, accessed 29 November 2026.
20. ComputePrices, "RTX 3090 price on Vast.ai," https://computeprices.com/providers/vast/gpus/rtx3090, accessed 29 November 2026 (Vast.ai marketplace offers; live prices at https://vast.ai/pricing/gpu/RTX-3090).
