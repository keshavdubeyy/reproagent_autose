"""Progress page for the trajectory re-run of l4_qwen3_14b_v2 (41 bugs, patch stage only, with per-turn logging).
Rewrites runs/trajectory_v2/index.html every 10 s; stops 60 s after the run ends. `--once` writes it once.
Progress comes from run.log ("=== patch / <id>  (<time>)" lines) and out/<id>/patch_report.json; style, IN USE
note and page script are the earlier runs' (runs/eval_qwen3_14b/monitor.py)."""
from __future__ import annotations

import importlib.util
import json
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "runs/trajectory_v2"
OUT = RUN / "out"
V2 = ROOT / "runs/eval_qwen3_14b_v2/out"
sys.path.insert(0, str(ROOT))
from autose.patch.trajectory import counts  # noqa: E402

_spec = importlib.util.spec_from_file_location("v1mon", ROOT / "runs/eval_qwen3_14b/monitor.py")
v1mon = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(v1mon)
CSS, LOCK, JS, SPIN, NA, esc, fmt, gpu_info = (v1mon.CSS, v1mon.LOCK, v1mon.JS, v1mon.SPIN, v1mon.NA, v1mon.esc,
                                               v1mon.fmt, v1mon.gpu_info)
GUESS = 60   # seconds per bug until the first one is done (v2 averaged 58 s in the patch stage)
BUCKETS = [("understanding", "Reading & explaining", "reading code and stating the root cause"),
           ("implementation", "Editing", "edits, whether they applied or not"),
           ("feedback", "Testing", "checks of the current code"),
           ("control", "Other", "hand-ins and turns with no tool call")]
EXTRA = '''.cmp{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:10px;margin-bottom:16px}
.cmp .tile b{font-size:22px}td small{color:var(--mute)}
.bar4{display:flex;height:10px;border-radius:5px;overflow:hidden;min-width:120px;background:var(--line)}
.bar4 i{display:block;height:100%}.b0{background:#6b8fd6}.b1{background:#d69a4b}.b2{background:#4fa67a}.b3{background:#9a9a9a}
.legend{display:flex;flex-wrap:wrap;gap:14px;margin:0 0 12px;font-size:13px;color:var(--mute)}
.legend span::before{content:"";display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:6px;vertical-align:-1px}
.legend .k0::before{background:#6b8fd6}.legend .k1::before{background:#d69a4b}.legend .k2::before{background:#4fa67a}.legend .k3::before{background:#9a9a9a}'''
STOP = {"budget": "ran out of turns", "fixed_at_check": "fix confirmed", "submitted": "handed in",
        "no_tool_calls": "stopped using tools"}


def load(p: Path):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def alive() -> bool:
    return subprocess.run(["pgrep", "-f", "trajectory_v2/[r]un.sh"], capture_output=True).returncode == 0


def log_lines() -> list[str]:
    try:
        return (RUN / "run.log").read_text(errors="replace").splitlines()
    except OSError:
        return []


def starts(lines: list[str]) -> list[tuple[str, float]]:
    out = []
    for l in lines:
        m = re.match(r"=== patch / (\S+)\s+\((.+)\)", l)
        if m:
            out.append((m.group(1), time.mktime(time.strptime(m.group(2), "%Y-%m-%d %H:%M:%S"))))
    return out


def stacked(b: dict) -> str:
    n = sum(b.values()) or 1
    return ('<div class="bar4" title="' + esc(", ".join(f"{name}: {b.get(k, 0)} turns" for k, name, _ in BUCKETS)) + '">'
            + "".join(f'<i class="b{j}" style="width:{100 * b.get(k, 0) / n:.1f}%"></i>' for j, (k, _, _) in enumerate(BUCKETS))
            + "</div>")


def build() -> tuple[str, bool]:
    ids = (RUN / "ids.txt").read_text().split()
    l3 = {r["instance_id"]: r for r in load(ROOT / "results/layer3_eval.json").get("instances", [])}
    located = [i for i in ids if ((l3.get(i, {}).get("strict") or {}).get("agent") or {}).get("entity_hit")]
    lines = log_lines()
    st = starts(lines)
    live = alive()
    ended = any(l.startswith("=== done") for l in lines)
    reports = {i: load(OUT / i / "patch_report.json") for i in ids}
    done = [i for i in ids if reports[i]]
    current = st[-1][0] if st and live and not reports.get(st[-1][0]) else None
    t0 = st[0][1] if st else None
    secs = [reports[i].get("seconds", 0) for i in done]
    avg = sum(secs) / len(secs) if secs else GUESS
    left = (len(ids) - len(done)) * avg
    now = time.time()
    elapsed = (now - t0) if t0 else None
    stats = {i: counts(reports[i]) for i in done}
    v2 = {i: load(V2 / i / "patch_report.json") for i in ids}

    def row(i):
        rep, c = reports[i], stats.get(i)
        cells = [f'<td class="id">{esc(i)}{" <small>(located)</small>" if i in located else ""}</td>']
        if current == i:
            cells.append(f'<td><span class="st">{SPIN} fixing</span></td>')
        elif rep:
            cells.append('<td><span class="check">✓</span> done</td>')
        else:
            cells.append(f"<td>{NA}</td>")
        if not rep:
            return "<tr>" + "".join(cells) + f"<td>{NA}</td>" * 10 + "</tr>"
        if not c["turns"]:   # no trajectory: the logging did not run (not tool mode, or an error)
            err = rep.get("error") or rep.get("status")
            return "<tr>" + "".join(cells) + f'<td colspan="10" class="n">no trajectory ({esc(err)})</td></tr>'
        b = c["buckets"]
        same = rep.get("diff", "") == v2[i].get("diff", "") if v2[i] else None
        cells += [f'<td class="num">{c["turns"]}</td>', f'<td>{esc(STOP.get(c["stop"], c["stop"]))}</td>',
                  f"<td>{stacked(b)}</td>",
                  "".join(f'<td class="num">{b.get(k, 0):g}</td>' for k, _, _ in BUCKETS),
                  f'<td class="num">{c["checks"]}</td>',
                  f'<td class="num">{c["edits_applied"]} <small>/ {c["edits_failed"]} failed</small></td>',
                  f'<td class="num">{NA if c["first_edit_turn"] is None else c["first_edit_turn"]}</td>',
                  '<td class="c">' + ('<span class="pill ok">Yes</span>' if rep.get("confirmed") else
                                      '<span class="pill bad">No</span>') + "</td>",
                  f'<td class="c">{NA if same is None else "Yes" if same else "<span class=m>No</span>"}</td>']
        return "<tr>" + "".join(cells) + "</tr>"

    head = ["Bug", "Now", "Turns", "Ended because", "Where the turns went"] + [n for _, n, _ in BUCKETS] + \
           ["Checks", "Edits applied", "First edit at turn", "Own tests pass", "Same patch as v2"]
    tips = ["(located) = Layer 3 named the right function", "", "model turns used, of 18", "", "share of the turns, by kind"] + \
           [t for _, _, t in BUCKETS] + ["times the code was tested", "edits that changed the code / edits that did not",
                                        "turn numbers start at 0", "its own bug tests all pass (not the hidden ones)",
                                        "the same final patch as the v2 run (the model is set to repeat itself)"]
    th = "".join(f'<th title="{esc(t)}">{h}</th>' for h, t in zip(head, tips))

    def tab_table(sel):
        return (f'<div class="tw"><table style="min-width:1400px"><thead><tr>{th}</tr></thead><tbody>'
                + "".join(row(i) for i in sel) + "</tbody></table></div>")

    zero = [i for i in done if stats[i]["turns"] and stats[i]["checks"] == 0]
    tabs = [("p-all", "All 41", ids), ("p-loc", "Located by Layer 3", located),
            ("p-zero", "No checks at all", zero)]
    tab_btns = "".join(f'<button class="tab" type="button" data-p="{k}">{esc(n)} <small>{sum(i in done for i in sel)}/{len(sel)}</small></button>'
                       for k, n, sel in tabs)
    panels = "".join(f'<section class="panel" id="{k}">{tab_table(sel)}</section>' for k, _, sel in tabs)
    total = {k: sum(stats[i]["buckets"].get(k, 0) for i in done) for k, _, _ in BUCKETS}
    all_turns = sum(total.values()) or 1
    share_tiles = "".join(f'<div class="tile"><span class="l">{esc(n)} <small>({esc(t)})</small></span>'
                          f'<b>{100 * total[k] / all_turns:.0f}%</b><span class="l">{total[k]:g} turns</span></div>'
                          for k, n, t in BUCKETS)
    same = [i for i in done if v2[i] and reports[i].get("diff", "") == v2[i].get("diff", "")]
    legend = "".join(f'<span class="k{j}">{esc(n)}</span>' for j, (_, n, _) in enumerate(BUCKETS))
    gpu, models = gpu_info()
    status = (f"{SPIN} fixing · {esc(current)}" if current else '<span class="check">✓</span> finished' if ended
              else "starting" if live else "stopped")
    pct = 100 * len(done) / len(ids)
    tail = "\n".join(lines[-40:])
    keep = live or not ended
    page = f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>ReproAgent fixer trajectories</title>{'<noscript><meta http-equiv="refresh" content="10"></noscript>' if keep else ''}<style>{CSS}{EXTRA}</style></head>
<body data-live="{1 if keep else 0}" data-active="p-all">{LOCK}<div class="wrap">
<h1>ReproAgent fixer trajectories <button class="relock" id="relock" type="button">Show IN USE note</button></h1>
<p class="sub" id="upd">Updated {time.strftime("%H:%M:%S")}{' · <span id="cd">refreshing every 10 s</span>' if keep else ' · run finished, no more refreshing'}</p>
<p class="sub">The fixing step of the v2 run, done again on the same 41 bugs with the same model (qwen3:14b), rules and
bug tests, this time recording every one of its 18 turns: what it did and what came of it. Nothing is graded
here; the v2 results are kept as they were.</p>
<div class="top">
 <div class="tile"><span class="l">Status</span><b>{status}</b></div>
 <div class="tile"><span class="l">Bugs done</span><b>{len(done)} of {len(ids)}</b></div>
 <div class="tile"><span class="l">Time so far</span><b>{fmt(elapsed)}</b></div>
 <div class="tile"><span class="l">Estimated time left</span><b>{"—" if ended else "about " + fmt(left)}</b></div>
 <div class="tile"><span class="l">Graphics card</span><b style="font-size:14px">{esc(gpu)}</b><span class="l">{esc(models)}</span></div>
</div>
<div class="overall"><div class="bar"><i style="width:{pct:.1f}%"></i></div>
<div class="meta"><span>Average per bug <b>{fmt(avg)}</b>{"" if secs else " (guess until the first bug is done)"}</span>
<span>Started <b>{time.strftime("%H:%M", time.localtime(t0)) if t0 else "—"}</b></span>
<span>Expected finish <b>{"—" if ended or not t0 else time.strftime("%H:%M", time.localtime(now + left))}</b></span></div></div>
<h2>Where the turns went, over the {len(done)} bug(s) done</h2>
<div class="cmp">{share_tiles}
 <div class="tile"><span class="l">Bugs with no check at all</span><b>{len(zero)}</b><span class="l">of {len(done)} done</span></div>
 <div class="tile"><span class="l">Same final patch as v2</span><b>{len(same)} of {len(done)}</b><span class="l">only these trajectories show what v2 did</span></div>
</div>
<div class="legend">{legend}</div>
<div class="tabs" role="tablist">{tab_btns}</div>
{panels}
<div class="card"><h2>Latest log lines</h2><pre>{esc(tail)}</pre></div>
</div><script>{JS}</script>
<script>(function(){{var el=document.getElementById('cd');if(!el)return;var n=10;
setInterval(function(){{n=Math.max(0,n-1);el.textContent='next refresh in '+n+' s';
if(n===0)setTimeout(function(){{location.reload();}},1500);}},1000);}})();</script></body></html>'''
    return page, ended or (bool(st) and not live)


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
