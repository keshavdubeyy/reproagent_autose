"""Progress page for the ADR 0014 experiment (41 wrong-fix bugs, label l4_qwen3_14b_v2).
Rewrites runs/eval_qwen3_14b_v2/index.html every 10 s; stops 60 s after the run ends. `--once` writes it once.
Style, IN USE note and page script are the earlier run's (runs/eval_qwen3_14b/monitor.py)."""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "runs/eval_qwen3_14b_v2"
OUT = RUN / "out"
_spec = importlib.util.spec_from_file_location("v1mon", ROOT / "runs/eval_qwen3_14b/monitor.py")
v1mon = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(v1mon)
CSS, LOCK, JS, SPIN, NA, esc, fmt, gpu_info = (v1mon.CSS, v1mon.LOCK, v1mon.JS, v1mon.SPIN, v1mon.NA, v1mon.esc,
                                               v1mon.fmt, v1mon.gpu_info)

STEPS = [("repro", "Bug tests", "Write a few small tests that show the bug, and keep only the ones that really "
          "fail because of it and touch the code where the bug is."),
         ("patch", "Fix (new rules)", "Change the code. It must first say what is wrong and why, keep the change "
          "small, and may only hand in a fix once its own bug tests pass."),
         ("eval", "Official grading", "Run the project's real, hidden tests in a clean copy to see whether the bug "
          "is truly fixed and nothing else broke.")]
GUESS = {"repro": 60, "patch": 240, "eval": 90}
EXTRA = '''.cmp{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:10px;margin-bottom:16px}
.cmp .tile b{font-size:22px}.steps{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:10px;margin:0 0 16px}
.steps .tile p{margin:4px 0 0;color:var(--mute);font-size:13px}td small{color:var(--mute)}'''


def load(p: Path):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def events() -> list[dict]:
    try:
        return [json.loads(l) for l in (RUN / "status.jsonl").read_text().splitlines() if l.strip()]
    except (OSError, ValueError):
        return []


def alive() -> bool:
    return subprocess.run(["pgrep", "-f", "eval_qwen3_14b_v2/[r]un.sh"], capture_output=True).returncode == 0


def tail(n=60) -> str:
    try:
        lines = (RUN / "run.log").read_text(errors="replace").splitlines()
    except OSError:
        return ""
    return "\n".join(lines[-n:])


def frac(s, good_if_all=True):
    try:
        a, b = (int(x) for x in str(s).split("/"))
    except ValueError:
        return NA
    cls = "y" if (a == b) == good_if_all and b else "n" if b else "na"
    return f'<span class="{cls}">{a} of {b}</span>'


def build() -> tuple[str, bool]:
    ids = (RUN / "ids.txt").read_text().split()
    runs = load(ROOT / "results/layer4_eval.json").get("runs", {})
    v1 = runs.get("l4_qwen3_14b", {}).get("instances", {})
    v2 = runs.get("l4_qwen3_14b_v2", {}).get("instances", {})
    v1_verified = {i: bool(load(ROOT / "workspaces" / i / "patch_report.json").get("verified")) for i in ids}
    ev = events()
    live = alive()
    t0 = next((e["t"] for e in ev if e["stage"] == "run" and e["event"] == "start"), None)
    ended = any(e["stage"] == "run" and e["event"] == "end" for e in ev)
    open_step, took = {}, {}
    for e in ev:
        b = e.get("bug")
        if not b:
            continue
        if e["event"] == "start":
            open_step[b] = (e["stage"], e["t"])
        elif e["event"] == "end" and b in open_step:
            st, ts = open_step.pop(b)
            took[(b, st)] = (e["t"] - ts, e["rc"])
    now = time.time()
    current = next(((b, s) for b, (s, _) in open_step.items()), None) if live else None
    done = [i for i in ids if (i, "eval") in took]
    per_bug = [sum(took.get((i, s), (0, 0))[0] for s, *_ in STEPS) for i in done]
    avg = sum(per_bug) / len(per_bug) if per_bug else sum(GUESS.values())
    left = (len(ids) - len(done)) * avg
    elapsed = (now if live or not ev else ev[-1]["t"]) - t0 if t0 else None

    def row(i):
        rep, rp = load(OUT / i / "patch_report.json"), load(OUT / i / "repro.json")
        en = rep.get("enforcement", {})
        g1, g2 = v1.get(i, {}), v2.get(i)
        cells = [f'<td class="id">{esc(i)}</td>']
        if current and current[0] == i:
            step = next(n for k, n, _ in STEPS if k == current[1])
            cells.append(f'<td><span class="st">{SPIN} {esc(step)}</span></td>')
        elif g2 is not None:
            cells.append('<td><span class="check">✓</span> done</td>')
        else:
            cells.append(f'<td>{NA}</td>')
        cells.append(f'<td class="c">{frac(g1.get("f2p"))}</td>')
        if rp:
            rej = rp.get("rejected_by_reason", {})
            tip = ", ".join(f"{k}: {v}" for k, v in rej.items()) or "none rejected"
            cells.append(f'<td class="c" title="{esc(tip)}">{len(rp.get("kept", []))} kept'
                         f' <small>/ {sum(rej.values())} thrown out</small></td>')
        else:
            cells.append(f'<td class="c">{SPIN if current == (i, "repro") else NA}</td>')
        if rep:
            causes = en.get("causes", [])
            cause = causes[-1]["cause"] if causes else ""
            cells.append(f'<td title="{esc(cause)}">{"Yes" if causes else "<span class=n>No</span>"}'
                         f'{f" <small>({len(causes)})</small>" if len(causes) > 1 else ""}</td>')
            cells.append(f'<td class="num">{len(rep.get("attempts", []))}</td>')
            cells.append(f'<td class="num">{en.get("submits_refused", 0)}</td>')
            cells.append(f'<td class="num">{en.get("large_edits_refused", 0)}</td>')
            cells.append('<td class="c">' + ('<span class="pill ok">Yes</span>' if rep.get("confirmed")
                         else '<span class="pill bad">No</span>') + '</td>')
            cells.append(f'<td class="c">{"<span class=m>Yes</span>" if en.get("budget_exhausted") else "No"}'
                         f' <small>{en.get("turns_used", "?")} of 18</small></td>')
        else:
            cells += [f'<td class="c">{SPIN if current == (i, "patch") else NA}</td>'] + [f"<td>{NA}</td>"] * 5
        if g2 is not None:
            res = '<span class="pill ok">Fixed</span>' if g2.get("resolved") else '<span class="pill bad">Not fixed</span>'
            cells += [f'<td class="c">{res}</td>', f'<td class="c">{frac(g2.get("f2p"))}</td>',
                      f'<td class="c">{frac(g2.get("p2p"))}</td>']
        else:
            cells += [f'<td class="c">{SPIN if current == (i, "eval") else NA}</td>', f"<td>{NA}</td>", f"<td>{NA}</td>"]
        t = sum(took.get((i, s), (0, 0))[0] for s, *_ in STEPS)
        cells.append(f'<td class="num">{fmt(t) if t else NA}</td>')
        return "<tr>" + "".join(cells) + "</tr>"

    head = ["Bug", "Now", "Before: bug tests passed", "Bug tests", "Said what is wrong", "Tries",
            "Hand-ins refused", "Big rewrites refused", "Own tests pass", "Ran out of turns",
            "Official result", "Bug tests passed", "Other tests still pass", "Time"]
    tips = ["", "", "official bug tests passed by the earlier fix", "tests written to show the bug, kept / thrown out",
            "stated the root cause before editing", "checked versions", "tried to hand in an unconfirmed fix",
            "rewrote most of a function without saying why", "its own bug tests all pass (not the hidden ones)",
            "used all 18 turns", "", "official hidden bug tests", "official tests that passed before", ""]
    th = "".join(f'<th title="{esc(t)}">{h}</th>' for h, t in zip(head, tips))

    def tab_table(sel):
        return (f'<div class="tw"><table style="min-width:1500px"><thead><tr>{th}</tr></thead><tbody>'
                + "".join(row(i) for i in sel) + "</tbody></table></div>")

    unconf = [i for i in ids if not v1_verified[i]]
    conf = [i for i in ids if v1_verified[i]]
    ok = lambda sel: [i for i in sel if (v2.get(i) or {}).get("resolved")]
    both = [i for i in unconf if (v2.get(i) or {}).get("resolved") and load(OUT / i / "patch_report.json").get("confirmed")]
    graded_u = sum(i in v2 for i in unconf)
    gpu, models = gpu_info()
    status = (f"{SPIN} {esc(next(n for k, n, _ in STEPS if k == current[1]))} · {esc(current[0])}" if current
              else '<span class="check">✓</span> finished' if ended else "starting" if live else "stopped")
    tabs = [("p-un", "Previously unconfirmed", unconf), ("p-co", "Previously confirmed", conf), ("p-all", "All 41", ids)]
    tab_btns = "".join(f'<button class="tab" type="button" data-p="{k}">{esc(n)} <small>{sum(i in v2 for i in sel)}/{len(sel)}</small></button>'
                       for k, n, sel in tabs)
    panels = "".join(f'<section class="panel" id="{k}">{tab_table(sel)}</section>' for k, _, sel in tabs)
    steps = "".join(f'<div class="tile"><b>{esc(n)}</b><p>{esc(d)}</p></div>' for _, n, d in STEPS)
    pct = 100 * len(done) / len(ids)
    page = f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>ReproAgent fix-rules experiment</title>{'<noscript><meta http-equiv="refresh" content="10"></noscript>' if live or not ended else ''}<style>{CSS}{EXTRA}</style></head>
<body data-live="{1 if live or not ended else 0}" data-active="p-un">{LOCK}<div class="wrap">
<h1>ReproAgent fix-rules experiment <button class="relock" id="relock" type="button">Show IN USE note</button></h1>
<p class="sub" id="upd">Updated {time.strftime("%H:%M:%S")}{' · <span id="cd">refreshing every 10 s</span>' if live or not ended else ' · run finished, no more refreshing'}</p>
<p class="sub">The 41 bugs where the earlier run changed the right code but the change was wrong, run again with
stricter rules for the fixing step. Same AI model (qwen3:14b), same number of turns; the earlier results are kept as they were.</p>
<div class="top">
 <div class="tile"><span class="l">Status</span><b>{status}</b></div>
 <div class="tile"><span class="l">Bugs done</span><b>{len(done)} of {len(ids)}</b></div>
 <div class="tile"><span class="l">Time so far</span><b>{fmt(elapsed)}</b></div>
 <div class="tile"><span class="l">Estimated time left</span><b>{"—" if ended else "about " + fmt(left)}</b></div>
 <div class="tile"><span class="l">Graphics card</span><b style="font-size:14px">{esc(gpu)}</b><span class="l">{esc(models)}</span></div>
</div>
<div class="overall"><div class="bar"><i style="width:{pct:.1f}%"></i></div>
<div class="meta"><span>Average per bug <b>{fmt(avg)}</b>{"" if per_bug else " (guess until the first bug is done)"}</span>
<span>Started <b>{time.strftime("%H:%M", time.localtime(t0)) if t0 else "—"}</b></span>
<span>Expected finish <b>{"—" if ended or not t0 else time.strftime("%H:%M", time.localtime(now + left))}</b></span></div></div>
<div class="cmp">
 <div class="tile"><span class="l">Main question: of the 38 fixes handed in last time without passing their own tests, how many are now confirmed <i>and</i> officially fixed?</span>
  <b>{len(both)} of 38</b><span class="l">{graded_u} of 38 graded so far</span></div>
 <div class="tile"><span class="l">Of those 38, officially fixed at all</span><b>{len(ok(unconf))} of 38</b><span class="l">earlier run: 0 of 38</span></div>
 <div class="tile"><span class="l">The other 3 (their fix passed its own tests last time, but was still wrong)</span>
  <b>{len(ok(conf))} of 3 fixed</b><span class="l">{sum(i in v2 for i in conf)} of 3 graded</span></div>
</div>
<div class="steps">{steps}</div>
<div class="tabs" role="tablist">{tab_btns}</div>
{panels}
<div class="card"><h2>Latest log lines</h2><pre>{esc(tail())}</pre></div>
</div><script>{JS}</script>
<script>(function(){{var el=document.getElementById('cd');if(!el)return;var n=10;
setInterval(function(){{n=Math.max(0,n-1);el.textContent='next refresh in '+n+' s';
if(n===0)setTimeout(function(){{location.reload();}},1500);}},1000);}})();</script></body></html>'''
    return page, ended or (bool(ev) and not live)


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
