"""Live page for the strict-tests chain (runs/strict_v4/run.sh): 1 tests, 2 offline A/B/C, 3 gate, 4 fixer + official
grading. Rewrites runs/strict_v4/index.html every 10 s; stops 60 s after the chain ends. `--once` writes it once."""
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
D = ROOT / "runs/strict_v4"
OUT4 = ROOT / "runs/eval_qwen3_14b_v4/out"
sys.path.insert(0, str(ROOT))
from autose.patch.trajectory import counts  # noqa: E402

_spec = importlib.util.spec_from_file_location("v1mon", ROOT / "runs/eval_qwen3_14b/monitor.py")
v1mon = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(v1mon)
CSS, LOCK, JS, SPIN, NA, esc, fmt, gpu_info = (v1mon.CSS, v1mon.LOCK, v1mon.JS, v1mon.SPIN, v1mon.NA, v1mon.esc,
                                               v1mon.fmt, v1mon.gpu_info)
EXTRA = '''.cmp{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:10px;margin-bottom:16px}
.cmp .tile b{font-size:22px}td small{color:var(--mute)}h2.stage{margin:26px 0 6px;font-size:18px}
.q{color:var(--mute);font-size:14px;margin:0 0 12px;max-width:950px}.up{color:#2e8b57;font-weight:600}
.down{color:#c0392b;font-weight:600}.st-done{color:#2e8b57}.st-wait{color:var(--mute)}'''
LINE = re.compile(r"^([BC]) (\S+) (.+?): old=(\S+) new=(\S+) official=(\S+)")
STAGES = [("1 tests", "Write strict tests (75 bugs)"), ("2 offline", "Offline checks A · B · C"),
          ("3 gate", "Gate: are the tests better than none?"), ("4 fixer", "Fixer run + official grading (41 bugs)")]


def load(p: Path):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def alive() -> bool:
    return subprocess.run(["pgrep", "-f", "strict_v4/[r]un.sh"], capture_output=True).returncode == 0


def pct(v):
    return "—" if v is None else f"{100 * v:.0f}%"


def build() -> tuple[str, bool]:
    lines = (D / "run.log").read_text(errors="replace").splitlines() if (D / "run.log").exists() else []
    live = alive()
    ended = any(l.startswith("=== done") for l in lines)
    stopped = any(l.startswith("=== stopped at the gate") for l in lines)
    started = [s for s, _ in STAGES if any(l.startswith(f"=== stage {s}") for l in lines)]
    cur = started[-1] if started and live else None
    res = load(ROOT / "results/check_eval.json")
    t_first = next((m.group(1) for l in lines for m in [re.search(r"\((\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)\)", l)] if m), None)
    t0 = time.mktime(time.strptime(t_first, "%Y-%m-%d %H:%M:%S")) if t_first else None

    def badge(s):
        if s == cur:
            return f"{SPIN} running"
        if s in started and (s != started[-1] or ended):
            return '<span class="st-done">✓ done</span>' if not (s == "3 gate" and stopped) else '<b class="down">stopped here</b>'
        return '<span class="st-wait">waiting</span>'
    stage_tiles = "".join(f'<div class="tile"><span class="l">Stage {esc(s)}</span><b style="font-size:16px">{esc(n)}</b>'
                          f'<span class="l">{badge(s)}</span></div>' for s, n in STAGES)

    # stage 1: tests written
    ids = (D / "repro_ids.txt").read_text().split()
    reps = {i: load(D / "repro" / i / "repro.json") for i in ids}
    done1 = [i for i in ids if reps[i]]
    kept = sum(len(reps[i].get("kept", [])) for i in done1)
    with_tests = sum(1 for i in done1 if reps[i].get("kept"))
    why = collections.Counter()
    for i in done1:
        why.update(reps[i].get("rejected_by_reason", {}))
    cur_bug = next((m.group(1) for l in reversed(lines) for m in [re.match(r"=== repro / (\S+)", l)] if m), None) \
        if cur == "1 tests" else None
    why_rows = "".join(f"<tr><td>{esc(k)}</td><td class=num>{v}</td></tr>" for k, v in why.most_common()) or \
        f"<tr><td colspan=2>{NA}</td></tr>"
    s1 = (f'<div class="cmp"><div class="tile"><span class="l">Bugs done</span><b>{len(done1)} of {len(ids)}</b>'
          f'<span class="l">{"now: " + esc(cur_bug) if cur_bug else ""}</span></div>'
          f'<div class="tile"><span class="l">Bugs with at least one kept test</span><b>{with_tests}</b>'
          f'<span class="l">of {len(done1)} done</span></div>'
          f'<div class="tile"><span class="l">Tests kept</span><b>{kept}</b></div></div>'
          f'<div class=tw><table><thead><tr><th>Why tests were thrown out</th><th>Tests</th></tr></thead>'
          f'<tbody>{why_rows}</tbody></table></div>')

    # stage 2: offline A / B / C
    gold = (res.get("runs", {}).get("strict_gold") or {}).get("instances", {})
    a_cells = ""
    for label, name in (("repair_gold_l4_qwen3_14b_v2", "Old repro tests"), ("repair_gold_no_repro", "No repro tests"),
                        ("strict_gold", "Strict tests")):
        inst = dict(res.get("runs", {}).get(label, {}).get("instances", {}))
        if label == "repair_gold_l4_qwen3_14b_v2":
            inst.update(res.get("runs", {}).get("repair_gold_false_rejects", {}).get("instances", {}))
        if inst:
            v = [r.get("verdicts", {}).get("both") for r in inst.values()]
            a_cells += (f"<tr><td>{esc(name)}</td><td class=num><b>{v.count('confirmed')}</b></td>"
                        f"<td class=num>{v.count('partial')}</td><td class=num>{v.count('inconclusive')}</td>"
                        f"<td class=num>{v.count('not_fixed')}</td><td class=num>{len(v)}</td></tr>")
    blines = [m for l in lines for m in [LINE.match(l)] if m and m.group(1) == "B"]
    clines = [m for l in lines for m in [LINE.match(l)] if m and m.group(1) == "C"]
    gold_lines = sum(1 for l in lines if re.match(r"^\S+__\S+: confirmed=", l))
    rep = res.get("repair") or {}

    def brow(name, summ, key="experiment_b"):
        e = ((summ or {}).get("summary") or {}).get(key) or {}
        m = e.get("new_both")
        if not m:
            return ""
        inc = sum(v for k, v in m["states"].items() if k.startswith("inconclusive"))
        return (f"<tr><td>{esc(name)}</td><td class=num>{m['tp']}</td><td class=num><b>{m['fp']}</b></td>"
                f"<td class=num><b>{m['fn']}</b></td><td class=num>{m['tn']}</td><td class=num>{pct(m['precision'])}</td>"
                f"<td class=num>{pct(m['recall'])}</td><td class=num>{inc}</td></tr>")
    live_b = ""
    if blines and not (rep.get("strict_v4") or {}).get("summary"):
        n = collections.Counter(("tp" if m.group(6) == "True" else "fp") if m.group(5) == "confirmed"
                                else ("fn" if m.group(6) == "True" else "tn") for m in blines)
        inc = sum(1 for m in blines if m.group(5) == "inconclusive")
        live_b = (f"<tr><td>Strict tests <small>(live, {len(blines)} of 114)</small></td><td class=num>{n['tp']}</td>"
                  f"<td class=num><b>{n['fp']}</b></td><td class=num><b>{n['fn']}</b></td><td class=num>{n['tn']}</td>"
                  f"<td class=num>—</td><td class=num>—</td><td class=num>{inc}</td></tr>")
    b_body = (brow("Old repro tests", rep.get("repair_v1")) + brow("No repro tests", rep.get("repair_no_repro"))
              + (brow("Strict tests", rep.get("strict_v4")) or live_b))
    c_rows = ""
    for name, lab in (("No repro tests", "repair_no_repro_c"), ("Strict tests", "strict_v4")):
        e = (((rep.get(lab) or {}).get("summary") or {}).get("experiment_c") or {}).get("new_both")
        if e:
            c_rows += (f"<tr><td>{esc(name)}</td><td class=num>{e['tp']}</td><td class=num><b>{e['fp']}</b></td>"
                       f"<td class=num><b>{e['fn']}</b></td><td class=num>{e['tn']}</td></tr>")
    if clines and "Strict tests" not in c_rows:
        c_rows += f"<tr><td>Strict tests <small>(live, {len(clines)} of 17)</small></td><td colspan=4>{SPIN}</td></tr>"
    s2 = (f'<p class=q>Progress: gold {gold_lines} of 49 · graded patches {len(blines)} of 114 · discrimination {len(clines)} of 17</p>'
          '<h3>A · Gold patch (49 bugs), repaired check</h3><div class=tw><table><thead><tr><th>Tests</th><th>Accepted</th>'
          f'<th>Partial</th><th>Can\'t tell</th><th>Not fixed</th><th>Bugs</th></tr></thead><tbody>{a_cells}</tbody></table></div>'
          '<h3>B · 114 graded patches vs the hidden tests, repaired check</h3><div class=tw><table><thead><tr><th>Tests</th>'
          '<th>Right accepts</th><th>Wrong accepts</th><th>Wrong rejects</th><th>Right rejects</th><th>Precision</th>'
          f'<th>Recall</th><th>Can\'t tell</th></tr></thead><tbody>{b_body}</tbody></table></div>'
          '<h3>C · 17 discrimination patches</h3><div class=tw><table><thead><tr><th>Tests</th><th>Right accepts</th>'
          f'<th>Wrong accepts</th><th>Wrong rejects</th><th>Right rejects</th></tr></thead><tbody>{c_rows}</tbody></table></div>')

    # stage 3: gate
    g = load(D / "gate.json")
    if g:
        rows = "".join(f"<tr><td>{esc(k)}</td><td class=c>{'<b class=up>yes</b>' if v['ok'] else '<b class=down>no</b>'}</td>"
                       f"<td>{esc(v['value'])}</td></tr>" for k, v in g["checks"].items())
        s3 = (f"<p class=q><b class={'up' if g['pass'] else 'down'}>{'PASS: the strict tests go to the fixer.' if g['pass'] else 'FAIL: the strict tests are not better than none, so the fixer run is skipped.'}</b></p>"
              f"<div class=tw><table><thead><tr><th>Criterion (fixed beforehand)</th><th>Met</th><th>Value</th></tr></thead>"
              f"<tbody>{rows}</tbody></table></div>")
    else:
        s3 = ("<p class=q>Criteria, fixed beforehand: in B, no more wrong accepts and no lower recall than with no repro "
              "tests; in C, everything still correct; and fewer can't-tell patches than with no repro tests.</p>")

    # stage 4: fixer + official grading
    runs = load(ROOT / "results/layer4_eval.json").get("runs", {})
    v4, v3, v2 = (runs.get(k, {}).get("instances", {}) for k in ("l4_qwen3_14b_v4", "l4_qwen3_14b_v3", "l4_qwen3_14b_v2"))
    fix_ids = (D / "fix_ids.txt").read_text().split()
    cur4 = next(((m.group(1), m.group(2)) for l in reversed(lines) for m in [re.match(r"=== (patch|eval) / (\S+)", l)] if m), None) \
        if cur == "4 fixer" else None
    pill = lambda g: (NA if g is None else '<span class="pill ok">fixed</span>' if g.get("resolved")
                      else '<span class="pill bad">no patch</span>' if g.get("empty") else '<span class="pill bad">not fixed</span>')
    vname = {"confirmed": "fixed", "partial": "partly fixed", "inconclusive": "can't tell", "not_fixed": "not fixed"}
    r4 = []
    for i in fix_ids:
        p = load(OUT4 / i / "patch_report.json")
        c = counts(p) if p else None
        now = (f"{SPIN} {'fixing' if cur4[0] == 'patch' else 'grading'}" if cur4 and cur4[1] == i
               else "✓ done" if i in v4 else NA)
        a, b3 = v4.get(i), v3.get(i)
        chg = (NA if a is None or b3 is None else "<span class=up>newly fixed</span>" if a.get("resolved") and not b3.get("resolved")
               else "<span class=down>lost</span>" if b3.get("resolved") and not a.get("resolved") else "same")
        r4.append(f"<tr><td class=id>{esc(i)}</td><td>{now}</td>"
                  f"<td class=num>{len((load(OUT4 / i / 'repro.json') or {}).get('kept', []))}</td>"
                  f"<td>{esc(vname.get(p.get('verdict'), '—')) if p else NA}</td>"
                  f"<td class=num>{c['turns'] if c and c['turns'] else NA}</td><td class=num>{c['checks'] if c else NA}</td>"
                  f"<td class=c>{pill(a)}</td><td class=c>{pill(b3)}</td><td class=c>{pill(v2.get(i))}</td><td class=c>{chg}</td></tr>")
    done4 = [i for i in fix_ids if i in v4]
    s4 = (f'<div class="cmp"><div class="tile"><span class="l">Officially fixed, this run</span><b>{sum(1 for i in done4 if v4[i].get("resolved"))}</b>'
          f'<span class="l">of {len(done4)} graded</span></div>'
          f'<div class="tile"><span class="l">v3 on the same bugs</span><b>{sum(1 for i in done4 if (v3.get(i) or {}).get("resolved"))}</b>'
          f'<span class="l">v3 fixed 2 of 41</span></div>'
          f'<div class="tile"><span class="l">v2 on the same bugs</span><b>{sum(1 for i in done4 if (v2.get(i) or {}).get("resolved"))}</b>'
          f'<span class="l">v2 fixed 1 of 41</span></div></div>'
          '<div class=tw><table style="min-width:1100px"><thead><tr><th>Bug</th><th>Now</th><th>Strict tests</th>'
          '<th>Fixer\'s verdict</th><th>Turns</th><th>Checks</th><th>Official: this run</th><th>v3</th><th>v2</th>'
          f'<th>vs v3</th></tr></thead><tbody>{"".join(r4)}</tbody></table></div>') if started and "4 fixer" in started else \
        "<p class=q>Runs only if the gate passes.</p>"

    status = (f"{SPIN} stage {esc(cur)}" if cur else '<b class="down">stopped at the gate</b>' if stopped
              else '<span class="check">✓</span> finished' if ended else "starting" if live else "stopped")
    gpu, models = gpu_info()
    keep = live
    page = f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>ReproAgent strict tests</title>{'<noscript><meta http-equiv="refresh" content="10"></noscript>' if keep else ''}<style>{CSS}{EXTRA}</style></head>
<body data-live="{1 if keep else 0}" data-active="p-s">{LOCK}<div class="wrap">
<h1>ReproAgent strict tests <button class="relock" id="relock" type="button">Show IN USE note</button></h1>
<p class="sub" id="upd">Updated {time.strftime("%H:%M:%S")}{' · <span id="cd">refreshing every 10 s</span>' if keep else ' · no more refreshing'}</p>
<p class="q">Goal: give the fixer a working self-test on the bugs where it now works blind ("can't tell"). The model writes
new tests that use only values the bug report states, show their values when they fail, and must fail the way the report
describes. They are checked offline first; the fixer run happens only if they are better than no tests at all.</p>
<div class="top"><div class="tile"><span class="l">Status</span><b>{status}</b></div>
 <div class="tile"><span class="l">Time so far</span><b>{fmt(time.time() - t0) if t0 and live else "—"}</b></div>
 <div class="tile"><span class="l">Graphics card</span><b style="font-size:14px">{esc(gpu)}</b><span class="l">{esc(models)}</span></div></div>
<div class="cmp">{stage_tiles}</div>
<section class="panel" id="p-s">
<h2 class="stage">Stage 1 · Strict tests</h2>{s1}
<h2 class="stage">Stage 2 · Offline checks</h2>{s2}
<h2 class="stage">Stage 3 · Gate</h2>{s3}
<h2 class="stage">Stage 4 · Fixer run and official grading</h2>{s4}</section>
<div class="card"><h2>Latest log lines</h2><pre>{esc(chr(10).join(lines[-25:]))}</pre></div>
</div><script>{JS}</script>
<script>(function(){{var el=document.getElementById('cd');if(!el)return;var n=10;
setInterval(function(){{n=Math.max(0,n-1);el.textContent='next refresh in '+n+' s';
if(n===0)setTimeout(function(){{location.reload();}},1500);}},1000);}})();</script></body></html>'''
    return page, ended or (bool(lines) and not live)


def main() -> int:
    once = "--once" in sys.argv
    stop_at = None
    while True:
        page, over = build()
        tmp = D / "index.html.tmp"
        tmp.write_text(page, encoding="utf-8")
        tmp.replace(D / "index.html")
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
