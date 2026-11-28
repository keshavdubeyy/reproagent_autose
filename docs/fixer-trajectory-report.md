# Where the fixing model spends its 18 turns

Trajectory study of the Layer 4 fixer (`qwen3:14b`, profile `slm14`, `--enforce`) on the 41 bugs of the
`l4_qwen3_14b_v2` run. Date: 2026-11-28. Branch: `exp/fixer-trajectory`. Data: `runs/trajectory_v2/out/`.

> **Warning.** Layer 4's internal check is not a reliable proxy for official bug resolution. It rejects most
> correct patches and accepts incorrect ones (Sections 10 and 11). Any model comparison that relies on this
> check should be treated as inconclusive.

## Summary

- The fixer is **not** mainly lost in investigation. On the 23 bugs that Layer 3 localized correctly, its final
  edit lands within 5 lines of a gold-patch change in 19 of them.
- It fails at **writing the change**. 19 of those 23 bugs never fixed a single bug line in any check.
- **Test feedback does not lead to progress.** In 43 of 47 cases, the next check fixed exactly as many bug lines
  as the previous one. After a failed check, the model reads code or restates its cause; it rarely tries a
  different edit.
- **43% of all tool calls produce nothing new**: code that was already shown, causes repeated word for word,
  edits that fail or change nothing, and checks with nothing new to test.
- Turns split as **49% reading and explaining, 33% editing, 15% testing, 3% other**.
- **The check itself is unreliable on most of these bugs (Section 10).** The gold patch passes the fixer's own
  check on only 8 of 41 bugs. On the other 33, a correct fix would still be reported as "not fixed". Much of
  the "no progress after feedback" above happened against a signal that could not show progress.
- **It also accepts wrong patches (Section 11).** On 114 real fixer patches graded by the hidden tests, only 45% of
  the check's "fixed" verdicts were right (5 of 11), and it accepted 38% of the real fixes (5 of 13).
- **Where it fails, and where it holds (Section 12).** On the 8 bugs where it rejected a real fix, it rejects the
  gold patch too: repro tests that a correct fix doesn't pass, and an all-or-nothing rule that one unreached
  report line can block. On the 3 bugs whose inputs are sound, it agreed with the hidden tests on all 17 patches
  graded, including near-identical cut-down fixes.

## 1. Setup

The fixing stage of the v2 run was re-run with no changes except logging:

- same 41 bugs
- same model (`qwen3:14b`) and profile (`slm14`, 18 turns, `enforce` on)
- same validated reproduction tests, copied from `runs/eval_qwen3_14b_v2/out/`
- same Layer 1–3 outputs

The logging only observes. It doesn't change any prompt, tool result or the choice of the kept attempt
(`tests/patch/test_trajectory.py::test_recording_does_not_change_the_result`).

**How closely the re-run matches v2.** The temperature is 0, but Ollama is not fully deterministic. 28 of the 41
bugs (17 of 23 located) ended with exactly the same final patch as v2. The other 13 drifted. So the figures below
describe this re-run, which is a close but not exact copy of v2. The v2 results themselves are unchanged
(commit `b801798` on `final-sub`).

**Gold patches** (`benchmarks/swe_bench_lite/private/swebench_harness.json`) were used only in this analysis,
in Section 6. The fixer never saw them.

## 2. What was recorded

The tool loop (`autose/patch/toolmode.py:tool_loop`) now writes a `trajectory` into each `patch_report.json`.
For every turn it records:

- the model's text, its output tokens, and whether the context had to be shortened
- each tool call (at most 3 per turn), with its arguments and its result
- whether the code changed
- for a check: bug lines fixed of total, regressions, newly broken lines, whether this became the best attempt,
  and any code paged in
- an **outcome** label for the call, from the state before and after it:

| Group | Outcomes | Meaning |
|---|---|---|
| Reading & explaining | `view` | reads a function it has not seen in this form |
| | `view_in_prompt` | reads a function whose unchanged code is already in the task prompt |
| | `view_repeat` | reads exactly the same code again |
| | `view_unknown` | asks for a function it may not view |
| | `cause_recorded` / `cause_repeat` / `cause_rejected` | states a root cause / the same text as the last one / one rejected as incomplete |
| Editing | `edit_applied` | the code changed |
| | `edit_error` | refused: the text to replace was not found, the code doesn't parse, or the function isn't allowed |
| | `edit_noop` | accepted, but nothing changed |
| | `edit_refused_no_cause` / `edit_refused_large` | refused by the enforcement rules |
| Testing | `check_ran` | the code was tested |
| | `check_nothing_new` / `check_no_change_yet` | test requested with nothing new to test / before any edit |
| Other | `submit_refused`, `submitted`, `nudged` | hand-ins, and turns with no tool call |

The summary tool is `python -m autose.patch.trajectory runs/trajectory_v2/out`. Adding `--turns <id>` prints
one bug turn by turn.

## 3. Where the turns go

678 tool calls over 41 bugs (35 of them used all 18 turns).

| Outcome | Calls | Share | Produces something new? |
|---|--:|--:|---|
| `cause_recorded` | 126 | 19% | yes (a hypothesis) |
| `edit_applied` | 103 | 15% | yes |
| `edit_error` | 92 | 14% | **no** |
| `check_ran` | 84 | 12% | yes |
| `view` | 75 | 11% | yes |
| `view_in_prompt` | 46 | 7% | **no** |
| `view_repeat` | 29 | 4% | **no** |
| `cause_repeat` | 28 | 4% | **no** |
| `edit_noop` | 26 | 4% | **no** |
| `view_unknown` | 17 | 3% | **no** |
| `nudged` (no tool call) | 14 | 2% | **no** |
| `cause_rejected` | 13 | 2% | **no** |
| `check_no_change_yet` | 10 | 1% | **no** |
| `check_nothing_new` | 8 | 1% | **no** |
| `submit_refused` | 6 | 1% | **no** |
| `submitted` | 1 | 0% | yes |

**289 of the 678 calls (43%) produce nothing new.** The 23 located bugs look the same: `edit_error` is 17%
there, `edit_applied` 17%, `check_ran` 13%.

By group: **reading & explaining 49%, editing 33%, testing 15%, other 3%**.

## 4. The patterns behind the waste

**Turn 0 is almost always wasted.** In 37 of 41 bugs, the first call reads code that is already in the task
prompt. In the other 4, it asks for a function it may not view.

**Edits fail, and failed edits get repeated.** There were 92 failed edits:

- 72 gave text to replace that doesn't match the file:
  - 15 used lines that the model's own earlier edit had already replaced. It edits code it last saw before
    changing it.
  - 6 copied only part of a line, or left out a character, for example a closing `)`.
  - The rest don't match the file in any form.
- 16 produced code that no longer parses. sympy-11400 spent 13 turns this way rewriting `_print_Piecewise`
  with bad indentation and never applied a single edit.
- 4 were other errors: an empty text to replace, or a function it may not edit.

**34 of the 92 were exact copies of the edit that had just failed.**

**Some bugs never get tested at all.** Four bugs reached no check: pallets/flask-5063 (15 failed edits for 1
that applied), sympy-11400, sympy-20154 and sympy-23191. sympy-23191 had its context shortened in 14 of its 19
model calls.

**Root causes are restated, not revised.** 28 statements repeat the previous one word for word. Causes come
every 3–4 turns in a fixed rhythm: state the cause, edit, test, read.

## 5. What the model does with test feedback

| Next check, compared with the one before | Count |
|---|--:|
| same number of bug lines fixed | 43 |
| more | 3 |
| fewer | 1 |

Its first action after a check that didn't confirm the fix:

| Action | Count |
|---|--:|
| read code (`view`) | 38 |
| state a cause (`cause_recorded`) | 20 |
| `cause_rejected` | 6 |
| `view_unknown` | 4 |
| `view_repeat` | 4 |
| `cause_repeat` | 2 |
| a hand-in | 2 |

On the 23 located bugs:

- 3 reached a fix where all bug lines pass (17139, 18199, 16988).
- 1 fixed some bug lines (13177: 1 of 3).
- **19 never fixed one.**

## 6. Is it editing the right place? (located bugs vs. gold patch)

Line numbers are the starts of the diff hunks (each start includes about 3 lines of context), so the distances
are approximate. A gold hunk counts as covered when our patch has a hunk in the same file within 10 lines of it.

| Bug | Gold patch changes (line) | Our final patch changes (line) | Nearest distance | Gold hunks covered |
|---|---|---|--:|---|
| mwaskom__seaborn-2848 | _oldcore.py:149 | _oldcore.py:154 | 5 | 1 of 1 |
| mwaskom__seaborn-3407 | axisgrid.py:1472 | axisgrid.py:1487 | 15 | 0 of 1 |
| pallets__flask-4045 | blueprints.py:188, blueprints.py:360 | blueprints.py:188 | 0 | 1 of 2 |
| pallets__flask-4992 | config.py:234, config.py:244, config.py:254 | config.py:234, config.py:261 | 0 | 3 of 3 |
| pallets__flask-5063 | cli.py:9, cli.py:989 | cli.py:1018 | 29 | 0 of 2 |
| sympy__sympy-11400 | ccode.py:231 | (no patch) | — | 0 of 1 |
| sympy__sympy-13043 | intpoly.py:556, intpoly.py:569, intpoly.py:593 | intpoly.py:569, intpoly.py:593 | 0 | 2 of 3 |
| sympy__sympy-13177 | mod.py:39 | mod.py:39 | 0 | 1 of 1 |
| sympy__sympy-13773 | common.py:1973, common.py:2066 | common.py:1973, common.py:2021, common.py:2133 | 0 | 1 of 2 |
| sympy__sympy-15011 | lambdify.py:700, lambdify.py:725, lambdify.py:739 | lambdify.py:726 | 1 | 1 of 3 |
| sympy__sympy-15345 | mathematica.py:31, mathematica.py:101 | mathematica.py:57 | 26 | 0 of 2 |
| sympy__sympy-15678 | util.py:570 | util.py:565 | 5 | 1 of 1 |
| sympy__sympy-16988 | sets.py:1260 | sets.py:1265 | 5 | 1 of 1 |
| sympy__sympy-17139 | fu.py:500 | fu.py:501 | 1 | 1 of 1 |
| sympy__sympy-17655 | point.py:278 | point.py:275 | 3 | 1 of 1 |
| sympy__sympy-18189 | diophantine.py:182 | diophantine.py:180 | 2 | 1 of 1 |
| sympy__sympy-18199 | residue_ntheory.py:2, residue_ntheory.py:742, residue_ntheory.py:771 | residue_ntheory.py:771 | 0 | 1 of 3 |
| sympy__sympy-18621 | blockmatrix.py:301 | blockmatrix.py:244, blockmatrix.py:301 | 0 | 1 of 1 |
| sympy__sympy-19254 | factortools.py:124 | factortools.py:129, factortools.py:138 | 5 | 1 of 1 |
| sympy__sympy-20154 | iterables.py:1738, iterables.py:1802, iterables.py:1842 | iterables.py:1802, iterables.py:1951 | 0 | 1 of 3 |
| sympy__sympy-20639 | pretty.py:1902, pretty.py:1915, pretty.py:1954 | pretty.py:1954 | 0 | 1 of 3 |
| sympy__sympy-21171 | latex.py:1968 | latex.py:648, latex.py:1969, latex.py:2709 | 1 | 1 of 1 |
| sympy__sympy-24909 | prefixes.py:6, prefixes.py:85, prefixes.py:103 | prefixes.py:85 | 0 | 1 of 3 |

- **19 of 23** final patches change code within 5 lines of a gold change.
- **11 of 23** cover every gold hunk. Most of the rest change one place where the gold patch changes 2 or 3.
- So the model usually finds **where** to edit. What it writes there doesn't fix the bug lines, and it often
  misses the other places the fix needs.

## 7. One bug, turn by turn: seaborn-2848

Its final patch is identical to v2's. The gold change is at `_oldcore.py:149`.

| Turn | Call | Outcome |
|--:|---|---|
| 0 | view_code(_lookup_single) | `view_in_prompt` |
| 1 | state_cause(_lookup_single) | `cause_recorded` |
| 2 | replace(_lookup_single) | `edit_applied`, line 157 (the right place) |
| 3 | run_check | `check_ran`: 0 of 5 bug lines, the same error still raised; 2 functions paged in |
| 4 | view_code(comp_data) | `view` |
| 5 | view_code(iter_data) | `view` |
| 6 | state_cause(comp_data) | `cause_recorded` (moves away from the right function) |
| 7 | replace(comp_data) | `edit_noop` |
| 8 | replace(comp_data) | `edit_error` (text not found) |
| 9 | replace(comp_data) | `edit_error` (same edit again) |
| 10 | view_code(comp_data) | `view_repeat` |
| 11 | replace(comp_data) | `edit_error` |
| 12 | view_code(iter_data) | `view_repeat` |
| 13 | state_cause(iter_data) | `cause_recorded` |
| 14 | replace(iter_data) | `edit_applied`, but at line 1098, which is inside `comp_data` (see Section 8) |
| 15 | run_check | `check_ran`: 0 of 5 bug lines |
| 16 | view_code(_lookup_single) | `view` |
| 17 | state_cause(comp_data) | `cause_recorded`, then the turns run out |

The first edit was in the right function. The check said the same error is still raised. The harness then paged
in two more functions, and the model spent the remaining 14 turns on them. It never went back to refine its
first edit.

## 8. Edit-tool findings

- **Matching is correct.** All 21 refused replaces whose text appears in the original file were the model's
  mistakes: 15 used lines its own earlier edit had already replaced, and 6 copied part of a line.
- **Edits silently move to another function.** If the text isn't found in the named function,
  `apply_edits` (`autose/patch/edits.py:270-276`) tries the other targets and applies the edit wherever the text
  matches. The tool loop then shows the named function, unchanged, under "The function now reads". This happened
  in 1 of 74 applied replaces (seaborn-2848, turn 14), so it is a minor issue.
- **Two bugs had no bug lines to confirm.** On sympy-21171 and sympy-13471, the original code shows no bug line
  (0 of 0), so "bug lines fixed" can't measure progress there.

## 9. Per bug

"Located" = Layer 3 named the gold function (strict hit in `results/layer3_eval.json`; 13 bugs were never graded
there and show as blank). The four group columns count turns; a turn with several calls is split between them.

| Bug | Located | Turns | Ended | Read/explain | Edit | Test | Other | Checks | Edits ok / failed | Best bug lines fixed | Same patch as v2 |
|---|---|--:|---|--:|--:|--:|--:|--:|--:|--:|---|
| mwaskom__seaborn-2848 | yes | 18 | out of turns | 10 | 6 | 2 | 0 | 2 | 2 / 4 | 0 of 5 | yes |
| mwaskom__seaborn-3407 | yes | 18 | out of turns | 10 | 5 | 3 | 0 | 2 | 3 / 2 | 0 of 2 | no |
| pallets__flask-4045 | yes | 18 | out of turns | 7 | 2 | 4 | 5 | 1 | 1 / 1 | 0 of 2 | no |
| pallets__flask-4992 | yes | 18 | out of turns | 8 | 6 | 4 | 0 | 4 | 4 / 2 | 0 of 5 | yes |
| pallets__flask-5063 | yes | 18 | out of turns | 2 | 16 | 0 | 0 | 0 | 1 / 15 | — | yes |
| sympy__sympy-11400 | yes | 18 | out of turns | 2 | 13 | 1 | 2 | 0 | 0 / 13 | — | yes |
| sympy__sympy-11897 |  | 18 | out of turns | 9 | 4 | 4 | 1 | 3 | 3 / 1 | 0 of 5 | no |
| sympy__sympy-12419 |  | 18 | out of turns | 10 | 6 | 2 | 0 | 1 | 2 / 4 | 0 of 2 | no |
| sympy__sympy-12454 |  | 8 | fix confirmed | 2 | 5 | 1 | 0 | 1 | 1 / 4 | 2 of 2 | yes |
| sympy__sympy-13043 | yes | 18 | out of turns | 8 | 7 | 3 | 0 | 3 | 3 / 4 | 0 of 2 | yes |
| sympy__sympy-13177 | yes | 18 | out of turns | 6 | 11 | 1 | 0 | 1 | 1 / 10 | 1 of 3 | yes |
| sympy__sympy-13471 |  | 8 | handed in | 3 | 2 | 2 | 1 | 2 | 2 / 0 | 0 of 0 | yes |
| sympy__sympy-13773 | yes | 18 | out of turns | 10 | 4 | 3 | 1 | 2 | 4 / 0 | 0 of 5 | yes |
| sympy__sympy-14396 |  | 18 | out of turns | 13 | 4 | 1 | 0 | 1 | 1 / 3 | 0 of 4 | no |
| sympy__sympy-14817 |  | 18 | out of turns | 11 | 4 | 3 | 0 | 3 | 3 / 1 | 0 of 3 | yes |
| sympy__sympy-15011 | yes | 18 | out of turns | 9 | 7 | 2 | 0 | 2 | 2 / 5 | 0 of 2 | yes |
| sympy__sympy-15345 | yes | 18 | out of turns | 9 | 7 | 2 | 0 | 1 | 2 / 5 | 0 of 5 | no |
| sympy__sympy-15609 |  | 18 | out of turns | 11 | 5 | 1 | 1 | 1 | 2 / 3 | 0 of 6 | yes |
| sympy__sympy-15678 | yes | 18 | out of turns | 7 | 7 | 4 | 0 | 4 | 5 / 2 | 0 of 7 | no |
| sympy__sympy-16281 |  | 18 | out of turns | 14 | 1 | 3 | 0 | 1 | 1 / 0 | 0 of 1 | yes |
| sympy__sympy-16988 | yes | 18 | out of turns | 10 | 4 | 4 | 0 | 4 | 4 / 0 | 2 of 2 | no |
| sympy__sympy-17139 | yes | 11 | fix confirmed | 7 | 2 | 2 | 0 | 2 | 2 / 0 | 6 of 6 | yes |
| sympy__sympy-17655 | yes | 18 | out of turns | 10 | 4 | 4 | 0 | 4 | 4 / 0 | 0 of 5 | yes |
| sympy__sympy-18189 | yes | 18 | out of turns | 10 | 6 | 2 | 0 | 2 | 2 / 4 | 0 of 6 | yes |
| sympy__sympy-18199 | yes | 4 | fix confirmed | 2 | 1 | 1 | 0 | 1 | 1 / 0 | 2 of 2 | yes |
| sympy__sympy-18532 |  | 18 | out of turns | 12 | 5 | 1 | 0 | 1 | 2 / 3 | 0 of 2 | yes |
| sympy__sympy-18621 | yes | 18 | out of turns | 14 | 2 | 2 | 0 | 2 | 2 / 0 | 0 of 4 | yes |
| sympy__sympy-18835 |  | 18 | out of turns | 7 | 10 | 1 | 0 | 1 | 1 / 9 | 3 of 4 | yes |
| sympy__sympy-19007 |  | 18 | out of turns | 8 | 8 | 2 | 0 | 2 | 2 / 6 | 0 of 3 | no |
| sympy__sympy-19254 | yes | 18 | out of turns | 10 | 6 | 2 | 0 | 2 | 6 / 0 | 0 of 5 | yes |
| sympy__sympy-19487 |  | 18 | out of turns | 10 | 4 | 4 | 0 | 4 | 4 / 0 | 0 of 2 | yes |
| sympy__sympy-20049 |  | 18 | out of turns | 13 | 3 | 2 | 0 | 2 | 3 / 0 | 0 of 5 | yes |
| sympy__sympy-20154 | yes | 18 | out of turns | 9 | 9 | 0 | 0 | 0 | 3 / 6 | — | yes |
| sympy__sympy-20442 |  | 18 | out of turns | 9 | 6 | 3 | 0 | 3 | 4 / 2 | 0 of 2 | no |
| sympy__sympy-20639 | yes | 18 | out of turns | 8 | 6 | 4 | 0 | 4 | 4 / 2 | 0 of 2 | yes |
| sympy__sympy-21171 | yes | 18 | out of turns | 6 | 6 | 5 | 1 | 5 | 6 / 0 | 0 of 0 | yes |
| sympy__sympy-22005 |  | 18 | out of turns | 10 | 5 | 3 | 0 | 3 | 3 / 2 | 0 of 4 | no |
| sympy__sympy-23191 |  | 18 | out of turns | 2 | 3 | 7 | 6 | 0 | 0 / 3 | — | yes |
| sympy__sympy-24066 |  | 7 | fix confirmed | 3 | 2 | 2 | 0 | 2 | 2 / 0 | 4 of 4 | yes |
| sympy__sympy-24102 |  | 10 | stopped calling tools | 4 | 2 | 1 | 3 | 1 | 1 / 1 | 0 of 3 | no |
| sympy__sympy-24909 | yes | 18 | out of turns | 9 | 5 | 4 | 0 | 4 | 4 / 1 | 0 of 3 | no |

## 10. Experiment A: do the gold patches pass our own checks?

`autose/evaluation/check_eval.py` applies each gold patch in memory and puts it through **exactly** the check
the fixer gets. It uses `loop.prepare()` and `Job.check()` with the same report lines, the same validated
reproduction tests and the same module tests, then applies `check.confirmed()`. Results are in
`results/check_eval.json`, label `gold_l4_qwen3_14b_v2`.

The gold patch is one correct fix, not the only one. A pass shows the check *can* recognise a fix. A failure
shows it rejects at least one correct fix.

**Sandbox sanity check.** Edited files really are loaded. Importing a module overridden with a file that raises
on import shows the error in all three projects (sympy, flask, seaborn). The fixer's edits do run.

**Headline: the gold patch is confirmed on only 8 of 41 bugs, and on 4 of the 23 located ones.**

- Gold passes on 8 bugs: seaborn-3407, 12454, 14817, 15011, 17139, 18199, 24066, 24102.
- The fixer reached a confirmed fix on 4 of those 8: 12454, 17139, 18199, 24066. It reached no confirmed fix
  anywhere the gold patch fails.
- On the other 33 bugs, **even the correct fix is reported as "not fixed"**. On those bugs the check can't
  distinguish a right patch from a wrong one.

Why the gold patch fails (a bug can have several reasons):

| Reason | Bugs | What it means |
|---|--:|---|
| A reproduction test's bare `assert` still fails | 13 | the test's expectation isn't met by the real fix. A bare `assert` gives the same message whatever the values, so we can't tell whether the fix changed anything |
| A reproduction test fails exactly as it did on the buggy code, with the same error message | 6 | the test checks something the real fix doesn't change (sympy 15678, 17655, 18621, 19254, 20049, 22005) |
| A report line fails exactly as it did on the buggy code | 9 | the report's example doesn't exercise the fix, or is incomplete |
| An existing module test "regresses" | 8 | in **all 8**, the official fix also updates that test (it appears in the benchmark's `test_patch`), so a correct fix is bound to count as a regression |
| A report line changes, but the check still calls it wrong | 6 | the text matching against the report's expected/observed output is too strict |
| A reproduction test changes, but still fails | 5 | the test expects more, or something different, from the fix |
| No line shows the bug on the original code | 3 | there is nothing to confirm (flask-5063, 13471, 21171) |
| A working report line breaks | 3 | the official fix changes the behaviour of another example line |
| Environment error before the bug's code runs | 2 | seaborn-2848: newer pandas has no `mode.use_inf_as_null`; flask-4992: the example needs a `config.toml` that isn't there |

Two examples of reproduction tests that passed validation but fail with the gold patch:

- **sympy-20154.** The test asserts that `ordered_partitions` returns the *same* object every time
  (`id(p) == id(result[-1])`). The bug is about `partitions` reusing its dictionary, so the test checks the
  wrong function, and asserts the buggy behaviour. It still fails with the gold patch applied.
- **sympy-17655.** All 4 tests assert `point1 + point2 * 2.0 == point1 + 2.0 * point2`. The gold patch's
  `__rmul__` still leaves `point1 + 2.0 * point2` raising `GeometryError` in our sandbox.

**What this means for Section 5.** Of the 19 located bugs where the fixer fixed no bug line:

- On **12**, the gold patch fixes no bug line either.
- On **5**, it fixes only some.
- On **2** (seaborn-3407, sympy-15011), the gold patch passes the check, so the fixer had a usable signal and
  still failed.

So "feedback doesn't lead to progress" is, for most bugs, **feedback that could not show progress**: the
check said "still wrong" whatever the fixer did. The fixer-side problems in Sections 3–5 are real, but they
were measured against a signal that is broken on most of these bugs.

## 11. Experiment B: does the check agree with the official verdict on real patches?

Experiment A asks whether the check recognises one known-correct fix. Experiment B asks whether its verdict
on the fixer's **own** patches matches the hidden tests' verdict. This measures false accepts as well as false
rejects.

Command: `python -m autose.evaluation.check_eval --mode agreement`. Output: `results/check_eval.json`,
section `agreement`, with one record per patch (patch hash, the check's verdict, the official verdict). The file
`results/layer4_eval.json` is only read; it was not changed.

**Dataset and provenance.**
- Every label in `layer4_eval.json` was considered.
- A patch counts only if its grading record (`runs/layer4/<label>/<id>/report.json`) exists **and** the patch
  file hasn't changed since it was graded. Nothing that fails these conditions is counted as a failure.
- **114 patches on 75 bugs** qualify: 75 from `l4_qwen3_14b` and 39 from `l4_qwen3_14b_v2`.
- Skipped: 132 with no patch report left (older runs whose folders are gone), 21 empty patches, and 4 from
  `l4_current`. Those 4 have no grading record, and `workspaces/` now holds later patches for the same bugs, so
  its grades can't be tied to any patch that still exists.

**The check's verdict** is what each run itself used to accept a patch:
- `confirmed` in the enforcing run (v2)
- `verified` (`check.good_enough`) in the earlier run

**Pooled confusion matrix (114 patches):**

| | Officially resolved | Officially not resolved |
|---|--:|--:|
| **Check says fixed** | 5 (true accept) | **6 (false accept)** |
| **Check says not fixed** | **8 (false reject)** | 95 (true reject) |

| Measure | Pooled | `l4_qwen3_14b` (75) | `l4_qwen3_14b_v2` (39) |
|---|--:|--:|--:|
| Precision: a "fixed" verdict is right | **45%** (5/11) | 57% (4/7) | 25% (1/4) |
| Recall: real fixes accepted | **38%** (5/13) | 33% (4/12) | 100% (1/1) |
| Specificity: wrong patches rejected | 94% (95/101) | 95% | 92% |
| Accuracy | 88% | 85% | 92% |

The high accuracy and specificity mostly reflect that most patches are wrong and get rejected. Precision and
recall are the measures that matter here. v2's recall of 100% rests on a single resolved patch.

**Counting each bug once.** Weight each bug 1 in total, split evenly over its patches, so that a bug seen in both
runs doesn't count twice. That gives precision **60%** (4.5 / 7.5), recall **36%** (4.5 / 12.5) and specificity
95%. Precision rises because two of the false-accept bugs (12454, 18199) were false accepts in both runs. Recall
stays low.

**What these numbers are.** They describe how well the check agreed with the official verdict **on these
patches**: the fixer's actual output on these bugs. They are descriptive statistics, not estimates of how the
check would do on future patches.

**False accepts** (check said fixed, hidden tests failed): sympy-12454 and sympy-18199 in **both** runs, sympy-17655
(`l4_qwen3_14b`) and sympy-17139 (v2).

**False rejects** (resolved, but the check said not fixed), all from `l4_qwen3_14b`: seaborn-3010,
sympy-13647, 14774, 18057, 20212, 21379, 23262, 24152.

**Compared with Experiment A.**
- Three of the false-accept bugs (12454, 18199, 17139) are among the 8 where the gold patch passes. **A gold pass
  doesn't make a bug trustworthy**: on those bugs the check accepts wrong patches too.
- Of the 8, only seaborn-3407, sympy-24066 and sympy-15011 show no false accept so far. Each has at most one
  known-wrong patch, so they are only *provisionally discriminating* cases, not validated ones.
- The 8 false-reject bugs were outside the 41 that Experiment A covered. Section 12 runs Experiment A on them.

**Limitations.**
- **The 114 patches are not 114 independent observations.** v2's 41 bugs are all bugs from `l4_qwen3_14b`, so
  most of v2's patches are a second attempt on a bug already counted.
- The two runs use different acceptance rules (`confirmed` vs `verified`) and different reproduction tests
  (validated in v2).
- Older runs couldn't be checked: their patch reports no longer exist.
- Provenance is shown by file timestamps, not by a hash of the graded patch, because `layer4_eval` didn't store
  one. It does now (`patch_sha1` in each new grading record), and `check_eval` uses the hash whenever a record has
  one.

**Consequence for model comparisons.** Fewer than half of the check's "fixed" verdicts are right, and it misses
most real fixes. A model that scores better on this check isn't shown to fix more bugs. Compare models only on
the official hidden-test verdict, or on a check that has first been shown to agree with it.

## 12. Experiment C: where the check fails, and where it holds

### Part 1: the gold patch on the 8 false-reject bugs

These are the 8 bugs where the check rejected an officially correct fixer patch (Section 11). The gold patch was
run through the same check, with the reproduction tests that run used (from
`runs/archive/2026-11-28_qwen3_14b/workspaces`, identical to `workspaces/`). The results are in
`results/check_eval.json`, label `gold_l4_qwen3_14b_false_rejects`. With these, Experiment A covers 49 bugs.

**The gold patch is rejected on all 8 as well.** On these bugs the check rejects a correct fix whether the
gold patch or the fixer wrote it.

| Bug | Gold bug lines passing | Why the gold patch fails |
|---|--:|---|
| mwaskom__seaborn-3010 | 0 of 6 | 4 bare-`assert` repro tests still fail; 2 report lines hit an environment error |
| sympy__sympy-13647 | 0 of 4 | 4 bare-`assert` repro tests still fail |
| sympy__sympy-14774 | 1 of 5 | 4 bare-`assert` repro tests still fail |
| sympy__sympy-18057 | 7 of 8 | 1 report line the fix doesn't affect |
| sympy__sympy-20212 | 2 of 4 | 2 bare-`assert` repro tests still fail |
| sympy__sympy-21379 | 4 of 5 | 1 report line the fix doesn't affect |
| sympy__sympy-23262 | 2 of 3 | 1 report line the fix doesn't affect |
| sympy__sympy-24152 | 0 of 2 | 2 bare-`assert` repro tests still fail |

There are two causes:
- **Repro tests that a correct fix doesn't pass** (5 bugs). These come from that run's unvalidated
  reproduction stage.
- **An all-or-nothing rule** (3 bugs). `check.confirmed()` needs *every* bug line to pass, so one report line
  that never reaches the fix blocks a fix that passes everything else (7 of 8 on 18057).

### Part 2: do the provisionally discriminating bugs reject known-wrong patches?

The three bugs from Section 11 (seaborn-3407, sympy-24066, sympy-15011) each had at most one or two known-wrong
patches. This part judged and graded every distinct patch available for them:
- each bug's gold patch, as a control
- for sympy-15011, whose gold patch has 3 changes, the gold patch minus each change (incomplete on purpose)
- every distinct patch the fixer checked on these bugs across the three runs (`l4_qwen3_14b`, v2, and the
  trajectory re-run)

Each patch went through the current check (the v2 validated repro tests) **and** the official hidden tests in
the bug's SWE-bench Docker image (`check_eval --mode discriminate`, label `provisional_3`). A patch counts as
known-wrong only when the hidden tests fail it, never because of how it was made.

| Bug | Patches | Known-wrong, rejected by the check | Officially correct, accepted by the check |
|---|--:|--:|--:|
| seaborn-3407 | 5 | 4 of 4 | 1 of 1 (gold) |
| sympy-24066 | 5 | 3 of 3 | 2 of 2 (gold, and v2's fixer patch) |
| sympy-15011 | 7 | 5 of 5 (2 cut-down gold, 3 fixer) | 2 of 2 (gold, and gold minus its third change) |
| **Total** | **17** | **12 of 12** | **5 of 5** |

**On these three bugs the check agrees with the hidden tests on all 17 patches.**
- It discriminates even between nearly identical patches. On 15011, removing the first or second change makes the
  fix wrong and the check rejects it. Removing the third change leaves the fix officially correct, and the check
  accepts it. That third change isn't needed to pass the official tests.
- Re-grading the fixer's final patches gave the same official verdicts as `layer4_eval`.

**Limitations.**
- These three bugs were *chosen because* they had looked trustworthy, so they show the check **can** work. They
  don't show how often it does.
- Most known-wrong patches here fail the official bug test outright (0 of 1). Wrong patches that come closer to
  correct would be a harder test.
- Each bug still has only 3–5 known-wrong patches.

### What Experiment C adds

- Where the check fails, Part 1 shows two specific causes:
  - reproduction tests that a correct fix doesn't pass
  - an all-or-nothing confirmation rule that one unreached report line can block
- Where the repro tests and report lines are sound, Part 2 shows the check separates right from wrong patches
  well, even when they differ by a single change.
- So the problem is the **inputs** to the check (which tests and lines it requires), more than the comparison
  logic itself. The three bugs are now better supported as discriminating cases, though not yet fully validated.

## 13. What this does not tell us yet

- **Whether the stated causes are right.** Edit locations match the gold patches, but nobody has read the cause
  text against them. With Section 10 in hand, a manual pass is most useful on the bugs whose check works
  (seaborn-3407 and 15011), plus the 5 where the gold patch fixes some bug lines.
- **Whether a stronger model would do better.** The pattern is "right place, wrong change, feedback not used".
  That is consistent with a model-capability limit, but these data don't prove it. Running the same 23 bugs with
  the same tools, turns and context would.
- **The 13 bugs that drifted from v2.** They show what this run did, not what v2 did.

## Reproducing

```bash
git switch exp/fixer-trajectory
bash runs/trajectory_v2/run.sh                       # patch stage, 41 bugs, about 40 minutes on an RTX 3090 Ti
.venv/bin/python -m autose.patch.trajectory runs/trajectory_v2/out
.venv/bin/python -m autose.patch.trajectory runs/trajectory_v2/out --turns mwaskom__seaborn-2848
.venv/bin/python runs/trajectory_v2/monitor.py       # live progress page: runs/trajectory_v2/index.html
.venv/bin/python -m autose.evaluation.check_eval --ids $(cat runs/trajectory_v2/ids.txt) \
    --repro-from runs/trajectory_v2/out --label gold_l4_qwen3_14b_v2   # Experiment A (a few minutes)
.venv/bin/python -m autose.evaluation.check_eval --mode agreement     # Experiment B (seconds; reads layer4_eval.json)
.venv/bin/python -m autose.evaluation.check_eval --ids mwaskom__seaborn-3010 sympy__sympy-13647 sympy__sympy-14774 \
    sympy__sympy-18057 sympy__sympy-20212 sympy__sympy-21379 sympy__sympy-23262 sympy__sympy-24152 \
    --repro-from runs/archive/2026-11-28_qwen3_14b/workspaces --label gold_l4_qwen3_14b_false_rejects   # Experiment C, part 1
sg docker -c ".venv/bin/python -m autose.evaluation.check_eval --mode discriminate \
    --ids mwaskom__seaborn-3407 sympy__sympy-24066 sympy__sympy-15011 \
    --sources runs/archive/2026-11-28_qwen3_14b/workspaces runs/eval_qwen3_14b_v2/out runs/trajectory_v2/out \
    --repro-from runs/trajectory_v2/out --label provisional_3"   # Experiment C, part 2 (about 20 minutes, Docker)
.venv/bin/python runs/check_eval/monitor.py                       # live page: runs/check_eval/index.html
```
