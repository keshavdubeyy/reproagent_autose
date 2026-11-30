"""Live page for the v3 run (the v2 fixer with the repaired four-state check, no reproduction tests), bug by bug
against v2. Rewrites runs/eval_qwen3_14b_v3/index.html every 10 s; stops 60 s after the run ends. `--once` writes it
once. Progress from run.log; the fixer from out/<id>/patch_report.json; official results from results/layer4_eval.json."""
from __future__ import annotations

import importlib.util
import json
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "runs/eval_qwen3_14b_v3"
OUT = RUN / "out"
sys.path.insert(0, str(ROOT))
from autose.patch.trajectory import counts  # noqa: E402

_spec = importlib.util.spec_from_file_location("v1mon", ROOT / "runs/eval_qwen3_14b/monitor.py")
v1mon = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(v1mon)
CSS, LOCK, JS, SPIN, NA, esc, fmt, gpu_info = (v1mon.CSS, v1mon.LOCK, v1mon.JS, v1mon.SPIN, v1mon.NA, v1mon.esc,
                                               v1mon.fmt, v1mon.gpu_info)
EXTRA = '''.cmp{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:10px;margin-bottom:16px}
.cmp .tile b{font-size:24px}td small{color:var(--mute)}.q{color:var(--mute);font-size:14px;margin:0 0 14px;max-width:950px}
.up{color:#2e8b57;font-weight:600}.down{color:#c0392b;font-weight:600}'''
VERDICT = {"confirmed": '<span class="pill ok">fixed</span>', "partial": '<span class="pill">partly fixed</span>',
           "inconclusive": '<span class="pill">can\'t tell</span>', "not_fixed": '<span class="pill bad">not fixed</span>'}
STOP = {"budget": "ran out of turns", "fixed_at_check": "fix confirmed", "submitted": "handed in",
        "no_tool_calls": "stopped using tools"}
GUESS = 120


def load(p: Path):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def alive() -> bool:
    return subprocess.run(["pgrep", "-f", "eval_qwen3_14b_v3/[r]un.sh"], capture_output=True).returncode == 0


def build() -> tuple[str, bool]:
    ids = (RUN / "ids.txt").read_text().split()
    try:
        lines = (RUN / "run.log").read_text(errors="replace").splitlines()
    except OSError:
        lines = []
    live = alive()
    ended = any(l.startswith("=== done") for l in lines)
    steps = [(m.group(1), m.group(2), time.mktime(time.strptime(m.group(3), "%Y-%m-%d %H:%M:%S")))
             for l in lines for m in [re.match(r"=== (patch|eval) / (\S+)\s+\((.+)\)", l)] if m]
    runs = load(ROOT / "results/layer4_eval.json").get("runs", {})
    v3 = runs.get("l4_qwen3_14b_v3", {}).get("instances", {})
    v2 = runs.get("l4_qwen3_14b_v2", {}).get("instances", {})
    current = (steps[-1][0], steps[-1][1]) if steps and live else None
    done = [i for i in ids if i in v3]
    t0 = steps[0][2] if steps else None
    per = (time.time() - t0) / len(done) if t0 and done else GUESS
    left = (len(ids) - len(done)) * per

    rows = []
    fixed3 = sum(1 for i in done if v3[i].get("resolved"))
    fixed2 = sum(1 for i in done if (v2.get(i) or {}).get("resolved"))
    wrong_handins = 0
    for i in ids:
        rep = load(OUT / i / "patch_report.json")
        c = counts(rep) if rep else None
        cells = [f'<td class="id">{esc(i)}</td>']
        if current and current[1] == i:
            cells.append(f'<td><span class="st">{SPIN} {"fixing" if current[0] == "patch" else "official grading"}</span></td>')
        elif i in v3:
            cells.append('<td><span class="check">✓</span> done</td>')
        else:
            cells.append(f"<td>{NA}</td>")
        if rep and c and c["turns"]:
            v = rep.get("verdict")
            cells += [f'<td class="c">{VERDICT.get(v, NA)}</td>', f'<td class="num">{c["turns"]}</td>',
                      f'<td>{esc(STOP.get(c["stop"], c["stop"]))}</td>', f'<td class="num">{c["checks"]}</td>',
                      f'<td class="num">{c["edits_applied"]} <small>/ {c["edits_failed"]} failed</small></td>']
        else:
            cells += [f"<td>{NA}</td>"] * 5
        g3, g2 = v3.get(i), v2.get(i)
        pill = lambda g: (NA if g is None else '<span class="pill ok">fixed</span>' if g.get("resolved")
                          else '<span class="pill bad">not fixed</span>' if not g.get("empty") else '<span class="pill bad">no patch</span>')
        cells += [f'<td class="c">{pill(g3)}</td>', f'<td class="c">{pill(g2)}</td>']
        if g3 is not None and g2 is not None:
            a, b = bool(g3.get("resolved")), bool(g2.get("resolved"))
            cells.append(f'<td class="c">{"<span class=up>newly fixed</span>" if a and not b else "<span class=down>lost</span>" if b and not a else "same"}</td>')
        else:
            cells.append(f"<td>{NA}</td>")
        if rep and rep.get("verdict") == "confirmed" and g3 is not None and not g3.get("resolved"):
            wrong_handins += 1
        rows.append("<tr>" + "".join(cells) + "</tr>")
    head = ["Bug", "Now", "Fixer's own verdict", "Turns", "Ended because", "Checks", "Edits applied",
            "Official: this run", "Official: v2", "Change"]
    th = "".join(f"<th>{h}</th>" for h in head)
    status = (f"{SPIN} {'fixing' if current[0] == 'patch' else 'official grading'} · {esc(current[1])}" if current
              else '<span class="check">✓</span> finished' if ended else "starting" if live else "stopped")
    gpu, models = gpu_info()
    keep = live
    page = f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>ReproAgent fixer v3</title>{'<noscript><meta http-equiv="refresh" content="10"></noscript>' if keep else ''}<style>{CSS}{EXTRA}</style></head>
<body data-live="{1 if keep else 0}" data-active="p-v3">{LOCK}<div class="wrap">
<h1>ReproAgent fixer v3 <button class="relock" id="relock" type="button">Show IN USE note</button></h1>
<p class="sub" id="upd">Updated {time.strftime("%H:%M:%S")}{' · <span id="cd">refreshing every 10 s</span>' if keep else ' · run finished, no more refreshing'}</p>
<p class="q">Step 1 of the improvement plan. The same fixer, model (qwen3:14b), 18 turns and 41 bugs as v2, with one change: it
now checks its work with the repaired self-test (no model-written test cases; lines that can't judge a fix don't count),
and hears <b>fixed / partly fixed / can't tell / not fixed</b> instead of yes/no. Each patch is then graded by the
project's real hidden tests. The question: are more bugs officially fixed than in v2?</p>
<div class="top">
 <div class="tile"><span class="l">Status</span><b>{status}</b></div>
 <div class="tile"><span class="l">Bugs done</span><b>{len(done)} of {len(ids)}</b></div>
 <div class="tile"><span class="l">Estimated time left</span><b>{"—" if ended else "about " + fmt(left)}</b></div>
 <div class="tile"><span class="l">Graphics card</span><b style="font-size:14px">{esc(gpu)}</b><span class="l">{esc(models)}</span></div>
</div>
<div class="overall"><div class="bar"><i style="width:{100 * len(done) / len(ids):.1f}%"></i></div></div>
<div class="cmp">
 <div class="tile"><span class="l">Officially fixed, this run</span><b>{fixed3}</b><span class="l">of {len(done)} graded so far</span></div>
 <div class="tile"><span class="l">Officially fixed by v2, same bugs</span><b>{fixed2}</b><span class="l">v2 fixed 1 of all 41</span></div>
 <div class="tile"><span class="l">Wrong hand-ins</span><b>{wrong_handins}</b><span class="l">fixer's check said fixed, official tests say no</span></div>
</div>
<section class="panel" id="p-v3"><div class="tw"><table style="min-width:1200px"><thead><tr>{th}</tr></thead><tbody>{"".join(rows)}</tbody></table></div></section>
<div class="card"><h2>Latest log lines</h2><pre>{esc(chr(10).join(lines[-30:]))}</pre></div>
</div><script>{JS}</script>
<script>(function(){{var el=document.getElementById('cd');if(!el)return;var n=10;
setInterval(function(){{n=Math.max(0,n-1);el.textContent='next refresh in '+n+' s';
if(n===0)setTimeout(function(){{location.reload();}},1500);}},1000);}})();</script></body></html>'''
    return page, ended or (bool(steps) and not live)


def main() -> int:
    once = "--once" in sys.argv
    stop_at = None
    while True:
        page, over = build()
        tmp = RUN / "index.html.tmp"
        tmp.write_text(page, encoding="utf-8")
        tmp.replace(RUN / "index.html")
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
