"""Live page for Experiment C (check_eval --mode discriminate, label provisional_3) and the false-reject gold check.
Rewrites runs/check_eval/index.html every 10 s; stops 60 s after the grading process ends. `--once` writes it once.
Style, IN USE note and page script are the earlier runs' (runs/eval_qwen3_14b/monitor.py)."""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from autose.evaluation.check_eval import candidates  # noqa: E402

PAGE = ROOT / "runs/check_eval/index.html"
LABEL = "provisional_3"
IDS = ["mwaskom__seaborn-3407", "sympy__sympy-24066", "sympy__sympy-15011"]
SOURCES = [ROOT / "runs/archive/2026-11-28_qwen3_14b/workspaces", ROOT / "runs/eval_qwen3_14b_v2/out",
           ROOT / "runs/trajectory_v2/out"]
LOG = ROOT / "runs/trajectory_v2/discriminate.log"
_spec = importlib.util.spec_from_file_location("v1mon", ROOT / "runs/eval_qwen3_14b/monitor.py")
v1mon = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(v1mon)
CSS, LOCK, JS, SPIN, NA, esc, fmt, gpu_info = (v1mon.CSS, v1mon.LOCK, v1mon.JS, v1mon.SPIN, v1mon.NA, v1mon.esc,
                                               v1mon.fmt, v1mon.gpu_info)
EXTRA = '''.cmp{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:10px;margin-bottom:16px}
.cmp .tile b{font-size:22px}td small{color:var(--mute)}h3{margin:18px 0 8px;font-size:16px}
.q{color:var(--mute);font-size:14px;margin:0 0 14px;max-width:900px}'''
KIND = {"gold": "Gold patch (control)", "fixer_final": "Fixer's final patch", "fixer_attempt": "Fixer's checked attempt"}
OUTCOME = {"tn": ('<span class="pill ok">Rejected a wrong patch</span>'),
           "tp": ('<span class="pill ok">Accepted a right patch</span>'),
           "fp": ('<span class="pill bad">Accepted a WRONG patch</span>'),
           "fn": ('<span class="pill bad">Rejected a RIGHT patch</span>')}


def load(p: Path):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def alive() -> bool:
    return subprocess.run(["pgrep", "-f", "check_eval --mode [d]iscriminate"], capture_output=True).returncode == 0


def kind_name(k: str) -> str:
    if k.startswith("gold_without_hunk_"):
        return f"Gold minus change {int(k.rsplit('_', 1)[1]) + 1} (made incomplete)"
    return KIND.get(k, k)


def build() -> tuple[str, bool]:
    res = load(ROOT / "results/check_eval.json")
    harness = {h["instance_id"]: h for h in load(ROOT / "benchmarks/swe_bench_lite/private/swebench_harness.json") or []}
    done = (res.get("discrimination", {}).get(LABEL, {}) or {}).get("instances", {})
    plan = {i: candidates(i, SOURCES, harness[i]["patch"]) for i in IDS} if harness else {}
    total = sum(len(v) for v in plan.values())
    n_done = sum(len(v) for v in done.values())
    live = alive()
    graded = {(i, c["patch_sha1"]): c for i, rows in done.items() for c in rows}
    current = None
    if live:
        current = next(((i, c["patch_sha1"]) for i in IDS for c in plan.get(i, [])
                        if (i, c["patch_sha1"]) not in graded), None)
    try:
        st = LOG.stat().st_mtime
        tail = "\n".join(LOG.read_text(errors="replace").splitlines()[-25:])
    except OSError:
        st, tail = None, ""
    secs = [c for rows in done.values() for c in rows]
    t_start = LOG.stat().st_ctime if LOG.exists() else None
    elapsed = time.time() - t_start if t_start and live else None
    per = (elapsed / n_done) if elapsed and n_done else 90
    left = (total - n_done) * per

    sections, tiles = [], []
    rejected_wrong = wrong_total = 0
    for i in IDS:
        rows_html = []
        wrong = [c for c in done.get(i, []) if c.get("resolved") is False]
        ok_reject = sum(1 for c in wrong if c.get("check_confirmed") is False)
        rejected_wrong += ok_reject
        wrong_total += len(wrong)
        for c in plan.get(i, []):
            g = graded.get((i, c["patch_sha1"]))
            cells = [f"<td>{esc(kind_name(c['kind']))}<br><small>{esc(c['patch_sha1'])} · "
                     f"{esc(Path(c['source']).parts[-2] if c['source'] != 'harness' else 'benchmark')}</small></td>"]
            if g is None:
                now = current == (i, c["patch_sha1"])
                cells += [f'<td class="c">{SPIN + " checking & grading" if now else "waiting"}</td>'] + [f"<td>{NA}</td>"] * 3
            else:
                chk = ("<span class=n>check error</span>" if "check_error" in g else
                       '<span class="pill ok">fixed</span>' if g["check_confirmed"] else '<span class="pill bad">not fixed</span>')
                off = '<span class="pill ok">resolved</span>' if g["resolved"] else '<span class="pill bad">not resolved</span>'
                cells += [f'<td class="c">{chk}<br><small>bug lines {esc(g.get("bug_lines", "—"))}</small></td>',
                          f'<td class="c">{off}<br><small>bug tests {esc(g["f2p"])} · other {esc(g["p2p"])}</small></td>',
                          f'<td class="c">{OUTCOME.get(g.get("outcome"), NA)}</td>',
                          f'<td><small>{esc(", ".join(f"{k}: {v}" for k, v in (g.get("reasons") or {}).items()) or "—")}</small></td>']
            rows_html.append("<tr>" + "".join(cells) + "</tr>")
        head = "".join(f"<th>{h}</th>" for h in ["Patch", "Our check says", "Official hidden tests", "Verdict on the check",
                                                  "Why our check said not fixed"])
        verdict = (f"{ok_reject} of {len(wrong)} known-wrong patches rejected so far" if wrong else "no known-wrong patch graded yet")
        tiles.append(f'<div class="tile"><span class="l">{esc(i)}</span><b>{ok_reject} / {len(wrong)}</b>'
                     f'<span class="l">known-wrong patches rejected</span></div>')
        sections.append(f'<h3>{esc(i)} <small>· {esc(verdict)}</small></h3><div class="tw"><table style="min-width:900px">'
                        f'<thead><tr>{head}</tr></thead><tbody>{"".join(rows_html)}</tbody></table></div>')

    fr = (res.get("runs", {}).get("gold_l4_qwen3_14b_false_rejects") or {}).get("instances", {})
    yes, no = '<span class="pill ok">Yes</span>', '<span class="pill bad">No</span>'
    fr_rows = "".join(
        f'<tr><td class="id">{esc(i)}</td><td class="c">{yes if r.get("confirmed") else no}</td>'
        f'<td class="num">{r.get("bug_rows_fixed")} of {r.get("bug_rows")}</td>'
        f'<td><small>{esc(", ".join(f"{k}: {v}" for k, v in (r.get("reasons") or {}).items()))}</small></td></tr>'
        for i, r in sorted(fr.items()))
    status = (f"{SPIN} {esc(current[0])}" if current else '<span class="check">✓</span> finished' if not live and n_done
              else "starting" if live else "stopped")
    keep = live
    pct = 100 * n_done / total if total else 0
    gpu, models = gpu_info()
    page = f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>ReproAgent check experiment C</title>{'<noscript><meta http-equiv="refresh" content="10"></noscript>' if keep else ''}<style>{CSS}{EXTRA}</style></head>
<body data-live="{1 if keep else 0}" data-active="p-c">{LOCK}<div class="wrap">
<h1>ReproAgent check experiment C <button class="relock" id="relock" type="button">Show IN USE note</button></h1>
<p class="sub" id="upd">Updated {time.strftime("%H:%M:%S")}{' · <span id="cd">refreshing every 10 s</span>' if keep else ' · no more refreshing'}</p>
<p class="q">Question: does our own check reject patches that are really wrong? For the 3 bugs where it has looked
trustworthy so far, every patch the fixer tried (and the official fix, plus cut-down versions of it) goes through our
check <i>and</i> the project's real hidden tests. A patch counts as wrong only when the hidden tests fail it.</p>
<div class="top">
 <div class="tile"><span class="l">Status</span><b>{status}</b></div>
 <div class="tile"><span class="l">Patches graded</span><b>{n_done} of {total}</b></div>
 <div class="tile"><span class="l">Estimated time left</span><b>{"—" if not live else "about " + fmt(left)}</b></div>
 <div class="tile"><span class="l">Graphics card</span><b style="font-size:14px">{esc(gpu)}</b><span class="l">{esc(models)}</span></div>
</div>
<div class="overall"><div class="bar"><i style="width:{pct:.1f}%"></i></div></div>
<div class="cmp">{"".join(tiles)}
 <div class="tile"><span class="l">All 3 bugs</span><b>{rejected_wrong} / {wrong_total}</b><span class="l">known-wrong patches rejected</span></div></div>
<section class="panel" id="p-c">{"".join(sections)}
<h3>Part 1 (done): the official fix on the 8 bugs where our check rejected a real fix</h3>
<p class="q">If our check also rejects the official fix there, the check is to blame, not the fixer.</p>
<div class="tw"><table><thead><tr><th>Bug</th><th>Official fix passes our check</th><th>Bug lines passing</th><th>Why not</th></tr></thead>
<tbody>{fr_rows or f"<tr><td colspan=4>{NA}</td></tr>"}</tbody></table></div></section>
<div class="card"><h2>Latest log lines</h2><pre>{esc(tail) or "(nothing yet: the first patch is still being checked)"}</pre></div>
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
        PAGE.parent.mkdir(parents=True, exist_ok=True)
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
