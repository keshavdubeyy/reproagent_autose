"""Live page for Experiment 1 (evaluator repair): old check vs the repaired four-state check on A (gold patches),
B (114 graded patches) and C (17 discrimination patches). Rewrites runs/check_eval/repair.html every 10 s; stops
60 s after the run ends. `--once` writes it once. B and C come live from runs/check_eval/repair.log; A and the
final per-rule summary from results/check_eval.json."""
from __future__ import annotations

import collections
import importlib.util
import json
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RES = ROOT / "results/check_eval.json"
NO_REPRO = "--no-repro" in sys.argv     # the ablation: the same check with the reproduction tests removed
if NO_REPRO:
    PAGE, LOG = ROOT / "runs/check_eval/norepro.html", ROOT / "runs/check_eval/norepro.log"
    GOLD, SUMMARY, C_SUMMARY = [("repair_gold_no_repro", 49)], "repair_no_repro", "repair_no_repro_c"
    N_B, N_C = 114, 17                   # C runs separately (label repair_no_repro_c), after the marker line below
else:
    PAGE, LOG = ROOT / "runs/check_eval/repair.html", ROOT / "runs/check_eval/repair.log"
    GOLD, SUMMARY, C_SUMMARY = [("repair_gold_l4_qwen3_14b_v2", 41), ("repair_gold_false_rejects", 8)], "repair_v1", None
    N_B, N_C = 114, 17
C_MARK = "=== C without repro tests"         # in the no-repro log: only C lines after this were judged without repro tests
_spec = importlib.util.spec_from_file_location("v1mon", ROOT / "runs/eval_qwen3_14b/monitor.py")
v1mon = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(v1mon)
CSS, LOCK, JS, SPIN, NA, esc, fmt, gpu_info = (v1mon.CSS, v1mon.LOCK, v1mon.JS, v1mon.SPIN, v1mon.NA, v1mon.esc,
                                               v1mon.fmt, v1mon.gpu_info)
EXTRA = '''.cmp{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:10px;margin-bottom:16px}
.cmp .tile b{font-size:22px}td small{color:var(--mute)}h3{margin:18px 0 8px;font-size:16px}
.q{color:var(--mute);font-size:14px;margin:0 0 14px;max-width:950px}.up{color:#2e8b57}.down{color:#c0392b}'''
LINE = re.compile(r"^([BC]) (\S+) (.+?): old=(\S+) new=(\S+) official=(\S+)")
RULES = [("none", "Four states only"), ("environment", "+ environment rule"), ("unreached", "+ unreached rule"),
         ("both", "Both rules (the repair)")]


TITLE = "ReproAgent check without repro tests" if NO_REPRO else "ReproAgent check repair"
INTRO = ("Ablation: the same check, old and repaired, with the reproduction tests removed, so only the bug report's own "
         "example lines judge a patch. The gold patch passed only 38% of the kept repro tests, so they may be doing more harm "
         "than good. The project's real hidden tests are the referee. Experiment C (17 patches) runs right after B."
         if NO_REPRO else "Experiment 1: the fixer's own check, repaired with two rules that use public information only. A bug "
         "line no longer counts against a patch when (1) on the original code it fails on an environment problem, or (2) it "
         "never runs the code Layer 3 located. The verdict becomes confirmed / partial / inconclusive / not fixed. The old and "
         "repaired checks judge the same patches; the project's real hidden tests are the referee. The fixer is unchanged.")
COUNTS = "49 gold · 114 graded · 17 discrimination" if NO_REPRO else "49 gold · 114 graded · 17 discrimination"


def load(p: Path):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def alive() -> bool:
    return subprocess.run(["pgrep", "-f", "check_eval.*(repair_gold|rejudge)"], capture_output=True).returncode == 0


def conf(rows, accept):
    n = collections.Counter(("tp" if r["res"] else "fp") if accept(r) else ("fn" if r["res"] else "tn") for r in rows)
    tp, fp, fn, tn = (n[k] for k in ("tp", "fp", "fn", "tn"))
    pr = f"{100 * tp / (tp + fp):.0f}%" if tp + fp else "—"
    rc = f"{100 * tp / (tp + fn):.0f}%" if tp + fn else "—"
    return tp, fp, fn, tn, pr, rc


def mtable(title, rows):
    if not rows:
        return f"<h3>{esc(title)}</h3><p class=q>{SPIN} waiting for the first patch…</p>"
    old = conf(rows, lambda r: r["old"] == "True")
    new = conf(rows, lambda r: r["new"] == "confirmed")
    states = collections.Counter((r["new"], r["res"]) for r in rows)
    body = "".join(f"<tr><td>{n}</td><td class=num>{c[0]}</td><td class=num><b>{c[1]}</b></td><td class=num><b>{c[2]}</b></td>"
                   f"<td class=num>{c[3]}</td><td class=num>{c[4]}</td><td class=num>{c[5]}</td></tr>"
                   for n, c in (("Old check", old), ("Repaired check (both rules)", new)))
    st = " · ".join(f"{v}: {states[(v, True)]} resolved / {states[(v, False)]} not"
                    for v in ("confirmed", "partial", "inconclusive", "not_fixed"))
    return (f"<h3>{esc(title)} <small>· {len(rows)} patches so far</small></h3><div class=tw><table>"
            "<thead><tr><th></th><th>Right accepts</th><th>Wrong accepts</th><th>Wrong rejects</th><th>Right rejects</th>"
            f"<th>Precision</th><th>Recall</th></tr></thead><tbody>{body}</tbody></table></div>"
            f"<p class=q>Repaired verdicts, against the official result: {esc(st)}</p>")


def build() -> tuple[str, bool]:
    lines = LOG.read_text(errors="replace").splitlines() if LOG.exists() else []
    live = alive()
    if NO_REPRO and not live and LOG.exists() and time.time() - LOG.stat().st_mtime < 120 \
            and not any(l.startswith("=== C done") for l in lines):
        live = True     # between the B run and the C run: keep the page refreshing
    ended = any(l.startswith("=== C done" if NO_REPRO else "=== done") for l in lines)
    c_from = next((k for k, l in enumerate(lines) if l.startswith(C_MARK)), None) if NO_REPRO else 0
    res = load(RES)
    rows = {"B": [], "C": []}
    for k, l in enumerate(lines):
        m = LINE.match(l)
        if m and not (m.group(1) == "C" and (c_from is None or k < c_from)):
            rows[m.group(1)].append({"id": m.group(2), "src": m.group(3), "old": m.group(4), "new": m.group(5),
                                     "res": m.group(6) == "True"})
    gold_done_lines = sum(1 for l in lines if re.match(r"^\S+__\S+: confirmed=", l))
    done = gold_done_lines + len(rows["B"]) + len(rows["C"])
    total = sum(n for _, n in GOLD) + N_B + N_C
    stage = ("A: gold patches" if gold_done_lines < 49 else "B: 114 graded patches" if len(rows["B"]) < N_B
             else "C: 17 discrimination patches" if len(rows["C"]) < N_C else "summary")
    try:
        t0 = LOG.stat().st_ctime
    except OSError:
        t0 = None

    # A: gold acceptance per rule set, from the results file (written when each gold run ends)
    a_rows = []
    for label, n in GOLD:
        inst = (res.get("runs", {}).get(label) or {}).get("instances", {})
        if inst:
            a_rows += list(inst.values())
    if a_rows:
        old_a = sum(1 for r in a_rows if r.get("confirmed"))
        cells = "".join(f"<td class=num><b>{sum(1 for r in a_rows if (r.get('verdicts') or {}).get(k) == 'confirmed')}</b>"
                        f"<br><small>inconclusive {sum(1 for r in a_rows if (r.get('verdicts') or {}).get(k) == 'inconclusive')}"
                        f", partial {sum(1 for r in a_rows if (r.get('verdicts') or {}).get(k) == 'partial')}</small></td>"
                        for k, _ in RULES)
        a_html = (f"<h3>A · Gold patch accepted <small>· {len(a_rows)} of 49 bugs</small></h3><div class=tw><table><thead><tr>"
                  "<th>Old check</th>" + "".join(f"<th>{esc(n)}</th>" for _, n in RULES) + "</tr></thead><tbody>"
                  f"<tr><td class=num><b>{old_a}</b></td>{cells}</tr></tbody></table></div>"
                  "<p class=q>More gold accepts is only good if B and C below show no new wrong accepts.</p>")
    else:
        a_html = f"<h3>A · Gold patch accepted</h3><p class=q>{SPIN if live else ''} {gold_done_lines} of 49 bugs checked…</p>"

    # changed verdicts in B: where the repair decides differently from the old check
    changed = [r for r in rows["B"] if (r["old"] == "True") != (r["new"] == "confirmed")]
    resolved, unresolved = '<span class="pill ok">resolved</span>', '<span class="pill bad">not resolved</span>'
    better, worse = "<b class=up>better</b>", "<b class=down>worse</b>"
    ch_rows = "".join(
        f"<tr><td class=id>{esc(r['id'])}</td><td><small>{esc(r['src'].strip('[]'))}</small></td>"
        f"<td class=c>{'fixed' if r['old'] == 'True' else 'not fixed'}</td><td class=c>{esc(r['new'])}</td>"
        f"<td class=c>{resolved if r['res'] else unresolved}</td>"
        f"<td class=c>{better if (r['new'] == 'confirmed') == r['res'] else worse}</td></tr>"
        for r in changed) if changed else f"<tr><td colspan=6>{NA} none yet</td></tr>"

    # final per-rule summary (when the run has written it)
    summ = ((res.get("repair") or {}).get(SUMMARY) or {}).get("summary")
    if summ and C_SUMMARY:   # C, re-judged separately without repro tests
        c_only = (((res.get("repair") or {}).get(C_SUMMARY) or {}).get("summary") or {}).get("experiment_c")
        summ = dict(summ, experiment_c=c_only) if c_only else dict(summ, experiment_c={})
    s_html = ""
    if summ:
        def pct(v):
            return "—" if v is None else f"{100 * v:.0f}%"

        def srow(name, m):
            return (f"<tr><td>{esc(name)}</td><td class=num>{m['tp']}</td><td class=num><b>{m['fp']}</b></td>"
                    f"<td class=num><b>{m['fn']}</b></td><td class=num>{m['tn']}</td>"
                    f"<td class=num>{pct(m['precision'])}</td><td class=num>{pct(m['recall'])}</td></tr>")
        for exp, title in (("experiment_b", "B · 114 graded patches"), ("experiment_c", "C · 17 discrimination patches")):
            e = summ.get(exp) or {}
            if not e:
                continue
            body = srow("Old check (re-run)", e["old_rerun"]) + "".join(srow(n, e[f"new_{k}"]) for k, n in RULES)
            s_html += (f"<h3>Final · {esc(title)}, rule by rule</h3><div class=tw><table><thead><tr><th></th><th>Right accepts</th>"
                       "<th>Wrong accepts</th><th>Wrong rejects</th><th>Right rejects</th><th>Precision</th><th>Recall</th>"
                       f"</tr></thead><tbody>{body}</tbody></table></div>")
        base = ((res.get("repair") or {}).get("repair_v1") or {}).get("summary") or {}
        if NO_REPRO and base.get("experiment_b") and (summ.get("experiment_b") or {}).get("new_both"):
            w, wo = base["experiment_b"]["new_both"], summ["experiment_b"]["new_both"]
            ow, owo = base["experiment_b"]["old_rerun"], summ["experiment_b"]["old_rerun"]
            body = (srow("Old check, WITH repro tests", ow) + srow("Old check, WITHOUT repro tests", owo)
                    + srow("Repaired check, WITH repro tests", w) + srow("Repaired check, WITHOUT repro tests", wo))
            s_html = (f"<h3>The answer: is the check better without the repro tests? (B · 114 graded patches)</h3><div class=tw><table>"
                      "<thead><tr><th></th><th>Right accepts</th><th>Wrong accepts</th><th>Wrong rejects</th><th>Right rejects</th>"
                      f"<th>Precision</th><th>Recall</th></tr></thead><tbody>{body}</tbody></table></div>") + s_html
        b = summ.get("experiment_b") or {}
        if b:
            s_html += (f"<p class=q>The old check, re-run, reproduces the verdict each run recorded on "
                       f"{b.get('rerun_reproduces_recorded')} of {b.get('patches')} patches.</p>")

    status = (f"{SPIN} {esc(stage)}" if live else '<span class="check">✓</span> finished' if ended else "stopped")
    left = None
    if t0 and done and live:
        left = (time.time() - t0) / done * (total - done)
    gpu, models = gpu_info()
    keep = live
    page = f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{TITLE}</title>{'<noscript><meta http-equiv="refresh" content="10"></noscript>' if keep else ''}<style>{CSS}{EXTRA}</style></head>
<body data-live="{1 if keep else 0}" data-active="p-r">{LOCK}<div class="wrap">
<h1>{TITLE} <button class="relock" id="relock" type="button">Show IN USE note</button></h1>
<p class="sub" id="upd">Updated {time.strftime("%H:%M:%S")}{' · <span id="cd">refreshing every 10 s</span>' if keep else ' · no more refreshing'}</p>
<p class="q">{INTRO}</p><p class="q" style="display:none">Experiment 1: the fixer's own check, repaired with two rules that use public information only. A bug line
no longer counts against a patch when (1) on the original code it fails on an environment problem, or (2) it never runs
the code Layer 3 located. The verdict becomes confirmed / partial / inconclusive / not fixed. The old and repaired
checks judge the same patches; the project's real hidden tests are the referee. The fixer itself is unchanged.</p>
<div class="top">
 <div class="tile"><span class="l">Status</span><b>{status}</b></div>
 <div class="tile"><span class="l">Checked</span><b>{done} of {total}</b><span class="l">{COUNTS}</span></div>
 <div class="tile"><span class="l">Estimated time left</span><b>{"—" if left is None else "about " + fmt(left)}</b></div>
 <div class="tile"><span class="l">Graphics card</span><b style="font-size:14px">{esc(gpu)}</b><span class="l">{esc(models)}</span></div>
</div>
<div class="overall"><div class="bar"><i style="width:{100 * done / total:.1f}%"></i></div></div>
<section class="panel" id="p-r">{a_html}
{mtable("B · 114 graded patches, live", rows["B"])}
<h3>B · Where the repaired check decides differently</h3>
<p class=q>"Better" means the repaired verdict now matches the official result; "worse" means it no longer does.</p>
<div class=tw><table><thead><tr><th>Bug</th><th>Run</th><th>Old check</th><th>Repaired</th><th>Official</th><th>Change</th></tr></thead>
<tbody>{ch_rows}</tbody></table></div>
{mtable("C · 17 discrimination patches, live", rows["C"])}
{s_html}</section>
<div class="card"><h2>Latest log lines</h2><pre>{esc(chr(10).join(lines[-25:]))}</pre></div>
</div><script>{JS}</script>
<script>(function(){{var el=document.getElementById('cd');if(!el)return;var n=10;
setInterval(function(){{n=Math.max(0,n-1);el.textContent='next refresh in '+n+' s';
if(n===0)setTimeout(function(){{location.reload();}},1500);}},1000);}})();</script></body></html>'''
    return page, not live


def main() -> int:
    once = "--once" in sys.argv
    stop_at = None
    while True:
        page, over = build()
        tmp = PAGE.with_suffix(".tmp")
        tmp.write_text(page, encoding="utf-8")
        tmp.replace(PAGE)
        if once:
            return 0
        if over:
            stop_at = stop_at or time.time() + 60
            if time.time() >= stop_at:
                return 0
        else:
            stop_at = None
        time.sleep(10)


if __name__ == "__main__":
    sys.exit(main())
