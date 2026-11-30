# ReproAgent: what we built, what we tried, and what we learned

AutoSE course project, *Build Your Own Harness*. Team: Keshav Dubey, Rishabh Singh, Aasritha Kalluri.

This document tells the whole story of the project, from the proposal to the final 295-bug run. It covers what we
set out to do, how the design changed and why, each experiment and its result, what didn't work, and what is still
open. The [README](../README.md) explains how to run the system; the documents linked at the end have the full
details of each experiment.

---

## 1. The problem

A developer receives a bug report: an issue written in plain language, often with a code snippet and a description
of what went wrong. Turning it into a fix takes three steps. First, find the faulty code in a repository of
thousands of functions. Then understand why it is wrong. Finally, change it without breaking anything else.

Coding agents built on large hosted models now resolve a good share of real issues (benchmarks such as SWE-bench).
But they send the code to a hosted service, cost money per call, and need large models. **We asked whether a
small model running locally can do the same job, and how much a well-designed harness can make up for a small
model's weaknesses.**

Small models (3B to 14B parameters) have specific weaknesses:
- **Short context:** 8K to 16K tokens, and Ollama silently drops the start of a prompt that doesn't fit.
- **Losing track:** in long agent loops they repeat themselves, forget what they've tried and stop early.
- **Overconfidence:** they say a fix works without checking it.
- **Big rewrites:** asked to fix one line, they often rewrite a whole function.

Our approach is to put the control flow in deterministic Python and give the model only narrow, checked roles. The
system relies on running real code rather than on what the model says, and it enforces the habits of a careful
engineer as rules.

---

## 2. Timeline

```mermaid
timeline
    title Project timeline (2026)
    October : Proposal - ReproAgent, reproduce a bug before fixing it
    6 November : Mid-term - ReproAgent prototype on qwen2.5-coder 3B, 20 small bugs
    21-24 November : v1 on SWE-bench Lite - knowledge package, graph search, blackboard, qwen3 8B
    25-27 November : v1 held-out test - reproduce-first gate blocks most fixes, redesign begins
    25-27 November : Four-layer pipeline - index, retrieve, trace, locate, fix with qwen3 4B
    27-28 November : qwen3 14B - enforced fixer rules, self-test diagnosed and repaired
    28-29 November : Final run on all 295 valid bugs, live demo
```

### Phase 1: Proposal (October)

We proposed **ReproAgent**. Before fixing a bug, the agent writes a test that reproduces it. That test then guides
the fix and proves it works. The idea follows how developers work: first make the bug happen, then fix it, then
check that the test passes.

### Phase 2: Mid-term prototype (6 November)

We built ReproAgent with `qwen2.5-coder:3b` on a laptop CPU. It was tested on 20 bugs: 12 real bugs from BugsInPy
and 8 seeded bugs in a small shop application, *ShopCart*.

| Hypothesis | Result |
|---|---|
| H1: code context helps reproduction | **Supported.** 14/20 valid reproductions with context vs. 7/20 without |
| H2: execution feedback and retries help | **Supported.** 14/20 vs. 9/20 single-shot |
| H3: a reproduction test helps fixing | **Supported, mainly as a check.** 7 of 17 reproduced bugs fixed. Without the test, 7 of 11 accepted patches were wrong |
| Baseline (a simple prompt) | 6/20 valid reproductions |

The main lesson: **a reliable check matters as much as the fix itself.** Without the reproduction test, the agent
couldn't tell a fix from a guess. This lesson came back at the end of the project.

### Phase 3a: Scaling ReproAgent to SWE-bench Lite (21–27 November)

After the mid-term, we moved to a real benchmark, **SWE-bench Lite**: 300 real GitHub issues from 12 large Python
projects such as Django, sympy and matplotlib. Each issue is graded by hidden tests in an official Docker image.

**Building the benchmark first.** We built it so that the answer key can't leak:
- **Validated:** each of the 300 bugs was checked to fail on the buggy code and pass with the real fix. 295 are valid.
- **No leaked answers:** the code snapshots have no git history. The bug reports keep the real issue text and the
  reproduction fields, but drop a `RootCause` field that would give away the answer.
- **Separate grading:** only the evaluator reads the gold patches and hidden tests.

**v1 (branches `v1/*` and `feat/agent-skeleton`, `qwen3:8b`).** We scaled ReproAgent up:
- a SQLite *knowledge package* per repository, with hybrid and graph search
- control-flow and data-flow analysis with program slicing
- a file blackboard with schema checks
- an independent reviewer and a loop controller

Search improved a lot: the right function appeared in the top 10 for 57% of bugs, up from 24% with the mid-term
keyword search. **But end-to-end results were poor:**
- **40-bug ablation:** at most 1 bug resolved, in any configuration.
- **20 held-out bugs:** the full reproduce-first pipeline resolved **1 of 20**. Letting the fixer skip the
  reproduction gate resolved **3 of 20**.

On real projects, the small model could rarely write a test that reproduced the bug for the right reason. Because
every fix waited for that test, the reproduction step became the bottleneck. We also tried two smaller variants, a
minimal harness and a tool harness (branches `v2/*`), and shelved both.

### Phase 3b: The four-layer redesign (25–27 November)

We rebuilt the system on `main`. The new design **finds the code first, by search and by execution, and fixes it
second.** Reproduction tests became optional. Parts of the design are ported from *context-engineering-v2*, an
earlier multi-agent bug-localisation system.

| Layer | What it does | Key result (84 bugs) |
|---|---|---|
| 1 · Index | Every class, function and method, and how they relate | 93.7% of the fix's lines fall inside an indexed entity |
| 2 · Retrieve | Four ranking signals fused together | The right file is in the top 5 for 73.8% of bugs |
| Trace | Runs the report's own example and records what ran | A fixed function ran for 72.6% of bugs |
| 3 · Locate | Explorer, report and reviewer agents, run by the harness | The right function for 60.5% of bugs, vs. 21.0% from search alone |
| 4 · Fix | Edits only the located functions, checked by running code | see below |

**Each layer has its own evaluator.** When a bug is lost, we can name the layer that lost it. This shaped every
later decision.

With `qwen3:4b`, the fixer sampled 8 candidate patches and chose one by a vote on how they behaved. It resolved
**6 of 52 bugs** (11.5%) and later **11 of 83** (13.3%). The loss analysis showed the bottleneck had moved:

> On the 52-bug run, 21 bugs were lost at **"right function, wrong change"**: the largest group by far. Finding the
> code was no longer the main problem; writing the change was.

Scoring every candidate showed that the model wrote a correct fix for 10 bugs, but the vote picked it for only 6.

### Phase 3c: A larger model and an enforced fixer (27–28 November)

Moving to a desktop GPU (RTX 3090 Ti, 24 GB) let us run `qwen3:14b` with a 16K context, using a tool-calling fixer
(`view_code`, `replace`, `write_function`, `run_check`, `submit`). On 84 bugs it resolved **12 (14.3%)**.

We then looked at the 41 bugs where the 14B fixer edited the right function but got the change wrong. **38 of those
41 had been submitted without a passing check.** So we turned the expectations into rules the harness enforces
([ADR 0014](adr/0014-enforce-the-fixing-invariants.md)):
1. State a root cause before editing.
2. Keep edits proportionate.
3. No submit until the self-test confirms the fix.
4. Keep the best attempt, not the last.

### Phase 3d: Is the self-test telling the truth? (28 November)

The enforced fixer still struggled, so we asked a more basic question: **is the fixer's own self-test right?**

We put the developers' real fixes (gold patches) through it, and compared its verdicts on 114 real patches with the
official hidden tests ([trajectory report](fixer-trajectory-report.md)):
- **It rejected most correct fixes.** The gold patch passed the self-test on only 8 of 41 bugs.
- **It accepted wrong ones.** Only 45% of its "fixed" verdicts were right.
- **The fixer often worked against a broken signal.** In 43 of 47 cases, a failed check led to no progress in the
  next one, partly because the check couldn't show progress at all.
- **Where the turns went:** 49% reading and explaining, 33% editing, 15% testing. 43% of tool calls produced
  nothing new.

**The repair** ([report](check-repair-experiment-1.md)) used only public information:
- **Environment rule:** a report line that fails for environment reasons (a missing module, a removed option)
  can't judge a fix, so it's excluded.
- **Unreached rule:** a report line that never runs the located code can't judge a fix either.
- **Four-state verdict:** *fixed / partly fixed / can't tell / not fixed*, with the excluded lines named.

An ablation showed that the model-written reproduction tests made the self-test *worse*, so the final setup turns
them off. A stricter version of those tests was tried and stopped at a gate we fixed before the run: it rejected 2
correct fixes ([report](strict-tests-step2.md)).

| Self-test on 114 graded patches | Before | After |
|---|--:|--:|
| Precision: a "fixed" verdict is right | 45% | **75%** |
| Recall: real fixes recognised | 38% | **69%** |
| Wrong accepts | 6 | **3** |

With the repaired check, the fixer (v3) resolved 2 of the 41 hard bugs (v2: 1). It used 539 turns instead of 688,
and its wrong hand-ins fell from 3 to 1 ([report](fixer-v3-step1.md)).

### Phase 3e: The final run and the demo (28–29 November)

The final setup, `qwen3:14b` with `--enforce --verdict4 --no-repro`, ran on **all 295 valid SWE-bench Lite bugs**.
For the 9 projects without a local environment, the self-test ran inside each bug's own SWE-bench image.

> **Final result: 49 of 295 bugs resolved (16.6%)**, graded by the official SWE-bench hidden tests, with
> every model running locally.

Every patch, fixer trajectory and grading log is in [runs/eval_300/](../runs/eval_300/). A live demo server runs the
whole pipeline on a bug you choose and streams every tool call to a web page. Two recorded sessions show one success
(`sympy__sympy-13480`) and one failure (`mwaskom__seaborn-2848`).

---

## 3. Our technical contributions

1. **A local-only harness for issue resolution on SWE-bench Lite.** Every model (`qwen3:4b` to `qwen3:14b`, plus
   `nomic-embed-text`) runs in Ollama on one GPU, and grading uses the official SWE-bench method.
2. **Layered localisation for small models.** A structural index, four fused retrieval signals and execution
   traces feed agents whose checkpoints the harness drives. On the 84-bug set, the agents find the right function
   for 60.5% of bugs, against 21.0% for search alone.
3. **Execution traces as wording-independent evidence.** Running the report's example in a sandbox shows which
   functions actually ran.
4. **An enforced fixer.** The rules are enforced by the harness, not written as prompt advice.
5. **A diagnosis and repair of the fixer's self-test.** We measured the check against gold patches and the hidden
   tests. Two public-only rules and a four-state verdict raised its precision from 45% to 75%.
6. **An evaluator for every layer, with leak-free grading.** Every lost bug can be traced to the layer that lost
   it, and no pipeline code can read the answer key.

---

## 4. What did not work (and what it taught us)

| Tried | Result | Lesson |
|---|---|---|
| **Reproduce first**, then fix (mid-term and v1) | 1 of 20 held-out bugs; 3 of 20 when skipping the gate | On real projects, a small model rarely writes a test that reproduces the bug for the right reason. Gating the fix on it blocks most fixes. |
| **Model-written reproduction tests** as the fixer's check | They made the self-test worse | A wrong test is worse than no test: it rejects correct fixes. |
| **Strict reproduction tests** | Stopped at the gate: rejected 2 correct fixes | Stricter isn't more accurate when the test itself can be wrong. |
| **Fix-guideline rules in the prompt** (4B A/B) | 0 of 19 resolved, vs. 2 of 19 without | Advice in the prompt is not the same as enforcement. |
| **Voting among candidates** (4B) | A correct candidate existed for 10 bugs; the vote picked it for 6 | Selection loses fixes that generation found. |
| **Enforcing rules alone** (14B v2) | 1 of the 41 hard bugs | Rules can't help while the check they rely on is wrong. Fixing the check came next. |
| **Code-graph search on its own** | 8.6% hit@10 | Useful only as one signal among several. |

---

## 5. Limitations and open problems

- **"Can't tell" bugs.** On 23 of the 41 hard bugs, the report has no runnable line that can judge a fix, so the
  fixer works blind. None of those 23 was fixed. This is the largest open problem.
- **Writing the change.** Even with the right function located, the model often writes the wrong change and makes
  little progress after a failed check.
- **Small samples and noise.** One extra fixed bug among 41 is within run-to-run noise. The self-test gain rests on
  114 graded patches and is the stronger result.
- **Comparisons across bug sets.** The 4B and 14B runs used different bug sets. Only the rows on the same set
  compare directly.
- **4B raw outputs not committed.** The 4B runs' grades are in `results/`, but their patches and trajectories are
  not in the repository.
- **Scope.** Python and SWE-bench Lite only. Some projects need a dedicated trace environment.

---

## 6. Lessons learned

1. **Measure each layer, not only the end result.** Per-layer evaluators found every bottleneck: reproduction in
   v1, then writing the change, then the self-test.
2. **Check the checker.** A fixer can only improve as far as its own signal is right. Our biggest single gain came
   from fixing the self-test, not the fixer.
3. **Enforce, don't advise.** Prompt advice changed little. Rules the harness enforces changed what the model did.
4. **Execution beats wording.** Traces and running checks gave evidence the model couldn't talk its way around.
5. **Keep the answer key away from the system.** Separating public and private data from the first commit made
   every number trustworthy.
6. **Small models need a short leash.** Short checkpoints that the harness runs worked better than long free agent
   loops.

---

## 7. Where everything is

| What | Where |
|---|---|
| How to run it | [README](../README.md) |
| Final state of the fixer | [final-summary.md](final-summary.md) |
| Experiments | [fixer-trajectory-report.md](fixer-trajectory-report.md) · [check-repair-experiment-1.md](check-repair-experiment-1.md) · [fixer-v3-step1.md](fixer-v3-step1.md) · [strict-tests-step2.md](strict-tests-step2.md) |
| Design decisions | [adr/](adr/) and the README's *Key design decisions* |
| Metrics | [results/](../results/) |
| Run outputs | [runs/](../runs/) |
| Earlier designs | git branches `mid-term` (ReproAgent), `v1/stable` and `v1/reliability` (v1 on SWE-bench), `v2/*` (shelved harnesses) |
| Course brief | [course/project-brief.md](course/project-brief.md) |
