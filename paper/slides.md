brief:
report: abstract
layout: title

# ReproAgent

## A harness that lets a local small language model resolve real GitHub issues

Keshav Dubey · Rishabh Singh · Aasritha Kalluri

IIIT Hyderabad · AutoSE course project, final evaluation

Notes: One sentence: we asked how much a well-designed harness can make up for a small model, and built one that resolves 49 of 295 SWE-Bench Lite bugs with every model running locally.

---
brief: problem, hypothesis
report: I

<div class="eyebrow">01 / Introduction</div>
<h1>Can small, local models fix real-world software bugs?</h1>
<p class="lead">Agents that resolve real GitHub issues rely almost entirely on large, cloud-hosted language models.</p>
<div class="cards">
<div class="card"><svg viewBox="0 0 24 24"><path d="M12 3l7 3v5c0 4.5-3 8.3-7 10-4-1.7-7-5.5-7-10V6z"/><path d="M12 8v4.5"/><path d="M12 16h.01"/></svg><h3>Privacy</h3><p>Proprietary code is sent to an external service, which many teams cannot allow.</p></div>
<div class="card"><svg viewBox="0 0 24 24"><circle cx="9" cy="9" r="6"/><path d="M15.4 9.6a6 6 0 1 1-5.8 5.8"/><path d="M7.8 7.6 9.3 6.5v5"/></svg><h3>Cost</h3><p>Every agent step is a billed model call, and fixing loops take many steps.</p></div>
<div class="card"><svg viewBox="0 0 24 24"><rect x="6" y="6" width="12" height="12" rx="2"/><rect x="9.5" y="9.5" width="5" height="5" rx="1"/><path d="M9 2.5V6M15 2.5V6M9 18v3.5M15 18v3.5M2.5 9H6M2.5 15H6M18 9h3.5M18 15h3.5"/></svg><h3>Model dependency</h3><p>A powerful model drives the workflow, so it is hard to tell what the harness contributes.</p></div>
</div>
<div class="rq"><div class="eyebrow">Our research question</div><p>Can a well-designed <span class="accent">harness</span> make up for the limitations of a small, locally hosted language model?</p></div>

Notes: Who has the problem: teams whose code cannot leave their machines, or who cannot pay for every agent step. A small local model removes the privacy and cost problems, but it is weak at the long, self-directed loops these agents rely on. That is what the rest of the talk is about.

---
brief: agentic, implementation
report: III

<div class="eyebrow">02 / Motivating example</div>
<div class="wt-head"><h1>From a bug report to a verified fix.</h1><span class="sub">SWE-Bench Lite · sympy__sympy-13480 · recorded demo run</span></div>
<div class="wt">
<div class="ide">
<div class="bar"><i></i><i></i><i></i><span class="file" data-show="1-1">report.py · StepsToReproduce</span><span class="file" data-show="2-7">hyperbolic.py · coth.eval</span><span class="who" data-show="1-1">harness · no model</span><span class="who" data-show="2-2">explorer agent · qwen3:14b</span><span class="who" data-show="3-3">reviewer agent · qwen3:14b</span><span class="who" data-show="4-6">fixer · qwen3:14b</span><span class="who" data-show="7-7">official evaluation</span></div>
<div class="code" data-show="1-1"><span class="ln"><b>1</b><span class="kw">from</span> sympy <span class="kw">import</span> *</span><span class="ln"><b>2</b>x = <span class="fn">Symbol</span>(<span class="st">'x'</span>)</span><span class="ln"><b>3</b>e = <span class="fn">coth</span>(<span class="fn">log</span>(<span class="fn">tan</span>(x)))</span><span class="ln"><b>4</b>e.<span class="fn">subs</span>(x, <span class="nu">2</span>)</span></div>
<div class="code" data-show="2-7"><span class="ln "><b>557</b><span class="kw">def</span> <span class="fn">eval</span>(cls, arg):</span><span class="ln "><b>586</b>        <span class="kw">if</span> arg.is_Add:</span><span class="ln "><b>587</b>            x, m = _peeloff_ipi(arg)</span><span class="ln "><b>588</b>            <span class="kw">if</span> m:</span><span class="ln "><b>589</b>                <span class="tok good" data-s="3">cothm</span> = coth(m)</span><span class="ln loc" data-s="2"><span class="ln del" data-s="5" style="display:inline;padding:0"><b>590</b>                <span class="kw">if</span> <span class="tok bad" data-s="3">cotm</span> <span class="kw">is</span> S.ComplexInfinity:</span></span><span class="note" data-show="4-4">cause: <i>cotm</i> is never defined, but <i>cothm</i> (line 589) is</span><span class="ln add" data-s="5"><b>590</b><span class="type">                <span class="kw">if</span> cothm <span class="kw">is</span> S.ComplexInfinity:</span></span><span class="ln "><b>591</b>                    <span class="kw">return</span> coth(x)</span><span class="ln "><b>592</b>                <span class="kw">else</span>: <span class="cm"># cothm == 0</span></span><span class="ln "><b>593</b>                    <span class="kw">return</span> tanh(x)</span></div>
<div class="term"><div data-show="1-1"><span class="p">harness › trace</span> runs the report's 4 lines in a sandbox<br><span class="err">NameError: name 'cotm' is not defined</span><br><span class="dim">221 repository functions ran · traceback ends in</span> coth.eval</div><div data-show="2-2"><span class="p">explorer ›</span> get_code("hyperbolic.py:coth.eval") · get_code("trigonometric.py:cot.eval")<br><span class="ok">CHECKPOINT 1 DONE · PRIMARY: hyperbolic.py:coth.eval</span></div><div data-show="3-3"><span class="p">reviewer ›</span> search_codebase("cotm") · get_subgraph("coth.eval")<br><span class="ok">location kept → the fixer is given only coth.eval</span></div><div data-show="4-4"><span class="p">fixer ›</span> state_cause(observed="NameError: …", cause="…")<br><span class="ok">Root cause recorded. Now make the smallest edit that removes it, then run_check.</span></div><div data-show="5-5"><span class="p">fixer ›</span> replace(old="if cotm is …", new="if cothm is …")<br><span class="ok">Done: replaced 2 lines at hyperbolic.py:590</span> <span class="dim">(1 line differs)</span></div><div data-show="6-6"><span class="p">fixer ›</span> run_check() <span class="dim">· re-runs the report</span><br><span class="ok">FIXED: every line that showed the bug now works and nothing else broke.</span><br>e.subs(x, 2): <span class="err">NameError</span> → coth(log(-tan(2)))</div><div data-show="7-7"><span class="p">swe-bench ›</span> official hidden tests, run in Docker<br><span class="ok">RESOLVED · FAIL_TO_PASS 1/1 · PASS_TO_PASS 43/43</span></div></div>
</div>
<div class="trace"><div class="top"><span>Agent trace</span><span class="hint">click to play</span></div><div class="tg" data-s="1"><div class="tg-h"><span class="who">Harness</span><span class="sum">no model · ran 1 command</span></div><div class="tg-body"><div class="tr" data-i="run" data-ms="1600"><div class="hd"><span class="lb">Run</span><span class="pill">trace · the report's 4 lines</span></div><div class="out"><span class="err">NameError: name 'cotm' is not defined</span><br>221 repository functions ran · traceback ends in coth.eval</div></div></div></div><div class="tg" data-s="2"><div class="tg-h"><span class="who">Explorer agent</span><span class="sum">read 2 functions · 1 thought</span></div><div class="tg-body"><div class="tr" data-i="read"><div class="hd"><span class="lb">Read</span><span class="bd">hyperbolic.py · coth.eval</span></div></div><div class="tr" data-i="read"><div class="hd"><span class="lb">Read</span><span class="bd">trigonometric.py · cot.eval</span></div></div><div class="tr" data-i="think"><div class="hd"><span class="lb">Thought process</span></div><p class="sent"><b>PRIMARY:</b> sympy/functions/elementary/hyperbolic.py:coth.eval</p><p class="sent"><b>BUG:</b> The variable 'cotm' is referenced in the 'coth.eval' method but is not defined, leading to a NameError when the method is executed.</p></div></div></div><div class="tg" data-s="3"><div class="tg-h"><span class="who">Reviewer agent</span><span class="sum">searched 1 time · read 1 graph · 1 thought</span></div><div class="tg-body"><div class="tr" data-i="search"><div class="hd"><span class="lb">Search</span><span class="pill">"cotm"</span></div></div><div class="tr" data-i="graph"><div class="hd"><span class="lb">Graph</span><span class="bd">coth.eval · callers and callees</span></div></div><div class="tr" data-i="think"><div class="hd"><span class="lb">Thought process</span></div><p class="sent">The variable 'cotm' is not defined anywhere in the codebase, leading to a NameError when the method is executed.</p></div></div></div><div class="tg" data-s="4"><div class="tg-h"><span class="who">Fixer · qwen3:14b</span><span class="sum">read 1 function · stated the cause</span></div><div class="tg-body"><div class="tr" data-i="read"><div class="hd"><span class="lb">Read</span><span class="bd">coth.eval · lines 556–607</span></div></div><div class="tr" data-i="think"><div class="hd"><span class="lb">Thought process</span></div><p class="sent"><b>Observed:</b> NameError: name 'cotm' is not defined</p><p class="sent"><b>Cause:</b> The code uses 'cotm' which is not defined. The variable 'cothm' is defined earlier in the code, so 'cotm' should be replaced with 'cothm'.</p></div><div class="tr" data-i="ok"><div class="hd"><span class="lb">state_cause</span><span class="dt">Root cause recorded · edits now allowed</span></div></div></div></div><div class="tg" data-s="5"><div class="tg-h"><span class="who">Fixer · qwen3:14b</span><span class="sum">edited 1 file</span></div><div class="tg-body"><div class="tr" data-i="edit" data-ms="1400"><div class="hd"><span class="lb">Edit</span><span class="bd">hyperbolic.py</span><span class="pm"><span class="a">+1</span><span class="d">−1</span></span></div><div class="out"><span class="err">− if cotm is S.ComplexInfinity:</span><br><span class="ok">+ if cothm is S.ComplexInfinity:</span></div></div></div></div><div class="tg" data-s="6"><div class="tg-h"><span class="who">Fixer → harness</span><span class="sum">ran the self-test</span></div><div class="tg-body"><div class="tr" data-i="run" data-ms="1500"><div class="hd"><span class="lb">Run</span><span class="pill">run_check()</span></div><div class="out"><span class="ok">FIXED: every line that showed the bug now works and nothing else broke.</span></div></div><div class="tr" data-i="ok"><div class="hd"><span class="lb">Harness</span><span class="dt">fix confirmed · loop stopped</span></div></div></div></div><div class="tg" data-s="7"><div class="tg-h"><span class="who">SWE-bench</span><span class="sum">official hidden tests</span></div><div class="tg-body"><div class="tr" data-i="run" data-ms="1500"><div class="hd"><span class="lb">Run</span><span class="pill">hidden tests · Docker</span></div><div class="out"><span class="ok">RESOLVED · FAIL_TO_PASS 1/1 · PASS_TO_PASS 43/43</span></div></div></div></div></div>
</div>
<div class="proof"><div><b>221</b><span>functions traced</span></div><div><b>5</b><span>fixer model calls</span></div><div><b>16.8K</b><span>fixer prompt tokens</span></div><div><b>1</b><span>line changed</span></div><div class="res" data-s="7"><b>Resolved</b><span>hidden tests 1/1 and 43/43</span></div></div>

Notes: Recorded demo session 20261129-093452. Click the trace (or press P) and the run plays itself; → streams one step; click a step header to replay from there. Three properties: the evidence for where to look comes from execution, not the model's reading of the report; each model role is narrow and checked; and "it works" is decided by running code. The localization layer used 16 model calls (32.9K prompt tokens, 41 s); the fixer used 5 calls and 16.8K prompt tokens. The check also re-ran the 45 existing tests of the edited module, which still pass.

---
brief: problem
report: I

<div class="eyebrow">Why small models struggle</div>
<h1>Four ways a small model goes wrong on a real bug</h1>
<div class="fm"><div class="fm-c"><svg class="fi" viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9h18"/><path d="M8 14h5"/><path d="M15 12l3 2-3 2"/></svg><h3>It can only read a little at a time</h3><p class="fm-w">Its memory is short. When a prompt is too long, the oldest part is silently dropped, so it may never see the bug report.</p><p class="fm-f"><span>Our answer</span>The harness shows it only the few functions that matter.</p></div><div class="fm-c"><svg class="fi" viewBox="0 0 24 24"><path d="M17 2l4 4-4 4"/><path d="M3 11V9a3 3 0 0 1 3-3h15"/><path d="M7 22l-4-4 4-4"/><path d="M21 13v2a3 3 0 0 1-3 3H3"/></svg><h3>It loses track</h3><p class="fm-w">In a long session it starts going in circles: reading the same code again and re-running the same check.</p><p class="fm-f"><span>Our answer</span>Work is split into short steps, each with its own step limit.</p></div><div class="fm-c"><svg class="fi" viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M8.5 12.5l2.5 2.5 4.5-5"/></svg><h3>It is overconfident</h3><p class="fm-w">It says &ldquo;fixed&rdquo; and hands in the patch without any proof that the bug is gone.</p><p class="fm-f"><span>Our answer</span>A fix is only accepted after a test shows it works.</p></div><div class="fm-c"><svg class="fi" viewBox="0 0 24 24"><path d="M4 20h4L19 9l-4-4L4 16z"/><path d="M13.5 6.5l4 4"/></svg><h3>It changes too much</h3><p class="fm-w">Asked to fix a single line, it rewrites the whole function and breaks things that worked.</p><p class="fm-f"><span>Our answer</span>Large rewrites are refused unless the model explains why.</p></div></div>
<div class="fm-b"><b>And the safety net had a hole.</b> The fixer&rsquo;s own test, the one meant to catch bad fixes, usually could not even recognise the developers&rsquo; real fix as correct. So we had to repair the checker too.</div>

Notes: The evidence behind each card, all from our qwen3 runs in Ollama. Short context: an 8K to 16K window, and Ollama silently drops the start of longer prompts; 35 of 295 bugs needed a prompt shortened. Losing track: 43% of the fixer's 678 tool calls on the 41 hard bugs produced nothing new. Overconfidence: 38 of 41 wrong fixes in the right function were submitted without a passing check. Changing too much: asked to change one line, the model often rewrote much of the function. The safety net: the original self-test confirmed the developers' own fix on only 8 of 41 bugs. Each "our answer" is a harness rule we describe later: only located code is shown, checkpoints with budgets, submit refused until the check confirms, and proportionate edits.
---
brief: existing, contribution
report: II

# Existing approaches and where we stand

| Approach | Examples | Assumes |
| --- | --- | --- |
| Model-driven agents | SWE-Agent, mini-swe-agent, OpenHands, AutoCodeRover, RepairAgent | a strong model drives its own loop |
| Fixed pipelines | Agentless | sampling many patches and voting |
| Agentic localization | LocAgent, OrcaLoca, *context-engineering-v2* | a large hosted model and a long exploration |
| Reproduction-based validation | Agentless, MarsCode Agent | model-written reproduction tests are right |

**ReproAgent:** the harness drives the loop, execution supplies the evidence, the fixer's rules are enforced, and **the checker itself is checked**.

We reuse *context-engineering-v2*'s graph, retrieval and agents, and SWE-Agent-style edit tools.

---
brief: architecture, agentic, design
report: IV

<div class="ahd"><div class="eyebrow">03 / Architecture · 1 of 11</div><div class="navs"><span class="n on" style="--f:var(--cdet);--s:var(--sdet)">01 Index</span><span class="sep">→</span><span class="n on" style="--f:var(--cdet);--s:var(--sdet)">02 Retrieve</span><span class="sep">→</span><span class="n on" style="--f:var(--cslm);--s:var(--sslm)">03 Locate</span><span class="sep">→</span><span class="n on" style="--f:var(--cslm);--s:var(--sslm)">04 Fix</span><span class="sep">→</span><span class="n on" style="--f:var(--cev);--s:var(--sev)">Evaluate</span><span class="n tr on" style="--f:var(--cdet);--s:var(--sdet)">+ Trace</span></div></div><h1 class="at">ReproAgent: a harness for small local models</h1><div class="ov"><div class="oz h" style="grid-column:1/6">Harness only · no generative model</div><div class="oz s" style="grid-column:7/10">SLM · qwen3:14b · inside harness limits</div><div class="oz e" style="grid-column:11/12">Outside</div><div class="oc in"><b>Bug report + repo snapshot</b><span>public fields only; no git history</span></div><div class="oa"><i>files</i><svg width="100%" height="10" preserveAspectRatio="none" viewBox="0 0 40 10"><line x1="0" y1="5" x2="37" y2="5" stroke="#535461" stroke-width="1.5" vector-effect="non-scaling-stroke"/><path d="M33 1.5L38 5L33 8.5" fill="none" stroke="#535461" stroke-width="1.5" vector-effect="non-scaling-stroke"/></svg></div><div class="oc det"><b>1 · Index</b><span>Python <code>ast</code> parser builds an entity index and code graph</span><em class="c0">no model</em></div><div class="oa"><i>entities</i><svg width="100%" height="10" preserveAspectRatio="none" viewBox="0 0 40 10"><line x1="0" y1="5" x2="37" y2="5" stroke="#535461" stroke-width="1.5" vector-effect="non-scaling-stroke"/><path d="M33 1.5L38 5L33 8.5" fill="none" stroke="#535461" stroke-width="1.5" vector-effect="non-scaling-stroke"/></svg></div><div class="oc det"><b>2 · Retrieve</b><span>four signals fused into a ranked list of candidates</span><em class="c1">embeddings only</em></div><div class="oa"><i>candidates</i><svg width="100%" height="10" preserveAspectRatio="none" viewBox="0 0 40 10"><line x1="0" y1="5" x2="37" y2="5" stroke="#535461" stroke-width="1.5" vector-effect="non-scaling-stroke"/><path d="M33 1.5L38 5L33 8.5" fill="none" stroke="#535461" stroke-width="1.5" vector-effect="non-scaling-stroke"/></svg></div><div class="oc slm"><b>3 · Locate</b><span>explorer, writer and reviewer agents name the faulty functions and a diagnosis</span><em class="c2">SLM</em></div><div class="oa"><i>location</i><svg width="100%" height="10" preserveAspectRatio="none" viewBox="0 0 40 10"><line x1="0" y1="5" x2="37" y2="5" stroke="#535461" stroke-width="1.5" vector-effect="non-scaling-stroke"/><path d="M33 1.5L38 5L33 8.5" fill="none" stroke="#535461" stroke-width="1.5" vector-effect="non-scaling-stroke"/></svg></div><div class="oc slm"><b>4 · Fix</b><span>tool-calling fixer edits the located functions and checks the result</span><em class="c2">SLM</em></div><div class="oa"><i>patch</i><svg width="100%" height="10" preserveAspectRatio="none" viewBox="0 0 40 10"><line x1="0" y1="5" x2="37" y2="5" stroke="#535461" stroke-width="1.5" vector-effect="non-scaling-stroke"/><path d="M33 1.5L38 5L33 8.5" fill="none" stroke="#535461" stroke-width="1.5" vector-effect="non-scaling-stroke"/></svg></div><div class="oc ev"><b>Evaluator</b><span>official SWE-Bench hidden tests in Docker</span></div><div class="oh" style="grid-column:7/8"><small>Harness controls</small>checkpoint order, step budgets, names snapped to real entities</div><div class="oh" style="grid-column:9/10"><small>Harness controls</small>edit only located code, cause before edit, self-test, keep the best attempt</div><div class="ot" style="grid-column:1/6"><b>Execution trace</b><span>runs the report's example in a sandbox: which functions ran, where it crashed</span><em class="c0">no model</em></div><div class="otf" style="grid-column:6/10"><span class="dl"></span><span>evidence: re-ranks candidates for Layer 3 · line hints and self-test evidence for Layer 4</span></div></div><div class="decl" style="margin-top:14px"><b>Design decision</b><span>Move workflow control outside the language model: the harness owns the sequence, budgets and stopping; the model does focused reasoning and repair.</span></div>

Notes: ReproAgent has four layers. Rather than let a small model manage the whole repair, deterministic Python controls the workflow; the generative model is used only in Locate and Fix. The trace is a supporting component, not a fifth layer: it re-ranks the candidates at the start of Locate and gives the fixer evidence. The evaluator sits outside the pipeline. Each layer writes one JSON file, so any layer can be re-run or evaluated on its own. Everything runs locally: qwen3:14b in Ollama on one 24 GB GPU, plus nomic-embed-text for the retrieval embeddings; the final output is patch.diff.

---
brief: problem, setup
report: III

<div class="ahd"><div class="eyebrow">ReproAgent / System architecture</div><div class="navs"><span class="n" style="--f:var(--cdet);--s:var(--sdet)">01 Index</span><span class="sep">→</span><span class="n" style="--f:var(--cdet);--s:var(--sdet)">02 Retrieve</span><span class="sep">→</span><span class="n" style="--f:var(--cslm);--s:var(--sslm)">03 Locate</span><span class="sep">→</span><span class="n" style="--f:var(--cslm);--s:var(--sslm)">04 Fix</span><span class="sep">→</span><span class="n" style="--f:var(--cev);--s:var(--sev)">Evaluate</span><span class="n tr" style="--f:var(--cdet);--s:var(--sdet)">+ Trace</span></div></div>
<h1 class="lt">The input — a real bug report</h1>
<div class="rq2">
<div class="tk"><div class="th"><b>.subs on coth(log(tan(x))) errors for certain integral values</b><span style="margin-left:auto"><code>sympy/sympy</code> @ <code>f57fe3f</code></span></div>
<div class="fb">
<div class="fl">Description<br><span style="text-transform:none;letter-spacing:0;font-weight:400">with the user's own traceback</span></div><div><pre>&gt;&gt;&gt; e = coth(log(tan(x)))
&gt;&gt;&gt; print(e.subs(x, 2))
...
File "…/elementary/<span class="hl">hyperbolic.py", line 590</span>, in eval
    if cotm is S.ComplexInfinity:
<span class="e">NameError: name 'cotm' is not defined</span></pre><span style="font-size:12.5px;color:#535461">Fails for 2, 3, 5, 6, 8, 9, 11, 12, 13, 15, 18, … etc.</span></div>
<div class="fl">Steps to reproduce</div><div><pre style="margin:0">from sympy import *
x = Symbol('x')
e = coth(log(tan(x)))
e.subs(x, 2)</pre></div>
<div class="fl">Expected</div><div>The substitution should complete without raising a NameError, returning the evaluated result of <code>coth(log(tan(2)))</code>.</div>
<div class="fl">Observed</div><div><code style="color:#272735">NameError: name 'cotm' is not defined</code></div>
</div></div>
<div class="side2">
<div class="lc in"><div class="ey">Plus</div><h3>Repository snapshot</h3><p class="d" style="margin:0">All of sympy's source at commit <code>f57fe3f</code>, exported with <b style="font-weight:560">no git history</b>.</p></div>
<div class="lc no"><div class="ey" style="color:#272735">Never given to the pipeline</div><ul>
<li>the report's <code>RootCause</code> field, removed when the benchmark was built</li>
<li>the developers' fix (gold patch)</li>
<li>the hidden <code>FAIL_TO_PASS</code> and <code>PASS_TO_PASS</code> tests</li>
<li>the repository's git history</li></ul></div>
<div class="lc det"><div class="ey">Reports vary</div><p class="d" style="margin:0">This one is easy: runnable steps and a traceback naming the line. Many are prose only.</p></div>
</div></div>
<div class="ldec" style="margin-top:8px"><span class="ey">Design decision</span><p>Give the pipeline only what a developer would have: the issue text and the code at that commit.</p></div>

Notes: This is the exact input, from benchmarks/swe_bench_lite/public/bug_reports.json. The report has four fields: a description (here with the user's own traceback), runnable steps, expected and observed behaviour. The original report's RootCause field is removed when we build the benchmark, the snapshot has no git history, and the developers' fix and the hidden tests are only ever read by the evaluator. This bug is a friendly example: the traceback even names line 590. Most reports give much less, which is why the next layers exist.

---
brief: architecture, implementation, design
report: IV-A

<div class="ahd"><div class="eyebrow">ReproAgent / System architecture</div><div class="navs"><span class="n on" style="--f:var(--cdet);--s:var(--sdet)">01 Index</span><span class="sep">→</span><span class="n" style="--f:var(--cdet);--s:var(--sdet)">02 Retrieve</span><span class="sep">→</span><span class="n" style="--f:var(--cslm);--s:var(--sslm)">03 Locate</span><span class="sep">→</span><span class="n" style="--f:var(--cslm);--s:var(--sslm)">04 Fix</span><span class="sep">→</span><span class="n" style="--f:var(--cev);--s:var(--sev)">Evaluate</span><span class="n tr" style="--f:var(--cdet);--s:var(--sdet)">+ Trace</span></div></div>
<h1 class="lt">Layer 1 — Structural indexing</h1>
<div class="l3">
<div class="lc in"><div class="ey">Input</div><h3>Repository snapshot</h3><p class="d">sympy at the buggy commit</p>
<div class="tree">sympy/
  functions/
    elementary/
      <span class="hl">hyperbolic.py</span></div>
<p class="ft">No git history and no gold patch: the answer cannot leak.</p></div>
<div class="lj"><svg width="26" height="12"><line x1="0" y1="6" x2="23" y2="6" stroke="#535461" stroke-width="1.6"/><path d="M18 1.5L24 6L18 10.5" fill="none" stroke="#535461" stroke-width="1.6"/></svg></div>
<div class="lc det"><div class="ey">Deterministic process</div><h3>Python <code style="font-size:.86em">ast</code> parser</h3><p class="d">Reads the code's structure; no model call.</p>
<div class="stp"><b>01</b><span>Identify classes, functions and methods<small>with file, line range and parent</small></span></div>
<div class="stp"><b>02</b><span>Record calls, inheritance and imports<small>graph edges between entities</small></span></div>
<div class="stp"><b>03</b><span>Tag test code<small>so later layers can filter it out</small></span></div></div>
<div class="lj"><svg width="26" height="12"><line x1="0" y1="6" x2="23" y2="6" stroke="#535461" stroke-width="1.6"/><path d="M18 1.5L24 6L18 10.5" fill="none" stroke="#535461" stroke-width="1.6"/></svg></div>
<div class="lc det"><div class="ey">Output</div><h3>Entity index + code graph</h3><p class="d"><code>repository_index.json</code></p>
<div class="mg"><div class="nd">hyperbolic.py<small>file</small></div><div class="ed"><svg width="10" height="30"><line x1="5" y1="0" x2="5" y2="27" stroke="#535461" stroke-width="1.4"/><path d="M1.5 22L5 28L8.5 22" fill="none" stroke="#535461" stroke-width="1.4"/></svg><span>contains</span></div><div class="nd">class coth</div><div class="ed"><svg width="10" height="30"><line x1="5" y1="0" x2="5" y2="27" stroke="#535461" stroke-width="1.4"/><path d="M1.5 22L5 28L8.5 22" fill="none" stroke="#535461" stroke-width="1.4"/></svg><span>contains</span></div><div class="nd hl">method eval()<small style="font-weight:400">lines 556–607</small></div></div>
<p class="ft" style="text-align:center;margin-top:12px"><i>Illustrative subset.</i> The graph also stores calls, inheritance and imports.</p></div>
</div>
<div class="ldec"><span class="ey">Design decision</span><p>Build the index with static analysis, and pass only relevant code to the SLM instead of the entire repository.</p></div>

Notes: Layer 1 gives ReproAgent a structured view of the repository. The index stores each entity's file and line range, not its source; code is read from the snapshot on demand. For this sympy snapshot it holds 1,181 files, 1,457 classes, 10,325 methods and 13,835 functions, with 286,801 relationships. Python's ast module extracts every class, function and method and how they relate: contains, invokes, inherits, imports. Later layers search this index instead of re-scanning the repository, and the model only ever sees code the harness selects.

---
brief: architecture, implementation, design
report: IV-B

<div class="ahd"><div class="eyebrow">03 / Architecture · 3 of 11</div><div class="navs"><span class="n" style="--f:var(--cdet);--s:var(--sdet)">01 Index</span><span class="sep">→</span><span class="n" style="--f:var(--cdet);--s:var(--sdet)">02 Retrieve</span><span class="sep">→</span><span class="n" style="--f:var(--cslm);--s:var(--sslm)">03 Locate</span><span class="sep">→</span><span class="n" style="--f:var(--cslm);--s:var(--sslm)">04 Fix</span><span class="sep">→</span><span class="n" style="--f:var(--cev);--s:var(--sev)">Evaluate</span><span class="n tr on" style="--f:var(--cdet);--s:var(--sdet)">+ Trace</span></div></div><h1 class="at">Collecting runtime evidence</h1><div class="ab"><div class="dg"><div class="row" style="gap:0;align-items:center">
<div><div class="note" style="margin-bottom:4px">Bug report · StepsToReproduce</div><div class="cb" style="width:230px">from sympy import *
x = Symbol('x')
e = coth(log(tan(x)))
e.subs(x, 2)</div><div class="note" style="margin-top:4px">Expected: completes without an error</div></div>
<span class="ar" style="width:56px"><i>extract</i><svg width="56" height="10"><line x1="0" y1="5" x2="53" y2="5" stroke="#535461" stroke-width="1.5"/><path d="M48 1L54 5L48 9" fill="none" stroke="#535461" stroke-width="1.5"/></svg></span>
<div class="k det" style="width:220px"><b>Sandbox + runtime tracer</b>no network · local interpreter for sympy, seaborn, flask; else the SWE-Bench Docker image<div class='cb' style='margin-top:6px;font-size:12px;padding:5px 8px'><span class=e>NameError: name 'cotm'</span>
<span class=e>is not defined</span></div></div>
<span class="ar" style="width:40px"><svg width="40" height="10"><line x1="0" y1="5" x2="37" y2="5" stroke="#535461" stroke-width="1.5"/><path d="M32 1L38 5L32 9" fill="none" stroke="#535461" stroke-width="1.5"/></svg></span>
<div class="col" style="gap:10px">
<div class="k det" style="width:200px"><b>Executed functions</b>221 repository functions ran, <span class='cb' style='display:inline;padding:0 4px;font-size:12px'>coth.eval</span> among them</div>
<div class="k det" style="width:200px"><b>Exception location</b>the traceback ends in <code>coth.eval</code></div>
</div></div>
<div style="margin-top:20px"><div class="note" style="margin-bottom:6px">Where the evidence goes (dashed: supporting evidence)</div>
<div class="row" style="gap:0"><div class="k det" style="width:150px"><b>Execution evidence</b><code>trace.json</code></div>
<span class="ar" style="width:40px"><svg width="40" height="10"><line x1="0" y1="5" x2="37" y2="5" stroke="#535461" stroke-width="1.5" stroke-dasharray="4 3"/><path d="M32 1L38 5L32 9" fill="none" stroke="#535461" stroke-width="1.5"/></svg></span><div class="col" style="gap:6px">
<div class="k det" style="width:330px;padding:5px 10px"><b>Candidate ranking</b>re-ranked at the start of Layer 3; code that ran is marked <code>[ran]</code></div>
<div class="k slm" style="width:330px;padding:5px 10px"><b>Layer 3 agents</b>see the trace summary next to the candidates</div>
<div class="k slm" style="width:330px;padding:5px 10px"><b>Layer 4 fixer</b>line hints; self-test skips report lines that never reach the located code</div></div></div></div>
<div class="k wh" style="margin-top:6px;font-size:13px"><b style="display:inline">Important.</b> Tracing records evidence; it does not identify the root cause. A reproduction is useful but not required: without runnable code, the pipeline continues.</div></div><aside class="dd"><div class="sd"><h4>Problem</h4><p>Textual similarity does not show which functions take part in a failure.</p></div><div class="sd dec"><h4>Design decision</h4><p>Use real execution as evidence instead of only the model's reading of the report — and do not make a model-written reproduction a prerequisite.</p></div><div class="sd"><h4>Why this design</h4><ul><li>Evidence independent of the model</li><li>Points at functions involved in the failure</li><li>Shrinks the search space</li><li>Never blocks the pipeline when the report has no runnable code</li></ul></div><div class="sd src">Our first design required a model-written reproduction test before any fix; it lost most bugs at that step.</div></aside></div>

Notes: Before asking a model anything, we run the report's example and watch which functions run. For this bug the traceback ends in coth.eval. The evidence re-ranks the candidates at the start of Layer 3, is shown to the agents, and later helps the fixer's self-test. Tracing does not find the cause by itself, and it is not mandatory.

---
brief: architecture, implementation, design
report: IV-A

<div class="ahd"><div class="eyebrow">03 / Architecture · 4 of 11</div><div class="navs"><span class="n" style="--f:var(--cdet);--s:var(--sdet)">01 Index</span><span class="sep">→</span><span class="n on" style="--f:var(--cdet);--s:var(--sdet)">02 Retrieve</span><span class="sep">→</span><span class="n" style="--f:var(--cslm);--s:var(--sslm)">03 Locate</span><span class="sep">→</span><span class="n" style="--f:var(--cslm);--s:var(--sslm)">04 Fix</span><span class="sep">→</span><span class="n" style="--f:var(--cev);--s:var(--sev)">Evaluate</span><span class="n tr" style="--f:var(--cdet);--s:var(--sdet)">+ Trace</span></div></div><h1 class="at">Narrowing the repository search space</h1><div class="ab"><div class="dg"><div class="k in" style="text-align:center;padding:6px"><b>Bug report + structural index</b></div>
<div class="row" style="justify-content:space-around"><span class="ar" style="height:18px;flex-direction:row"><svg width="10" height="18"><line x1="5" y1="0" x2="5" y2="15" stroke="#535461" stroke-width="1.5"/><path d="M1 10L5 16L9 10" fill="none" stroke="#535461" stroke-width="1.5"/></svg></span><span class="ar" style="height:18px;flex-direction:row"><svg width="10" height="18"><line x1="5" y1="0" x2="5" y2="15" stroke="#535461" stroke-width="1.5"/><path d="M1 10L5 16L9 10" fill="none" stroke="#535461" stroke-width="1.5"/></svg></span><span class="ar" style="height:18px;flex-direction:row"><svg width="10" height="18"><line x1="5" y1="0" x2="5" y2="15" stroke="#535461" stroke-width="1.5"/><path d="M1 10L5 16L9 10" fill="none" stroke="#535461" stroke-width="1.5"/></svg></span><span class="ar" style="height:18px;flex-direction:row"><svg width="10" height="18"><line x1="5" y1="0" x2="5" y2="15" stroke="#535461" stroke-width="1.5"/><path d="M1 10L5 16L9 10" fill="none" stroke="#535461" stroke-width="1.5"/></svg></span></div>
<div class="row" style="gap:10px;justify-content:space-between"><div class="col" style="align-items:center;gap:0"><div class="k det" style="width:190px;height:178px"><b>① Name mentions</b>names of entities and files in the report or traceback<div style='margin-top:4px;color:#272735'><b style='font-weight:560'>Purpose:</b> direct symbol match</div><div class='note' style='margin-top:4px'>report names: <code>coth</code> <code>log</code> <code>tan</code></div></div><span class="ar" style="height:22px;flex-direction:row"><svg width="10" height="22"><line x1="5" y1="0" x2="5" y2="19" stroke="#535461" stroke-width="1.5"/><path d="M1 14L5 20L9 14" fill="none" stroke="#535461" stroke-width="1.5"/></svg></span></div><div class="col" style="align-items:center;gap:0"><div class="k det" style="width:190px;height:178px"><b>② BM25</b>keyword match of the report against each entity's code<div style='margin-top:4px;color:#272735'><b style='font-weight:560'>Purpose:</b> lexical similarity</div><div class='note' style='margin-top:4px'>terms such as <code>subs</code>, <code>NameError</code></div></div><span class="ar" style="height:22px;flex-direction:row"><svg width="10" height="22"><line x1="5" y1="0" x2="5" y2="19" stroke="#535461" stroke-width="1.5"/><path d="M1 14L5 20L9 14" fill="none" stroke="#535461" stroke-width="1.5"/></svg></span></div><div class="col" style="align-items:center;gap:0"><div class="k det" style="width:190px;height:178px"><b>③ Graph walk</b>neighbours of the top mention and BM25 hits, along the code graph<div style='margin-top:4px;color:#272735'><b style='font-weight:560'>Purpose:</b> structural relevance</div><div class='note' style='margin-top:4px'>callers and callees of the hits</div></div><span class="ar" style="height:22px;flex-direction:row"><svg width="10" height="22"><line x1="5" y1="0" x2="5" y2="19" stroke="#535461" stroke-width="1.5"/><path d="M1 14L5 20L9 14" fill="none" stroke="#535461" stroke-width="1.5"/></svg></span></div><div class="col" style="align-items:center;gap:0"><div class="k det" style="width:190px;height:178px"><b>④ Embeddings</b><code>nomic-embed-text</code> similarity to the report; cached per repository<div style='margin-top:4px;color:#272735'><b style='font-weight:560'>Purpose:</b> semantic similarity</div><div class='note' style='margin-top:4px'>top 3 in this run: <code>coth</code>, <code>coth.eval</code>, <code>…_compute_transform</code></div></div><span class="ar" style="height:22px;flex-direction:row"><svg width="10" height="22"><line x1="5" y1="0" x2="5" y2="19" stroke="#535461" stroke-width="1.5"/><path d="M1 14L5 20L9 14" fill="none" stroke="#535461" stroke-width="1.5"/></svg></span></div></div>
<div class="k det" style="text-align:center;padding:6px"><b>Rank fusion</b>reciprocal rank fusion (k = 60) with weights 1 · 1 · 0.5 · 3 → one ranked list of entities and files</div>
<div class="row" style="justify-content:center"><span class="ar" style="height:20px;flex-direction:row"><svg width="10" height="20"><line x1="5" y1="0" x2="5" y2="17" stroke="#535461" stroke-width="1.5"/><path d="M1 12L5 18L9 12" fill="none" stroke="#535461" stroke-width="1.5"/></svg></span></div>
<div class="row" style="gap:14px;align-items:center;justify-content:center"><div class="k det" style="width:420px;text-align:center;padding:6px"><b>Ranked candidates</b>top 50 entities, including <code>coth.eval</code>; positions are not shown here</div>
<span class="note">← trace evidence re-ranks these at the start of Layer 3</span></div></div><aside class="dd"><div class="sd"><h4>Problem</h4><p>Code can be relevant to a bug in different ways; any single retrieval technique misses some of it.</p></div><div class="sd dec"><h4>Design decision</h4><p>Combine four complementary signals instead of trusting one search method.</p></div><div class="sd"><h4>Why this design</h4><ul><li>Mentions catch explicit references</li><li>BM25 catches shared vocabulary</li><li>The graph catches structural neighbours</li><li>Embeddings catch meaning</li><li>Retrieval narrows the search; it does not pick the faulty function</li></ul></div><div class="sd src">Retrieval code ported from <i>context-engineering-v2</i>; the four-way fusion and its weights are ours.</div></aside></div>

Notes: Each signal produces its own ranked list; reciprocal rank fusion combines them. Weights: mentions 1, BM25 1, graph 0.5, embeddings 3. For this bug the embedding signal alone already put coth and coth.eval at the top. The output is a candidate list, not an answer: choosing the faulty function is Layer 3's job.

---
brief: architecture, agentic, implementation
report: IV-C

<div class="ahd"><div class="eyebrow">03 / Architecture · 5 of 11</div><div class="navs"><span class="n" style="--f:var(--cdet);--s:var(--sdet)">01 Index</span><span class="sep">→</span><span class="n" style="--f:var(--cdet);--s:var(--sdet)">02 Retrieve</span><span class="sep">→</span><span class="n on" style="--f:var(--cslm);--s:var(--sslm)">03 Locate</span><span class="sep">→</span><span class="n" style="--f:var(--cslm);--s:var(--sslm)">04 Fix</span><span class="sep">→</span><span class="n" style="--f:var(--cev);--s:var(--sev)">Evaluate</span><span class="n tr" style="--f:var(--cdet);--s:var(--sdet)">+ Trace</span></div></div><h1 class="at">From relevant candidates to a problem location</h1><div class="ab" style="grid-template-columns:1fr 250px"><div class="dg"><div class="row" style="gap:0;align-items:center">
<div class="k det" style="width:110px"><b>Ranked candidates + runtime evidence</b>top 8 candidates, code that ran marked <code>[ran]</code>; the bug report</div>
<span class="ar" style="width:24px"><svg width="24" height="10"><line x1="0" y1="5" x2="21" y2="5" stroke="#535461" stroke-width="1.5"/><path d="M16 1L22 5L16 9" fill="none" stroke="#535461" stroke-width="1.5"/></svg></span>
<div class="bnd" style="padding:22px 10px 10px"><span class="bl">Harness-controlled localization</span><div class="row" style="gap:0">
<div class="k slm" style="width:150px;height:286px"><b>Explorer<small>cp 1–3</small></b><div><b style='font-weight:560'>Does:</b> investigates candidates; names a primary suspect and the bug</div><div style='margin-top:3px'><b style='font-weight:560'>In:</b> candidates, trace, report</div><div style='margin-top:3px'><b style='font-weight:560'>Out:</b> suspect + first diagnosis</div><div class='note' style='margin-top:5px;border-top:1px dashed #c9c8dc;padding-top:4px'>Run: <code>get_code(coth.eval)</code>, <code>get_code(cot.eval)</code> → PRIMARY <code>coth.eval</code></div></div>
<span class="ar" style="width:36px"><i>notes</i><svg width="36" height="10"><line x1="0" y1="5" x2="33" y2="5" stroke="#535461" stroke-width="1.5"/><path d="M28 1L34 5L28 9" fill="none" stroke="#535461" stroke-width="1.5"/></svg></span>
<div class="k slm" style="width:150px;height:286px"><b>Writer<small>cp 4–5</small></b><div><b style='font-weight:560'>Does:</b> compares the suspect with rival code; picks functions to edit; writes a structured report</div><div style='margin-top:3px'><b style='font-weight:560'>In:</b> Explorer's notes</div><div style='margin-top:3px'><b style='font-weight:560'>Out:</b> draft problem report (JSON)</div><div class='note' style='margin-top:5px;border-top:1px dashed #c9c8dc;padding-top:4px'>Run: <code>choose_edit</code> → <code>[coth.eval]</code></div></div>
<span class="ar" style="width:36px"><i>draft</i><svg width="36" height="10"><line x1="0" y1="5" x2="33" y2="5" stroke="#535461" stroke-width="1.5"/><path d="M28 1L34 5L28 9" fill="none" stroke="#535461" stroke-width="1.5"/></svg></span>
<div class="k slm" style="width:150px;height:286px"><b>Reviewer</b><div><b style='font-weight:560'>Does:</b> re-checks the draft against the code; corrects it</div><div style='margin-top:3px'><b style='font-weight:560'>In:</b> draft report</div><div style='margin-top:3px'><b style='font-weight:560'>Out:</b> revised report + evidence</div><div class='note' style='margin-top:5px;border-top:1px dashed #c9c8dc;padding-top:4px'>Run: <code>search_codebase("cotm")</code>, <code>get_subgraph(coth.eval)</code></div></div>
</div></div><span class="ar" style="width:24px"><svg width="24" height="10"><line x1="0" y1="5" x2="21" y2="5" stroke="#535461" stroke-width="1.5"/><path d="M16 1L22 5L16 9" fill="none" stroke="#535461" stroke-width="1.5"/></svg></span>
<div class="col" style="gap:4px"><div class="note">Abridged from <code>agent_report.json</code></div><div class="cb" style="font-size:11px;width:150px;white-space:pre-wrap">{
 "primary": "coth.eval",
 "edit_locations":
   ["coth.eval"],
 "RootCause": "'cotm' is
   not defined …"
}</div></div></div>
<div class="note" style="margin-top:12px">Read-only tools for all three agents: <span class="tag">get_code</span><span class="tag">search_codebase</span><span class="tag">get_subgraph</span><span class="tag">get_file_context</span> — the same qwen3:14b in three roles.</div></div><aside class="dd"><div class="sd"><h4>Problem</h4><p>Retrieval finds relevant code, but not which function needs fixing.</p></div><div class="sd dec"><h4>Design decision</h4><p>Split investigation, report writing and review into narrow reasoning tasks.</p></div><div class="sd"><h4>Why this design</h4><ul><li>Each task is small enough for a 14B model</li><li>A review step before any code changes</li><li>Localization tools are read-only</li><li>The fixer gets a focused location</li></ul></div><div class="sd src">Explorer, writer and reviewer agents are ported from <i>context-engineering-v2</i>; we changed how they are driven (next slide).</div></aside></div>

Notes: The explorer investigates the candidates and names a suspect; the writer turns the findings into a structured report and picks the functions to edit; the reviewer checks that report against the code. All three are the same local model in different roles, and none of them can edit code. For this bug the explorer read coth.eval and cot.eval, the writer chose coth.eval, and the reviewer searched for cotm.

---
brief: agentic, design, contribution
report: IV-C

<div class="ahd"><div class="eyebrow">03 / Architecture · 6 of 11</div><div class="navs"><span class="n" style="--f:var(--cdet);--s:var(--sdet)">01 Index</span><span class="sep">→</span><span class="n" style="--f:var(--cdet);--s:var(--sdet)">02 Retrieve</span><span class="sep">→</span><span class="n on" style="--f:var(--cslm);--s:var(--sslm)">03 Locate</span><span class="sep">→</span><span class="n" style="--f:var(--cslm);--s:var(--sslm)">04 Fix</span><span class="sep">→</span><span class="n" style="--f:var(--cev);--s:var(--sev)">Evaluate</span><span class="n tr" style="--f:var(--cdet);--s:var(--sdet)">+ Trace</span></div></div><h1 class="at">Why we do not use one long agent loop</h1><div style="display:grid;grid-template-columns:330px 1fr;gap:18px"><div class="k wh" style="padding:12px 14px"><b>Before · one long, model-driven exploration</b>
<div class="row" style="gap:0;margin-top:8px"><span class="k wh" style="padding:4px 9px;font-size:12px">Step 1</span><span class="ar" style="width:18px"><svg width="18" height="10"><line x1="0" y1="5" x2="15" y2="5" stroke="#535461" stroke-width="1.5"/><path d="M10 1L16 5L10 9" fill="none" stroke="#535461" stroke-width="1.5"/></svg></span><span class="k wh" style="padding:4px 9px;font-size:12px">Step 2</span><span class="ar" style="width:18px"><svg width="18" height="10"><line x1="0" y1="5" x2="15" y2="5" stroke="#535461" stroke-width="1.5"/><path d="M10 1L16 5L10 9" fill="none" stroke="#535461" stroke-width="1.5"/></svg></span><span class="k wh" style="padding:4px 9px;font-size:12px">Step 3</span><span class="ar" style="width:18px"><svg width="18" height="10"><line x1="0" y1="5" x2="15" y2="5" stroke="#535461" stroke-width="1.5"/><path d="M10 1L16 5L10 9" fill="none" stroke="#535461" stroke-width="1.5"/></svg></span><span class="k wh" style="padding:4px 9px;font-size:12px">Step 4</span><span class="ar" style="width:18px"><svg width="18" height="10"><line x1="0" y1="5" x2="15" y2="5" stroke="#535461" stroke-width="1.5"/><path d="M10 1L16 5L10 9" fill="none" stroke="#535461" stroke-width="1.5"/></svg></span><span class="k wh" style="padding:4px 9px;font-size:12px">…</span><span class="ar" style="width:18px"><svg width="18" height="10"><line x1="0" y1="5" x2="15" y2="5" stroke="#535461" stroke-width="1.5"/><path d="M10 1L16 5L10 9" fill="none" stroke="#535461" stroke-width="1.5"/></svg></span><span class="k wh" style="padding:4px 9px;font-size:12px">Step 100</span></div>
<div style="margin-top:10px;height:14px;border-radius:7px;background:linear-gradient(90deg,#e0e0e7 0%,#edecf9 100%);border:1px solid #ddd"></div>
<div class="note" style="margin-top:3px">growing conversation history →</div>
<div style="margin-top:8px;color:var(--err);font-size:13px">repeated actions · context overflow · loss of direction · re-prompted when it stops early</div></div><div class="k wh" style="padding:12px 14px"><b>After · harness-driven checkpoints</b>
<div class="k det" style="margin-top:8px;padding:5px 10px;text-align:center"><b style="display:inline">Deterministic harness</b> · order · budgets · context guard · what the model sees</div>
<div class="row" style="justify-content:space-around;padding:0 36px 0 20px"><span class="ar" style="height:18px;flex-direction:row"><svg width="10" height="18"><line x1="5" y1="0" x2="5" y2="15" stroke="#535461" stroke-width="1.5" stroke-dasharray="4 3"/><path d="M1 10L5 16L9 10" fill="none" stroke="#535461" stroke-width="1.5"/></svg></span><span class="ar" style="height:18px;flex-direction:row"><svg width="10" height="18"><line x1="5" y1="0" x2="5" y2="15" stroke="#535461" stroke-width="1.5" stroke-dasharray="4 3"/><path d="M1 10L5 16L9 10" fill="none" stroke="#535461" stroke-width="1.5"/></svg></span><span class="ar" style="height:18px;flex-direction:row"><svg width="10" height="18"><line x1="5" y1="0" x2="5" y2="15" stroke="#535461" stroke-width="1.5" stroke-dasharray="4 3"/><path d="M1 10L5 16L9 10" fill="none" stroke="#535461" stroke-width="1.5"/></svg></span><span class="ar" style="height:18px;flex-direction:row"><svg width="10" height="18"><line x1="5" y1="0" x2="5" y2="15" stroke="#535461" stroke-width="1.5" stroke-dasharray="4 3"/><path d="M1 10L5 16L9 10" fill="none" stroke="#535461" stroke-width="1.5"/></svg></span><span class="ar" style="height:18px;flex-direction:row"><svg width="10" height="18"><line x1="5" y1="0" x2="5" y2="15" stroke="#535461" stroke-width="1.5" stroke-dasharray="4 3"/><path d="M1 10L5 16L9 10" fill="none" stroke="#535461" stroke-width="1.5"/></svg></span></div>
<div class="row" style="gap:0"><div class="k slm" style="width:104px;padding:6px 9px"><b>cp1</b><div class='note'>Explorer</div><div style='font-size:12px'>4 tool steps</div></div><span class="col" style="align-items:center;width:52px"><span class="tag" style="background:#edecf9;border-color:#c9c8dc">notes</span><span class="ar" style="width:34px"><svg width="34" height="10"><line x1="0" y1="5" x2="31" y2="5" stroke="#535461" stroke-width="1.5"/><path d="M26 1L32 5L26 9" fill="none" stroke="#535461" stroke-width="1.5"/></svg></span></span><div class="k slm" style="width:104px;padding:6px 9px"><b>cp2–3</b><div class='note'>Explorer</div><div style='font-size:12px'>3 tool steps</div></div><span class="col" style="align-items:center;width:52px"><span class="tag" style="background:#edecf9;border-color:#c9c8dc">notes</span><span class="ar" style="width:34px"><svg width="34" height="10"><line x1="0" y1="5" x2="31" y2="5" stroke="#535461" stroke-width="1.5"/><path d="M26 1L32 5L26 9" fill="none" stroke="#535461" stroke-width="1.5"/></svg></span></span><div class="k slm" style="width:104px;padding:6px 9px"><b>cp4</b><div class='note'>Writer</div><div style='font-size:12px'>3 tool steps</div></div><span class="col" style="align-items:center;width:52px"><span class="tag" style="background:#edecf9;border-color:#c9c8dc">notes</span><span class="ar" style="width:34px"><svg width="34" height="10"><line x1="0" y1="5" x2="31" y2="5" stroke="#535461" stroke-width="1.5"/><path d="M26 1L32 5L26 9" fill="none" stroke="#535461" stroke-width="1.5"/></svg></span></span><div class="k slm" style="width:104px;padding:6px 9px"><b>cp5</b><div class='note'>Writer</div><div style='font-size:12px'>1 call, no tools</div></div><span class="col" style="align-items:center;width:52px"><span class="tag" style="background:#edecf9;border-color:#c9c8dc">notes</span><span class="ar" style="width:34px"><svg width="34" height="10"><line x1="0" y1="5" x2="31" y2="5" stroke="#535461" stroke-width="1.5"/><path d="M26 1L32 5L26 9" fill="none" stroke="#535461" stroke-width="1.5"/></svg></span></span><div class="k slm" style="width:104px;padding:6px 9px"><b>Reviewer</b><div class='note'></div><div style='font-size:12px'>3 tool steps</div></div></div></div></div><div style="display:grid;grid-template-columns:repeat(3,1fr);gap:8px 18px;margin-top:12px"><div style="font-size:13.5px"><b style="font-weight:580">Execution order</b><span style="color:var(--muted)"> — checkpoints run in a fixed sequence</span></div><div style="font-size:13.5px"><b style="font-weight:580">Budgets</b><span style="color:var(--muted)"> — each checkpoint has its own small budget</span></div><div style="font-size:13.5px"><b style="font-weight:580">Context management</b><span style="color:var(--muted)"> — prompts measured and shortened before they overflow</span></div><div style="font-size:13.5px"><b style="font-weight:580">Candidate selection</b><span style="color:var(--muted)"> — the harness chooses which code to show</span></div><div style="font-size:13.5px"><b style="font-weight:580">Structured handoffs</b><span style="color:var(--muted)"> — closing notes pass on, not the full history</span></div><div style="font-size:13.5px"><b style="font-weight:580">Entity validation</b><span style="color:var(--muted)"> — names the model writes are snapped to real index entities</span></div></div><div class="decl" style="margin-top:14px"><b>Design decision</b><span>Take control of the exploration away from the model: a small model only has to finish the current bounded task.</span></div>

Notes: The locator we built on ran one agent for up to 100 steps and re-prompted it when it stopped early. A small model loses track of that. We split the work into checkpoints with their own budgets and expected outputs; between them, the harness decides what the model sees, passes on only closing notes, keeps prompts inside the context, and maps the names the model writes to real code. Checkpoints 2 and 3 run as one short loop.

---
brief: agentic, implementation, design
report: IV-D

<div class="ahd"><div class="eyebrow">03 / Architecture · 7 of 11</div><div class="navs"><span class="n" style="--f:var(--cdet);--s:var(--sdet)">01 Index</span><span class="sep">→</span><span class="n" style="--f:var(--cdet);--s:var(--sdet)">02 Retrieve</span><span class="sep">→</span><span class="n" style="--f:var(--cslm);--s:var(--sslm)">03 Locate</span><span class="sep">→</span><span class="n on" style="--f:var(--cslm);--s:var(--sslm)">04 Fix</span><span class="sep">→</span><span class="n" style="--f:var(--cev);--s:var(--sev)">Evaluate</span><span class="n tr" style="--f:var(--cdet);--s:var(--sdet)">+ Trace</span></div></div><h1 class="at">A focused, tool-calling repair agent</h1><div class="ab"><div class="dg"><div class="row" style="gap:0;align-items:center">
<div class="k in" style="width:178px"><b>Problem location</b>from Layer 3<div class='cb' style='margin-top:6px;font-size:11px;padding:4px 6px'>function: coth.eval
issue: undefined
       cotm</div></div>
<span class="ar" style="width:36px"><svg width="36" height="10"><line x1="0" y1="5" x2="33" y2="5" stroke="#535461" stroke-width="1.5"/><path d="M28 1L34 5L28 9" fill="none" stroke="#535461" stroke-width="1.5"/></svg></span>
<div class="col" style="gap:0;align-items:center">
<div class="k slm" style="width:360px;text-align:center"><b>qwen3:14b fixer</b>plans the change (one call), then chooses tools in any order</div>
<div class="row" style="gap:120px"><span class="ar" style="height:26px;flex-direction:row"><svg width="10" height="26"><line x1="5" y1="0" x2="5" y2="23" stroke="#535461" stroke-width="1.5"/><path d="M1 18L5 24L9 18" fill="none" stroke="#535461" stroke-width="1.5"/></svg><i style='margin:0 0 0 6px'>proposes a tool call</i></span><span class="ar" style="height:26px;flex-direction:row"><span style="font-family:ui-monospace,Menlo,monospace;color:#535461;margin-right:6px">result / feedback</span><svg width="10" height="26"><line x1="5" y1="26" x2="5" y2="3" stroke="#535461" stroke-width="1.5" stroke-dasharray="4 3"/><path d="M1 8L5 2L9 8" fill="none" stroke="#535461" stroke-width="1.5"/></svg></span></div>
<div class="bnd" style="width:430px"><span class="bl">Harness executes the tools</span><div style="display:grid;grid-template-columns:1fr 1fr;gap:6px"><div class="k det" style="padding:6px 10px"><b><code style='background:none;padding:0'>view_code</code></b>inspect a located function</div><div class="k det" style="padding:6px 10px"><b><code style='background:none;padding:0'>state_cause</code></b>explain the root cause</div><div class="k det" style="padding:6px 10px"><b><code style='background:none;padding:0'>replace / write_function</code></b>modify the function</div><div class="k det" style="padding:6px 10px"><b><code style='background:none;padding:0'>run_check</code></b>run the self-test</div><div class="k det" style="padding:6px 10px"><b><code style='background:none;padding:0'>submit</code></b>request final submission</div></div></div>
</div></div>
<div class="row" style="gap:0;margin-top:14px;align-items:center">
<div><div class="note" style="margin-bottom:4px">Running example: the edit in <code>coth.eval</code> (line 590)</div><div class="cb" style="width:400px"><span class="e">- if cotm is S.ComplexInfinity:</span>
<span class="g">+ if cothm is S.ComplexInfinity:</span></div></div>
<span class="ar" style="width:36px"><svg width="36" height="10"><line x1="0" y1="5" x2="33" y2="5" stroke="#535461" stroke-width="1.5"/><path d="M28 1L34 5L28 9" fill="none" stroke="#535461" stroke-width="1.5"/></svg></span><div class="k det" style="width:200px"><b>Candidate patch</b>the selected attempt is saved as <code>patch.diff</code></div></div>
<div class="row" style="gap:6px;margin-top:12px;flex-wrap:wrap"><span class="tag">qwen3:14b</span><span class="tag">Ollama</span><span class="tag">18 turns max</span><span class="tag">16K context</span><span class="tag">edits: located functions only</span></div></div><aside class="dd"><div class="sd"><h4>Problem</h4><p>A free agent would re-explore the repository and could change unrelated code.</p></div><div class="sd dec"><h4>Design decision</h4><p>Restrict the editable scope and expose a small set of explicit repair tools.</p></div><div class="sd"><h4>Why this design</h4><ul><li>No repeated repository exploration</li><li>Reasoning stays on the located problem</li><li>Unrelated functions cannot be edited</li><li>Every action is observable and controllable</li></ul></div><div class="sd src">Edits are exact old → new replacements as in SWE-Agent's editor; free tool order as in mini-swe-agent.</div></aside></div>

Notes: The fixer starts from the problem location. It first plans the change in one call, then works through five tools. The model only proposes a tool call; the harness executes it, checks it against the rules on the next slide, and returns the result. For this bug it replaced cotm with cothm in coth.eval.

---
brief: design, contribution, agentic
report: IV-D

<div class="ahd"><div class="eyebrow">03 / Architecture · 8 of 11</div><div class="navs"><span class="n" style="--f:var(--cdet);--s:var(--sdet)">01 Index</span><span class="sep">→</span><span class="n" style="--f:var(--cdet);--s:var(--sdet)">02 Retrieve</span><span class="sep">→</span><span class="n" style="--f:var(--cslm);--s:var(--sslm)">03 Locate</span><span class="sep">→</span><span class="n on" style="--f:var(--cslm);--s:var(--sslm)">04 Fix</span><span class="sep">→</span><span class="n" style="--f:var(--cev);--s:var(--sev)">Evaluate</span><span class="n tr" style="--f:var(--cdet);--s:var(--sdet)">+ Trace</span></div></div><h1 class="at">Engineering rules, not just prompt instructions</h1><div class="row" style="gap:0;align-items:flex-start"><div class="k slm" style="width:118px;padding:6px 10px"><b>Model proposes an edit</b></div><span class="ar" style="width:30px"><i>yes</i><svg width="30" height="10"><line x1="0" y1="5" x2="27" y2="5" stroke="#535461" stroke-width="1.5"/><path d="M22 1L28 5L22 9" fill="none" stroke="#535461" stroke-width="1.5"/></svg></span><div class="col" style="align-items:center"><div style='height:30px'></div><div class="dia">Cause stated?</div><span class="ar" style="height:30px;flex-direction:row"><svg width="10" height="30"><line x1="5" y1="0" x2="5" y2="27" stroke="#272735" stroke-width="1.5"/><path d="M1 22L5 28L9 22" fill="none" stroke="#272735" stroke-width="1.5"/></svg><i style="margin-left:5px;color:#272735">no</i></span></div><span class="ar" style="width:30px"><i>yes</i><svg width="30" height="10"><line x1="0" y1="5" x2="27" y2="5" stroke="#535461" stroke-width="1.5"/><path d="M22 1L28 5L22 9" fill="none" stroke="#535461" stroke-width="1.5"/></svg></span><div class="col" style="align-items:center"><div style='height:30px'></div><div class="dia">Inside located code?</div><span class="ar" style="height:30px;flex-direction:row"><svg width="10" height="30"><line x1="5" y1="0" x2="5" y2="27" stroke="#272735" stroke-width="1.5"/><path d="M1 22L5 28L9 22" fill="none" stroke="#272735" stroke-width="1.5"/></svg><i style="margin-left:5px;color:#272735">no</i></span></div><span class="ar" style="width:30px"><i>yes</i><svg width="30" height="10"><line x1="0" y1="5" x2="27" y2="5" stroke="#535461" stroke-width="1.5"/><path d="M22 1L28 5L22 9" fill="none" stroke="#535461" stroke-width="1.5"/></svg></span><div class="col" style="align-items:center"><div style='height:30px'></div><div class="dia">Over ½ rewritten, no reason?</div><span class="ar" style="height:30px;flex-direction:row"><svg width="10" height="30"><line x1="5" y1="0" x2="5" y2="27" stroke="#272735" stroke-width="1.5"/><path d="M1 22L5 28L9 22" fill="none" stroke="#272735" stroke-width="1.5"/></svg><i style="margin-left:5px;color:#272735">yes</i></span></div><span class="ar" style="width:30px"><i>no</i><svg width="30" height="10"><line x1="0" y1="5" x2="27" y2="5" stroke="#535461" stroke-width="1.5"/><path d="M22 1L28 5L22 9" fill="none" stroke="#535461" stroke-width="1.5"/></svg></span><div class="k det" style="width:96px;padding:6px 10px"><b>Edit accepted</b></div><span class="ar" style="width:26px"><svg width="26" height="10"><line x1="0" y1="5" x2="23" y2="5" stroke="#535461" stroke-width="1.5"/><path d="M18 1L24 5L18 9" fill="none" stroke="#535461" stroke-width="1.5"/></svg></span><div class="k det" style="width:96px;padding:6px 10px"><b><code style='background:none;padding:0'>run_check</code></b></div><span class="ar" style="width:26px"><svg width="26" height="10"><line x1="0" y1="5" x2="23" y2="5" stroke="#535461" stroke-width="1.5"/><path d="M18 1L24 5L18 9" fill="none" stroke="#535461" stroke-width="1.5"/></svg></span><div class="k det" style="width:112px;padding:6px 10px"><b>Submission policy</b>verdict-aware</div></div><div class="k bad" style="margin:2px 0 0 118px;width:640px;padding:5px 10px;text-align:center"><b>Refused → feedback returned to the model, which may try again</b></div><div class="note" style="margin:4px 0 10px">Conceptual view of the constraints, not a fixed sequence of every tool call.</div><div class="row" style="gap:12px;align-items:stretch"><div class="k det" style="flex:1"><b>1 · Cause before edit</b>No edit is accepted until <code>state_cause</code> names the function, observed and expected behaviour, and the cause.<div class='note' style='margin-top:4px'>Purpose: prevents premature edits</div></div><div class="k det" style="flex:1"><b>2 · Proportionate edits</b>Rewriting more than half of a function is refused unless the model justifies it.<div class='note' style='margin-top:4px'>Purpose: prevents needless rewrites</div></div><div class="k det" style="flex:1"><b>3 · Controlled submission</b><code>submit</code> is refused until the check confirms the fix while turns remain. If the check cannot tell, a checked change may be submitted.<div class='note' style='margin-top:4px'>Purpose: reduces unsupported claims of success</div></div><div class="k det" style="flex:1"><b>4 · Best, not last</b>When turns run out, the harness keeps the highest-ranked attempt, not the latest.<div class='note' style='margin-top:4px'>Purpose: keeps a better earlier attempt</div></div></div><div class="decl" style="margin-top:14px"><b>Design decision</b><span>Implement engineering practice as executable constraints. They constrain behaviour; they do not guarantee that the diagnosis or the patch is correct.</span></div>

Notes: Small models edit before understanding, rewrite too much, submit confidently, and sometimes make later attempts worse. Each of these is now a rule the harness enforces, so the model cannot ignore it. The rules make the process more careful; they do not make a fix correct.

---
brief: design, contribution, evaluation
report: IV-D

<div class="ahd"><div class="eyebrow">03 / Architecture · 9 of 11</div><div class="navs"><span class="n" style="--f:var(--cdet);--s:var(--sdet)">01 Index</span><span class="sep">→</span><span class="n" style="--f:var(--cdet);--s:var(--sdet)">02 Retrieve</span><span class="sep">→</span><span class="n" style="--f:var(--cslm);--s:var(--sslm)">03 Locate</span><span class="sep">→</span><span class="n on" style="--f:var(--cslm);--s:var(--sslm)">04 Fix</span><span class="sep">→</span><span class="n" style="--f:var(--cev);--s:var(--sev)">Evaluate</span><span class="n tr" style="--f:var(--cdet);--s:var(--sdet)">+ Trace</span></div></div><h1 class="at">Judging patches through execution</h1><div class="ab"><div class="dg"><div class="row" style="gap:16px;justify-content:center"><div class="k wh" style="width:230px;text-align:center"><b>Original code</b><span class='tag'>report examples</span><span class='tag'>module tests</span></div><div class="k wh" style="width:230px;text-align:center"><b>Patched code</b><span class='tag'>report examples</span><span class='tag'>module tests</span></div></div>
<div class="row" style="justify-content:center;gap:200px"><span class="ar" style="height:20px;flex-direction:row"><svg width="10" height="20"><line x1="5" y1="0" x2="5" y2="17" stroke="#535461" stroke-width="1.5"/><path d="M1 12L5 18L9 12" fill="none" stroke="#535461" stroke-width="1.5"/></svg></span><span class="ar" style="height:20px;flex-direction:row"><svg width="10" height="20"><line x1="5" y1="0" x2="5" y2="17" stroke="#535461" stroke-width="1.5"/><path d="M1 12L5 18L9 12" fill="none" stroke="#535461" stroke-width="1.5"/></svg></span></div>
<div class="k det" style="width:480px;margin:0 auto;text-align:center;padding:5px 10px"><b>Execution results</b>each report line and test, before and after</div>
<div class="row" style="justify-content:center"><span class="ar" style="height:18px;flex-direction:row"><svg width="10" height="18"><line x1="5" y1="0" x2="5" y2="15" stroke="#535461" stroke-width="1.5"/><path d="M1 10L5 16L9 10" fill="none" stroke="#535461" stroke-width="1.5"/></svg></span></div>
<div class="k det" style="width:540px;margin:0 auto;padding:6px 12px"><b>Evidence filtering</b><span><b style='font-weight:560'>Environment rule:</b> drop report lines that fail on the original code for environment reasons (missing module, removed option)<br><b style='font-weight:560'>Unreached rule:</b> drop report lines that never execute the located code</span></div>
<div class="row" style="justify-content:center"><span class="ar" style="height:18px;flex-direction:row"><svg width="10" height="18"><line x1="5" y1="0" x2="5" y2="15" stroke="#535461" stroke-width="1.5"/><path d="M1 10L5 16L9 10" fill="none" stroke="#535461" stroke-width="1.5"/></svg></span></div>
<div class="k det" style="width:300px;margin:0 auto;text-align:center;padding:5px 10px"><b>Deterministic comparison</b></div>
<div class="row" style="justify-content:center;gap:10px;margin-top:10px"><span class="vd f">Fixed</span><span class="vd p">Partly fixed</span><span class="vd c">Can't tell</span><span class="vd n">Not fixed</span></div>
<div class="row" style="gap:14px;margin-top:14px;align-items:stretch">
<div class="cb" style="flex:1;font-size:12px">before: <span class="e">NameError: name 'cotm' is not defined</span>
after:  coth(log(-tan(2)))
45 existing module tests still pass
→ <b>FIXED</b> <span class="m">(a self-test verdict, not a guarantee)</span></div>
<div class="k bad" style="width:250px;padding:5px 10px"><b>Never used by the self-test</b>model-written reproduction tests · the developers' gold patch · SWE-Bench hidden tests</div></div>
</div><aside class="dd"><div class="sd"><h4>Problem</h4><p>A patch can look right and still not fix the bug — and the check can itself be wrong.</p></div><div class="sd dec"><h4>Design decision</h4><p>Verify by deterministic execution, and represent uncertainty explicitly.</p></div><div class="sd"><h4>Why this design</h4><ul><li>A wrong patch and an unverifiable patch are different situations</li><li>The model is never told “not fixed” when the check simply cannot tell</li><li>Only public evidence: the report and the repository's own tests</li><li>Can't tell is grey, not red</li></ul></div><div class="sd src">Model-written reproduction tests were tried and left out: they made the check less accurate.</div></aside></div>

Notes: run_check runs the report's examples and the located module's existing tests on the original and the patched code. Report lines that fail for environment reasons, or never reach the located code, are excluded. The comparison returns one of four verdicts. For this bug the NameError is gone and the 45 module tests still pass, so the verdict is fixed — a self-test judgement, not the official result.

---
brief: engineering, setup, evaluation
report: IV-D

<div class="ahd"><div class="eyebrow">03 / Architecture · 10 of 11</div><div class="navs"><span class="n" style="--f:var(--cdet);--s:var(--sdet)">01 Index</span><span class="sep">→</span><span class="n" style="--f:var(--cdet);--s:var(--sdet)">02 Retrieve</span><span class="sep">→</span><span class="n" style="--f:var(--cslm);--s:var(--sslm)">03 Locate</span><span class="sep">→</span><span class="n" style="--f:var(--cslm);--s:var(--sslm)">04 Fix</span><span class="sep">→</span><span class="n on" style="--f:var(--cev);--s:var(--sev)">Evaluate</span><span class="n tr" style="--f:var(--cdet);--s:var(--sdet)">+ Trace</span></div></div><h1 class="at">Separating repair from ground truth</h1><div class="ab"><div class="dg"><div class="bnd" style="border-color:#e0e0e7"><span class="bl">Repair pipeline · public inputs only</span><div class="row" style="gap:0"><div class="k det" style="width:150px;text-align:center;padding:6px"><b>Layer 1 · Index</b></div><span class="ar" style="width:26px"><svg width="26" height="10"><line x1="0" y1="5" x2="23" y2="5" stroke="#535461" stroke-width="1.5"/><path d="M18 1L24 5L18 9" fill="none" stroke="#535461" stroke-width="1.5"/></svg></span><div class="k det" style="width:150px;text-align:center;padding:6px"><b>Layer 2 · Retrieve</b></div><span class="ar" style="width:26px"><svg width="26" height="10"><line x1="0" y1="5" x2="23" y2="5" stroke="#535461" stroke-width="1.5"/><path d="M18 1L24 5L18 9" fill="none" stroke="#535461" stroke-width="1.5"/></svg></span><div class="k slm" style="width:150px;text-align:center;padding:6px"><b>Layer 3 · Locate</b></div><span class="ar" style="width:26px"><svg width="26" height="10"><line x1="0" y1="5" x2="23" y2="5" stroke="#535461" stroke-width="1.5"/><path d="M18 1L24 5L18 9" fill="none" stroke="#535461" stroke-width="1.5"/></svg></span><div class="k slm" style="width:150px;text-align:center;padding:6px"><b>Layer 4 · Fix</b></div></div>
<div class="note" style="margin-top:6px">Receives: bug report without <code>RootCause</code> · snapshot without git history · public code, examples and existing tests</div></div>
<div class="row" style="gap:0;padding-left:66px"><span style="width:176px"><span class="ar" style="height:46px;flex-direction:row"><svg width="10" height="46"><line x1="5" y1="0" x2="5" y2="43" stroke="#535461" stroke-width="1.5" stroke-dasharray="4 3"/><path d="M1 38L5 44L9 38" fill="none" stroke="#535461" stroke-width="1.5"/></svg><i style='margin:0 0 0 6px'>saved output</i></span></span><span style="width:176px"><span class="ar" style="height:46px;flex-direction:row"><svg width="10" height="46"><line x1="5" y1="0" x2="5" y2="43" stroke="#535461" stroke-width="1.5" stroke-dasharray="4 3"/><path d="M1 38L5 44L9 38" fill="none" stroke="#535461" stroke-width="1.5"/></svg><i style='margin:0 0 0 6px'>saved output</i></span></span><span style="width:176px"><span class="ar" style="height:46px;flex-direction:row"><svg width="10" height="46"><line x1="5" y1="0" x2="5" y2="43" stroke="#535461" stroke-width="1.5" stroke-dasharray="4 3"/><path d="M1 38L5 44L9 38" fill="none" stroke="#535461" stroke-width="1.5"/></svg><i style='margin:0 0 0 6px'>saved output</i></span></span><span style="width:176px"><span class="ar" style="height:46px;flex-direction:row"><svg width="10" height="46"><line x1="5" y1="0" x2="5" y2="43" stroke="#535461" stroke-width="1.5" stroke-dasharray="4 3"/><path d="M1 38L5 44L9 38" fill="none" stroke="#535461" stroke-width="1.5"/></svg><i style='margin:0 0 0 6px'>patch.diff</i></span></span></div>
<div style="border-top:2px dashed var(--err);position:relative;margin:2px 0 14px"><span style="position:absolute;right:0;top:-10px;background:var(--canvas);padding:0 6px;font-size:11.5px;letter-spacing:.06em;text-transform:uppercase;color:var(--err)">Ground-truth access boundary · nothing crosses upward</span></div>
<div class="bnd ev"><span class="bl">Independent evaluation</span>
<div class="row" style="gap:10px;align-items:stretch"><div style="flex:1"><div style="display:grid;grid-template-columns:repeat(4,1fr);gap:6px"><div class="k ev" style="padding:5px 9px;border-style:solid"><b>Index coverage</b>gold-patch lines inside indexed entities</div><div class="k ev" style="padding:5px 9px;border-style:solid"><b>Retrieval hit@k</b>right file / function in the top k</div><div class="k ev" style="padding:5px 9px;border-style:solid"><b>Trace coverage</b>a gold function ran in the trace</div><div class="k ev" style="padding:5px 9px;border-style:solid"><b>Localization</b>file and function hits</div><div class="k ev" style="padding:5px 9px;border-style:solid"><b>Patch resolution</b>official hidden tests</div><div class="k ev" style="padding:5px 9px;border-style:solid"><b>Self-test</b>precision and recall of its verdicts</div><div class="k ev" style="padding:5px 9px;border-style:solid"><b>Loss analysis</b>first layer to lose each bug</div></div></div>
<div class="col" style="gap:6px;width:170px"><div class="k bad" style="padding:6px 9px"><b>Private answer key</b><span style='color:#272735'>developers' gold patch · official <code>FAIL_TO_PASS</code> · <code>PASS_TO_PASS</code></span></div></div></div>
<div class="note" style="margin-top:6px">Final grading reuses SWE-Bench's instance Docker images, official test specs and log parsers.</div></div></div><aside class="dd"><div class="sd"><h4>Problem</h4><p>One overall resolution score does not say where or why the pipeline fails.</p></div><div class="sd dec"><h4>Design decision</h4><p>Make every component measurable on its own while keeping the ground truth out of the repair process.</p></div><div class="sd"><h4>Why this design</h4><ul><li>Finds the bottleneck layer</li><li>Lets one component be improved at a time</li><li>Supports modular experiments</li><li>Avoids leaking benchmark answers</li><li>Matches official SWE-Bench grading</li></ul></div></aside></div>

Notes: Every layer saves its output, and a separate evaluator measures it. Only the evaluators read the gold patch and the hidden tests; nothing flows from them back into the pipeline. This is how we found each bottleneck in turn: reproduction, then writing the change, then the self-test.

---
brief: design, contribution, learned
report: IV

<div class="ahd"><div class="eyebrow">03 / Architecture · 11 of 11</div><div class="navs"><span class="n on" style="--f:var(--cdet);--s:var(--sdet)">01 Index</span><span class="sep">→</span><span class="n on" style="--f:var(--cdet);--s:var(--sdet)">02 Retrieve</span><span class="sep">→</span><span class="n on" style="--f:var(--cslm);--s:var(--sslm)">03 Locate</span><span class="sep">→</span><span class="n on" style="--f:var(--cslm);--s:var(--sslm)">04 Fix</span><span class="sep">→</span><span class="n on" style="--f:var(--cev);--s:var(--sev)">Evaluate</span><span class="n tr on" style="--f:var(--cdet);--s:var(--sdet)">+ Trace</span></div></div><h1 class="at">What responsibilities did we take away from the model?</h1><div style="display:grid;grid-template-columns:1.5fr 1fr;gap:22px;align-items:start">
<div class="k det" style="padding:14px 18px"><b>Deterministic harness</b><div style="padding:5px 0;border-bottom:1px solid rgba(0,0,0,.08);font-size:15px">Repository parsing and indexing</div><div style="padding:5px 0;border-bottom:1px solid rgba(0,0,0,.08);font-size:15px">Retrieval orchestration</div><div style="padding:5px 0;border-bottom:1px solid rgba(0,0,0,.08);font-size:15px">Runtime tracing</div><div style="padding:5px 0;border-bottom:1px solid rgba(0,0,0,.08);font-size:15px">Checkpoint scheduling and budgets</div><div style="padding:5px 0;border-bottom:1px solid rgba(0,0,0,.08);font-size:15px">Context management</div><div style="padding:5px 0;border-bottom:1px solid rgba(0,0,0,.08);font-size:15px">Tool execution</div><div style="padding:5px 0;border-bottom:1px solid rgba(0,0,0,.08);font-size:15px">Rule enforcement</div><div style="padding:5px 0;border-bottom:1px solid rgba(0,0,0,.08);font-size:15px">Verification logic</div><div style="padding:5px 0;border-bottom:1px solid rgba(0,0,0,.08);font-size:15px">Attempt selection</div></div>
<div class="k slm" style="padding:14px 18px"><b>Small language model · qwen3:14b</b><div style="padding:5px 0;border-bottom:1px solid rgba(0,0,0,.08);font-size:15px">Code interpretation</div><div style="padding:5px 0;border-bottom:1px solid rgba(0,0,0,.08);font-size:15px">Bug diagnosis</div><div style="padding:5px 0;border-bottom:1px solid rgba(0,0,0,.08);font-size:15px">Candidate investigation</div><div style="padding:5px 0;border-bottom:1px solid rgba(0,0,0,.08);font-size:15px">Problem report writing</div><div style="padding:5px 0;border-bottom:1px solid rgba(0,0,0,.08);font-size:15px">Diagnosis review</div><div style="padding:5px 0;border-bottom:1px solid rgba(0,0,0,.08);font-size:15px">Root-cause explanation</div><div style="padding:5px 0;border-bottom:1px solid rgba(0,0,0,.08);font-size:15px">Patch generation and refinement</div><div style="padding:5px 0;border-bottom:1px solid rgba(0,0,0,.08);font-size:15px">Tool choice within constraints</div></div></div>
<div class="note" style="margin-top:6px">Semantic retrieval also uses a local embedding model, <code>nomic-embed-text</code>; it ranks code but generates nothing.</div>
<div class="row" style="gap:28px;margin-top:16px;font-size:15px"><div><b style="font-weight:580">Deterministic computation</b> wherever possible</div><div><b style="font-weight:580">Model reasoning</b> only where necessary</div><div><b style="font-weight:580">Execution evidence</b> to check what the model produces</div></div>
<div class="decl" style="margin-top:14px"><b>Takeaway</b><span>We are not making the small model larger; we are designing a harness that shrinks the tasks it must do on its own.</span></div>

Notes: The fundamental design decision is the separation of responsibilities. Instead of expecting a small model to act like a capable autonomous engineer, we give it specific reasoning tasks and let deterministic code manage the workflow, the evidence, the rules and the verification around it.
---
brief: implementation, results
report: IV-A, V-RQ2

# Localization: fusion and agents both matter

<div class="stats">
<div><b>51.9%</b><span>fused retrieval hit@10<br>(best single signal: 50.6%)</span></div>
<div><b>72.6%</b><span>traced bugs where a fixed function ran</span></div>
<div><b>21.0% → 60.5%</b><span>right function: retrieval top-1 → agents</span></div>
</div>

- **Index:** 93.7% of the gold patch's changed lines fall inside an indexed entity
- **Signals differ widely:** graph walk 8.6%, mentions 32.1%, BM25 34.6%, embeddings 50.6%
- **Harness-driven agents:** five short checkpoints with their own budgets, names snapped to real entities, prompts shrunk before they overflow

84-bug development set; source `results/layer2_eval.json`, `layer3_eval.json`, `trace_eval.json`.

---
brief: design, agentic
report: IV-D

# The enforced fixer

Five tools: `view_code`, `state_cause`, `replace` / `write_function`, `run_check`, `submit`. It may edit **only the located functions**.

| Rule (enforced by the harness, not the prompt) | Final run |
| --- | --- |
| **Cause before edit:** no edit until a root cause is stated | 26 edits refused |
| **Proportionate edits:** rewriting more than half a function needs a justification | 8 edits refused |
| **No unconfirmed submit:** `submit` refused until the self-test confirms | |
| **Best, not last:** when turns run out, keep the highest-ranked attempt | |

Why enforce? Adding the same guidelines to the prompt resolved **0 of 19** bugs vs **2 of 19** for the baseline (`qwen3:4b`).

---
brief: design, contribution, results
report: IV-D, V-RQ3

# Checking the checker

The original self-test confirmed the developers' own fix on only **8 of 41** bugs. Report lines failed for environment reasons or never reached the located code, and counted against any patch.

Repair, using only public information:

- **Environment rule:** exclude a line that fails on the original code for environment reasons
- **Unreached rule:** exclude a line that never executes the located code
- **Four-state verdict:** *fixed* · *partly fixed* · *can't tell* · *not fixed*
- **Drop model-written reproduction tests:** they made the check worse

| On 114 graded patches | v2 | v3 (final) |
| --- | --: | --: |
| Precision of *fixed* | 45% | **75%** |
| Recall of real fixes | 38% | **69%** |
| Wrong hand-ins (41 hard bugs) | 3 | **1** |
| Turns used (41 hard bugs) | 688 | **539** |

---
brief: results, setup
report: V-RQ1

# Results: 49 of 295 resolved, fully local

<div class="stats">
<div><b>49 / 295</b><span>resolved (16.6%)<br>official hidden tests in Docker</span></div>
<div><b>266</b><span>bugs with a non-empty patch (90.2%)</span></div>
<div><b>0</b><span>hosted API calls</span></div>
</div>

| System | Model | Resolved |
| --- | --- | --: |
| Mini-SWE-Agent V2 † | GPT-5-mini (hosted) | 41.00% |
| OpenHands, zero-shot † | Qwen2.5-Coder-14B | 2.7% |
| OpenHands, fine-tuned on SWE-Gym † | Qwen2.5-Coder-14B | 12.7% |
| **ReproAgent** | `qwen3:14b`, no fine-tuning | **16.6%** (16.3% of 300) |

† Published numbers, **not run by us**; context, not a controlled comparison. Strongest projects: django 24/114, sympy 10/77, seaborn 3/4.

---
brief: failures
report: V-RQ1, V-RQ2

# Where it fails

**Writing the change, not finding the code, is the bottleneck** (52-bug `qwen3:4b` loss analysis): the largest group, **21 bugs**, was lost with the right function located but the wrong change written.

**For most bugs, the report cannot judge a fix:**

| Self-test verdict (295-bug run) | Bugs | Resolved |
| --- | --: | --: |
| *fixed* | 23 | 13 (57%) |
| *can't tell* | **210** | 34 |
| *not fixed* | 33 | 2 |
| no patch | 29 | 0 |

seaborn-2848: the same configuration resolved it in one run and not in another. Both patches got *can't tell*, so the outcome depended on the model's first guess.

---
brief: results, success
report: V-RQ4

# Cost of running locally

<div class="stats">
<div><b>175.8 s</b><span>per bug end to end<br>(median 171 s)</span></div>
<div><b>14.6 h</b><span>whole 295-bug run<br>on one RTX 3090 Ti</span></div>
<div><b>≈ $3.65</b><span>estimated if rented<br>at $0.25 / GPU-hour</span></div>
</div>

| Per bug | Wall time | Model calls | Prompt / output tokens |
| --- | --: | --: | --: |
| 3 · Locate (agents) | 48.3 s | 17.7 | 36.4K / 2.7K |
| 4 · Fix | 34.3 s | 10.6 | 51.5K / 1.3K |
| Docker image pull | 66.3 s | – | – |

For context (**not run by us**): GPT-5-mini agent, $0.027–$0.110 per instance in API cost. Our rental cost is an **estimate**, about $0.012 per bug.

---
brief: engineering
report: IV, VI

# Engineering practices and rigor

- **An evaluator per layer:** index coverage, retrieval hit@k, trace coverage, localization hits, resolution, and a loss analysis naming the first layer to lose each bug
- **Leak-free by construction:** snapshots carry no git history, `RootCause` is removed, and only evaluators read the gold patch and hidden tests
- **Official grading:** SWE-Bench test specs, log parsers and Docker images; every instance validated with its gold patch (295 of 300 valid)
- **Reproducible:** every patch, trajectory and grading log is committed; each layer re-runs on its own
- **Tested:** 110 unit tests that run without a model, GPU or Docker
- **Decisions recorded** as ADRs, e.g. ADR 0014: enforce the fixing invariants

---
brief: design, learned
report: I, V-RQ2, V-RQ3

# How the evaluators changed the design

| Step | What the evaluator showed | Change |
| --- | --- | --- |
| Reproduce-first design | lost 15 of 20 held-out bugs at reproduction; resolved 1 | reproduction no longer a precondition |
| `qwen3:4b` pipeline with voting | largest loss: right function, wrong change (21 of 52); the vote picked a correct fix in only 6 of 10 cases | tool-calling fixer, no voting |
| First 14B fixer | 38 of 41 wrong fixes submitted unchecked | enforced rules |
| Enforced fixer | self-test confirmed gold fixes on only 8 of 41 | self-test repair (v3) |

---
brief: failures
report: VI

# Limitations and threats to validity

- **Python only**, SWE-Bench Lite; resolution concentrated in django and sympy
- **One model family** (Qwen3 in Ollama); other open-weight models may respond differently
- **Single run per configuration:** no variance reported; on 41 hard bugs, +1 resolved is within noise
- **4B and 14B runs used different bug sets:** only rows on the same set compare directly
- **Possible memorisation** of public SWE-Bench issues by the pretrained model
- **79% of patched bugs end with *can't tell*:** the biggest open problem

---
brief: demo
report: III

# Live demo

Pick a SWE-Bench Lite bug in the ReproAgent chat and watch every layer stream:

trace → retrieval → explorer / writer / reviewer → fixer tool calls → official grading

`python runs/demo/demo_server.py` (chat UI + results dashboard)

Plan: **sympy-13480** (fixed and confirmed) and **seaborn-2848** (*can't tell*)

---
brief: learned, ai, contribution
report: VII, AI

# Takeaways

- A small local model **can** resolve real issues when the harness runs the steps, gathers evidence by execution, and enforces checks
- **49 / 295** SWE-Bench Lite with `qwen3:14b` on one GPU; agents lift function localization **21.0% → 60.5%**
- Checking the checker mattered most: self-test precision **45% → 75%**
- Next: give the fixer a reliable signal when the report has no runnable line

**AI use:** Claude Code (Claude Opus 5.5) co-authored 124 of 163 commits, each committed by a team member; no other assistant.

Code, runs and logs: github.com/keshavdubeyy/reproagent_autose
