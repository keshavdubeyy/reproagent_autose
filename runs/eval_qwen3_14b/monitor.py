"""Progress and evaluation page for runs/eval_qwen3_14b: rewrites index.html every 10 s from
status.jsonl, workspaces/<id>/ and results/*_eval.json. Stops a minute after the run ends.

  .venv/bin/python runs/eval_qwen3_14b/monitor.py          (run from the repository root)
  .venv/bin/python runs/eval_qwen3_14b/monitor.py --once   (write the page once)
"""
from __future__ import annotations

import html
import json
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "runs/eval_qwen3_14b"
WS = ROOT / "workspaces"
RES = ROOT / "results"
SCORES = ROOT / "runs/eval_qwen3_14b/scores"   # this run's step scores (scores.py)
LABEL, MODEL, PROFILE, PREV = "l4_qwen3_14b", "qwen3:14b", "slm14", "final"
PROJECTS = [("flask", "pallets/flask"), ("seaborn", "mwaskom/seaborn"), ("sympy", "sympy/sympy")]
# key, short name, output file in workspaces/<id>/, title, plain-English description
STAGES = [
    ("repo_index", "Map", "repository_index.json", "1 · Map the code",
     "Reads every file in the project and writes down what is in it: each function, each class, and which "
     "tests check which piece of code. Later steps use this map to find their way around."),
    ("trace", "Example", "trace.json", "2 · Try the example from the bug report",
     "Runs the short example the person put in their bug report and watches which parts of the project "
     "actually get used. Parts that only this example uses are good places to look for the bug."),
    ("retrieval", "Shortlist", "retrieval.json", "3 · Make a shortlist of suspects",
     "Compares the words in the bug report with the code and makes a ranked list of the files and "
     "functions most likely to contain the bug. The higher the right answer sits, the better."),
    ("agents", "Investigate", "agent_report.json", "4 · Investigate and point at the broken part",
     "AI helpers read the shortlisted code, look around the project, and name the exact function they "
     "believe is broken."),
    ("repro", "Bug tests", "repro.json", "5 · Write a test that shows the bug",
     "Writes small tests that fail because of the bug. A fix can then be checked against them. Tests "
     "that fail for some other reason are thrown out."),
    ("patch", "Fix", "patch_report.json", "6 · Write the fix",
     "Changes the code to fix the bug, writing a few drafts and keeping the best one. Each draft is "
     "checked against the tests from step 5."),
    ("eval", "Final check", None, "7 · Final check with the project's real tests",
     "Applies the fix and runs the project's own hidden tests: the ones that show the bug (these should now "
     "pass) and the ones that already passed (these must keep passing). The bug counts as fixed only if both hold."),
]
NAME = {k: n for k, n, *_ in STAGES}
# seconds per bug before anything is measured (qwen3:14b on an RTX 3090 Ti, rough)
GUESS = {"repo_index": 5, "trace": 15, "retrieval": 10, "agents": 240, "repro": 180, "patch": 420, "eval": 150}

LOSS = {"resolved": "Nothing: the bug was fixed",
        "L1 index": "The map of the code was missing the part that needed fixing",
        "L2 recall": "The right code never made it onto the shortlist",
        "L2 ranking": "The right code was on the shortlist, but too far down",
        "L3 choice": "The AI helpers pointed at the wrong function",
        "L4 location": "The fix was written in the wrong place",
        "L4 fix": "Right place, but the change did not fix the bug"}
WHY = {"fix_none": "none of the bug's tests passed", "fix_partial": "only some of the bug's tests passed",
       "fix_breaks": "it fixed the bug but broke something else",
       "gold only adds new code": "the real fix adds brand-new code, so there was nothing to find",
       "gold file not indexed": "the file to fix was not on the map",
       "a candidate edited gold": "one of the drafts did change the right place",
       "no candidate edited gold": "no draft touched the right place",
       "shown": "even though the right one was on the list they were given",
       "read": "even though they opened the right one",
       "trace only": "the right one was only hinted at by running the example"}
VS_GOLD = {"identical": "Same change as the real fix", "same_function": "Same function as the real fix",
           "same_file": "Same file, different function", "elsewhere": "A different file from the real fix"}


def load(p: Path, default=None):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def by_id(name: str) -> dict:
    d = load(SCORES / f"{name}_eval.json", {}) or {}   # this run's scores (scores.py), not results/
    return {r["instance_id"]: r for r in d.get("instances", [])}


def fmt(sec) -> str:
    if sec is None:
        return "—"
    sec = int(sec)
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h} h {m:02d} min" if h else f"{m} min {s:02d} s" if m else f"{s} s"


def esc(x) -> str:
    return html.escape(str(x))


SPIN = '<span class="spin" role="img" aria-label="in progress" title="in progress"></span>'
NA = '<span class="na">—</span>'


def yn(v, yes="Yes", no="No"):
    if v is None:
        return NA
    return f'<span class="y">{yes}</span>' if v else f'<span class="n">{no}</span>'


def frac(a, b, good_if_all=True):
    if a is None or not b:
        return NA
    cls = "y" if a == b else "n" if good_if_all else ""
    return f'<span class="{cls}">{a} of {b}</span>'


def pct(v):
    return NA if v is None else f"{v * 100:.0f}%"


def rank(mrr):
    if mrr is None:
        return NA
    if not mrr:
        return '<span class="n">not found</span>'
    r = round(1 / mrr)
    return f'<span class="{"y" if r <= 5 else "m" if r <= 20 else "n"}">#{r}</span>'


def ftests(s):
    """'3/4' -> '3 of 4' coloured."""
    if not s or "/" not in str(s):
        return NA
    a, b = (int(x) for x in str(s).split("/"))
    return frac(a, b)


def events() -> list[dict]:
    out = []
    p = RUN / "status.jsonl"
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
    return out


def running() -> bool:
    r = subprocess.run(["pgrep", "-f", "runs/eval_qwen3_14b/run.sh"], capture_output=True, text=True)
    return bool(r.stdout.strip())


def log_tail(n: int = 30) -> list[str]:
    p = RUN / "run.log"
    if not p.exists():
        return []
    with p.open("rb") as f:
        f.seek(0, 2)
        f.seek(max(0, f.tell() - 30000))
        lines = f.read().decode("utf-8", "replace").replace("\r", "\n").splitlines()
    return [l for l in lines if l.strip()][-n:]


def gpu_info() -> tuple[str, str]:
    g = subprocess.run(["nvidia-smi", "--query-gpu=utilization.gpu,memory.used,memory.total",
                        "--format=csv,noheader,nounits"], capture_output=True, text=True).stdout.strip().split(", ")
    gpu = f"{g[0]}% busy · {int(g[1]) / 1024:.1f} of {int(g[2]) / 1024:.0f} GB" if len(g) == 3 else "—"
    try:
        with urllib.request.urlopen("http://127.0.0.1:11434/api/ps", timeout=2) as r:
            models = json.load(r).get("models", [])
    except (OSError, ValueError):
        return gpu, "AI server not reachable"
    if not models:
        return gpu, "no AI model loaded right now"
    parts = []
    for m in models:
        share = m.get("size_vram", 0) / m["size"] if m.get("size") else 0
        where = "fully on the GPU" if share > 0.99 else "fully on the CPU" if share < 0.01 else f"{share * 100:.0f}% on the GPU"
        parts.append(f"{m.get('name', '?')}: {where}")
    return gpu, " · ".join(parts)


CSS = """
:root{--bg:#f5f5f2;--card:#fff;--ink:#1c1c1a;--mute:#66665f;--line:#e2e2dc;--soft:#efefea;--head:#fafaf7;
--acc:#2f6fdb;--ok:#25804a;--okbg:#e5f3ea;--bad:#b0441c;--badbg:#f8e9e2;--mid:#94690b;--code:#f2f2ee;--flag:#b7791f;--flagbg:#fcf1d8}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#131312;--card:#1d1d1b;--ink:#ecece7;--mute:#9d9d95;
--line:#33332e;--soft:#272722;--head:#21211e;--acc:#76a3f3;--ok:#62c486;--okbg:#1c3324;--bad:#ef8e63;--badbg:#3a231a;--mid:#e0b552;
--code:#181816;--flag:#f0b74a;--flagbg:#3a2e14;color-scheme:dark}}
*{box-sizing:border-box}html,body{margin:0}body{background:var(--bg);color:var(--ink);font:14px/1.5 "DM Sans",system-ui,-apple-system,"Segoe UI",sans-serif}
.wrap{width:100%;padding:24px 28px 48px}@media (max-width:700px){.wrap{padding:16px}}
h1{font-size:22px;margin:0}.sub{color:var(--mute);margin:4px 0 18px}
.top{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:10px;margin-bottom:12px}
.tile{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px 14px}
.tile b{display:flex;align-items:center;gap:8px;font-size:18px;font-variant-numeric:tabular-nums}.tile span.l{color:var(--mute);font-size:12.5px}
.overall{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 16px;margin-bottom:18px}
.bar{height:8px;background:var(--soft);border-radius:5px;overflow:hidden;min-width:80px}.bar i{display:block;height:100%;background:var(--acc)}
.overall .bar{height:10px}.meta{display:flex;flex-wrap:wrap;gap:4px 22px;color:var(--mute);font-size:13px;margin-top:8px}.meta b{color:var(--ink)}
.tabs{display:flex;gap:4px;border-bottom:1px solid var(--line);margin-bottom:16px;overflow-x:auto}
.tab{appearance:none;border:0;background:none;color:var(--mute);font:inherit;font-weight:600;padding:10px 16px;cursor:pointer;
border-bottom:2px solid transparent;margin-bottom:-1px;display:flex;align-items:center;gap:8px;white-space:nowrap}
.tab:hover{color:var(--ink)}.tab[aria-selected="true"]{color:var(--ink);border-bottom-color:var(--acc)}
.tab small{font-weight:500;background:var(--soft);border-radius:99px;padding:0 8px;font-size:12px}
.panel[hidden]{display:none}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:16px 18px;margin-bottom:16px}
.card h2{font-size:16px;margin:0 0 4px}.card p.d{margin:0 0 12px;color:var(--mute)}
.card .src{font-size:12px;color:var(--mute);margin:-6px 0 10px}
.kpis{display:flex;flex-wrap:wrap;gap:8px 32px;margin:4px 0 14px}.kpis b{display:block;font-size:18px;font-variant-numeric:tabular-nums}.kpis span{color:var(--mute);font-size:12px}
.tw{overflow-x:auto;max-height:70vh;overflow-y:auto;border:1px solid var(--line);border-radius:8px}
table{width:100%;min-width:1000px;border-collapse:collapse;font-size:13px;table-layout:fixed}
th:first-child{width:200px}th,td{overflow-wrap:anywhere}td.id{overflow-wrap:normal}
th{position:sticky;top:0;background:var(--head);text-align:left;font-weight:600;color:var(--mute);font-size:12px;padding:8px 10px;
border-bottom:1px solid var(--line);vertical-align:bottom;z-index:1}
td{padding:7px 10px;border-bottom:1px solid var(--line);vertical-align:middle}
tbody tr:last-child td{border-bottom:0}tbody tr:hover td{background:var(--soft)}
.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}.c{text-align:center}
td.id{font-family:ui-monospace,Menlo,monospace;font-size:12.5px;white-space:nowrap;font-weight:600}
td.wrap{min-width:0}
.y{color:var(--ok);font-weight:600}.n{color:var(--bad);font-weight:600}.m{color:var(--mid);font-weight:600}.na{color:var(--mute)}
.pill{display:inline-block;font-size:12px;padding:1px 9px;border-radius:99px;background:var(--soft);color:var(--mute);white-space:nowrap;font-weight:600}
.pill.ok{background:var(--okbg);color:var(--ok)}.pill.bad{background:var(--badbg);color:var(--bad)}
.st{display:inline-flex;align-items:center;gap:6px;white-space:nowrap}
.spin{display:inline-block;width:14px;height:14px;border:2px solid var(--soft);border-top-color:var(--acc);border-radius:50%;
animation:sp .8s linear infinite;vertical-align:middle;flex:none}
.tile .spin{width:18px;height:18px}@keyframes sp{to{transform:rotate(360deg)}}
@media (prefers-reduced-motion:reduce){.spin{animation-duration:2.4s}}
.dot{display:inline-block;width:8px;height:8px;border-radius:50%;background:var(--line)}
.check{color:var(--ok);font-weight:700}
details.log{margin-top:8px}summary{cursor:pointer;color:var(--mute);font-size:13px;font-weight:600}
pre{background:var(--code);border:1px solid var(--line);border-radius:8px;padding:10px 12px;font:12px/1.5 ui-monospace,Menlo,monospace;overflow:auto;margin:8px 0 0;max-height:360px}
.legend{display:flex;flex-wrap:wrap;gap:6px 18px;color:var(--mute);font-size:12.5px;margin:0 0 12px}
.legend span{display:inline-flex;align-items:center;gap:6px}
.rate{display:flex;align-items:center;gap:10px}.rate .bar{flex:1}
table.grid td.g{text-align:center;font-weight:600;font-size:12px;border-left:2px solid var(--card)}
td.g.fix{background:var(--okbg);color:var(--ok)}td.g.bad{background:var(--badbg);color:var(--bad)}td.g.none{background:var(--soft);color:var(--mute)}
tbody tr:hover td.g.fix{background:var(--okbg)}tbody tr:hover td.g.bad{background:var(--badbg)}
tr.grp td{background:var(--head);font-weight:700;color:var(--mute);font-size:12px;text-transform:uppercase;letter-spacing:.04em}
.sw{display:inline-block;width:14px;height:14px;border-radius:3px;border:1px solid var(--line);background:var(--card)}
.flag{color:var(--flag);font-weight:700;cursor:help;white-space:nowrap}
.flag.t{display:inline-block;background:var(--flagbg);border-radius:99px;padding:1px 9px;font-size:12px}
td.g.skip{background:var(--flagbg)}tbody tr:hover td.g.skip{background:var(--flagbg)}
.tab small.fl{background:var(--flagbg);color:var(--flag);font-weight:700}
.layout{display:grid;grid-template-columns:minmax(0,1fr) 468px;gap:20px;align-items:start}
.main{min-width:0}
.side{position:sticky;top:16px;height:calc(100vh - 32px);display:flex;flex-direction:column;gap:12px}
.side>.sidecard{flex:1 1 0;min-height:0;overflow:auto}
.logcard{flex:1 1 0;min-height:0;display:flex;flex-direction:column;background:var(--card);border:1px solid var(--line);
border-radius:10px;padding:12px 12px 8px}
.lh{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap}.lh h2{font-size:16px;margin:0}
.lgtabs{display:flex;gap:4px;flex-wrap:wrap}
.lgt{appearance:none;border:1px solid var(--line);background:var(--card);color:var(--mute);font:600 12px inherit;font-family:inherit;
padding:3px 9px;border-radius:99px;cursor:pointer;display:inline-flex;gap:6px;align-items:center}
.lgt[aria-selected="true"]{border-color:var(--acc);color:var(--ink);background:var(--soft)}
.lt{font-size:11px;font-weight:700;border-radius:99px;padding:0 7px;white-space:nowrap}
.lt.ok{background:var(--okbg);color:var(--ok)}.lt.bad{background:var(--flagbg);color:var(--flag)}
.legend.sm{font-size:11.5px;margin:6px 0}
.lscroll{flex:1 1 0;overflow:auto;min-height:0;border:1px solid var(--line);border-radius:8px;background:var(--code)}
.lgb[hidden]{display:none}
.ls{border-bottom:1px solid var(--line)}.ls:last-child{border-bottom:0}
.ls>summary{position:sticky;top:0;z-index:1;display:flex;align-items:center;gap:8px;padding:7px 10px;background:var(--head);
font-size:12.5px;color:var(--ink);list-style:none;border-bottom:1px solid var(--line)}
.ls>summary::-webkit-details-marker{display:none}
.ls>summary::before{content:"▸";color:var(--mute);font-size:11px}.ls[open]>summary::before{content:"▾"}
.ls.att>summary{box-shadow:inset 3px 0 0 var(--flag)}
.lst{font-weight:700;flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.lw{color:var(--mute);font-size:11.5px}
.lb{padding:4px 0;font:11.5px/1.55 ui-monospace,Menlo,monospace}
.ll{display:flex;gap:6px;padding:0 10px;white-space:pre-wrap;overflow-wrap:anywhere;color:var(--mute)}
.ll.a{color:var(--ink);background:var(--flagbg)}.ll.cut{font-style:italic}
.lm{flex:none;width:12px;text-align:center;color:var(--mute)}.ll.a .lm,.lm.a{color:var(--flag);font-weight:700}
.sidecard{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 16px}
.plain{color:var(--mute);font-weight:500}
.skl{list-style:none;margin:8px 0 0;padding:0}.skl li{padding:7px 0;border-top:1px solid var(--line)}
.skl .why{margin:2px 0 0;font-size:13px;color:var(--mute)}
.empty{margin:6px 0 0;color:var(--mute);font-size:13px}
.sidecard h2{font-size:16px;margin:0 0 4px;display:flex;align-items:center;gap:8px}
.sidecard p.d{margin:0 0 8px;color:var(--mute);font-size:13px}.sidecard .pp{font-size:12.5px;color:var(--mute);margin:0 0 12px}
.sidecard .pp b{color:var(--ink)}
.cnt{display:inline-block;background:var(--flagbg);color:var(--flag);border-radius:99px;padding:0 8px;font-size:12px;font-weight:700}
.cnt.big{font-size:13px;margin-left:auto}
.sg{border-top:1px solid var(--line);padding-top:10px;margin-top:10px}
.sg h3{font-size:13px;margin:0 0 6px;display:flex;align-items:center;gap:8px}
.sidecard ul{list-style:none;margin:0;padding:0}.sg li{padding:8px 0;border-bottom:1px dashed var(--line)}.sg li:last-child{border-bottom:0}
.r1{display:flex;align-items:center;gap:8px}
.goto{appearance:none;border:0;background:none;padding:0;font:600 12.5px ui-monospace,Menlo,monospace;color:var(--acc);cursor:pointer;text-align:left}
.goto:hover{text-decoration:underline}
.why{font-size:13px;margin:3px 0 0 22px}.also{font-size:12px;color:var(--mute);margin:2px 0 0 22px}
.sg details,.gaps{margin:4px 0 0 22px}.sg details summary{font-size:12px}.sg pre{font-size:11px;max-height:160px;white-space:pre-wrap}
.hint{font-size:12px;color:var(--mute);margin:0 0 6px}.none{margin:8px 0 0;font-size:13px}
.gaps{margin:12px 0 0;border-top:1px solid var(--line);padding-top:10px}.gaps li{font-size:12.5px;padding:4px 0}
.gaps .ids{font:11.5px/1.5 ui-monospace,Menlo,monospace;color:var(--mute);overflow-wrap:anywhere}
@media (max-width:1400px){.layout{grid-template-columns:minmax(0,1fr) 390px}}
@media (max-width:1150px){.layout{grid-template-columns:minmax(0,1fr)}
 .side{position:static;height:auto;order:-1;margin-bottom:4px}
 .side>.sidecard,.logcard{height:50vh;flex:none}
 .sidecard ul{max-height:340px;overflow:auto}}
@media (max-width:700px){.top{grid-template-columns:repeat(2,minmax(0,1fr))}.tile b{font-size:15px}
 .tab{padding:10px 12px}.kpis{gap:8px 20px}.card{padding:14px}table{min-width:820px}}
body.locked{overflow:hidden}
body.locked .wrap{filter:blur(3px);pointer-events:none;user-select:none}
#lock{position:fixed;inset:0;z-index:100;display:none;align-items:center;justify-content:center;padding:16px;
background:rgba(20,20,18,.55)}
body.locked #lock{display:flex}
.bignote{position:relative;width:min(760px,100%);min-height:min(560px,88vh);background:#fde98a;color:#2f2700;
border-radius:4px;padding:56px 56px 40px;box-shadow:0 30px 70px rgba(0,0,0,.45),0 4px 10px rgba(0,0,0,.2);transform:rotate(-1.5deg);
display:flex;flex-direction:column;justify-content:center;background-image:linear-gradient(#f5d94f 0 34px,transparent 34px)}
.bignote .pin{position:absolute;top:10px;left:50%;width:22px;height:22px;margin-left:-11px;border-radius:50%;background:#c0392b;
box-shadow:0 3px 5px rgba(0,0,0,.35),inset -3px -3px 0 rgba(0,0,0,.2)}
.bignote h2{font-size:clamp(56px,11vw,120px);line-height:1;margin:0 0 10px;letter-spacing:.04em}
.bignote .dn{font-size:clamp(22px,3.4vw,34px);font-weight:700;margin:0 0 18px}
.bignote .who{font-size:clamp(16px,2vw,21px);line-height:1.5;margin:0 0 28px}
.bignote label{display:block;font-size:13px;font-weight:600;margin-bottom:6px;opacity:.8}
.lrow{display:flex;gap:8px;flex-wrap:wrap}
.lrow input{flex:1;min-width:160px;font:inherit;font-size:15px;padding:9px 12px;border:1px solid rgba(0,0,0,.25);border-radius:6px;
background:rgba(255,255,255,.75);color:#2f2700}
.lrow button,.relock{font:inherit;font-weight:700;font-size:14px;padding:9px 16px;border-radius:6px;border:0;background:#2f2700;color:#fde98a;cursor:pointer}
.lerr{min-height:20px;margin:8px 0 0;font-size:13px;font-weight:600;color:#9b1c1c}
.bignote.shake{animation:shk .35s}
@keyframes shk{0%,100%{transform:rotate(-1.5deg)}25%{transform:rotate(-1.5deg) translateX(-10px)}75%{transform:rotate(-1.5deg) translateX(10px)}}
@media (max-width:600px){.bignote{padding:48px 22px 28px;transform:none}}
.relock{font-size:12px;padding:4px 12px;margin-left:10px;vertical-align:middle}
.sw.fix{background:var(--okbg);border-color:var(--ok)}.sw.bad{background:var(--badbg);border-color:var(--bad)}.sw.none{background:var(--soft)}
"""

LOCK = """<div id="lock" role="dialog" aria-modal="true" aria-labelledby="lock-h">
<div class="bignote">
 <div class="pin" aria-hidden="true"></div>
 <h2 id="lock-h">IN USE</h2>
 <p class="dn">Don't interrupt</p>
 <p class="who">For any concerns, call or contact <b>Aasritha</b>, <b>Rishabh</b> or <b>Keshav</b>.</p>
 <form id="lock-f" autocomplete="off">
  <label for="lock-p">Password to close this note</label>
  <div class="lrow"><input id="lock-p" type="password" placeholder="Password" required>
  <button type="submit">Close note</button></div>
  <p id="lock-e" class="lerr" role="alert"></p>
 </form>
</div></div>"""

JS = """
(function(){
  var SS={get:function(k){try{return sessionStorage.getItem(k)}catch(e){return null}},
          set:function(k,v){try{sessionStorage.setItem(k,v)}catch(e){}}};
  var lock=document.getElementById('lock'),lp=document.getElementById('lock-p'),le=document.getElementById('lock-e');
  function setLock(on){document.body.classList.toggle('locked',on);
    var w=document.querySelector('.wrap');if(w){if(on)w.setAttribute('inert','');else w.removeAttribute('inert');}
    SS.set('autose.unlocked',on?'0':'1');if(on&&lp){lp.value='';le.textContent='';setTimeout(function(){lp.focus()},50);}}
  setLock(SS.get('autose.unlocked')!=='1');
  document.getElementById('lock-f').addEventListener('submit',function(e){e.preventDefault();
    if(lp.value==='xxx'){setLock(false);}
    else{le.textContent='Wrong password.';lp.value='';var n=lock.firstElementChild;n.classList.remove('shake');void n.offsetWidth;n.classList.add('shake');}});
  document.getElementById('relock').addEventListener('click',function(){setLock(true)});
  var S={get:function(k){try{return localStorage.getItem(k)}catch(e){return null}},
         set:function(k,v){try{localStorage.setItem(k,v)}catch(e){}}};
  // keep the screen awake while this page is open (asked again after each refresh and when the tab comes back)
  var wl=null;function wake(){if(!('wakeLock' in navigator)||document.visibilityState!=='visible')return;
    navigator.wakeLock.request('screen').then(function(l){wl=l;}).catch(function(){});}
  wake();document.addEventListener('visibilitychange',wake);
  // tabs
  var tabs=[].slice.call(document.querySelectorAll('.tab'));
  function show(id){tabs.forEach(function(t){var on=t.dataset.p===id;t.setAttribute('aria-selected',on);
    document.getElementById(t.dataset.p).hidden=!on;});S.set('autose.tab',id);}
  tabs.forEach(function(t){t.addEventListener('click',function(){show(t.dataset.p)});});
  [].slice.call(document.querySelectorAll('.goto')).forEach(function(b){b.addEventListener('click',function(){
    show(b.dataset.tab);var p=document.getElementById(b.dataset.tab);if(p)p.scrollIntoView({block:'start'});});});
  var want=S.get('autose.tab');
  show(want&&document.getElementById(want)?want:(document.body.dataset.active||tabs[0].dataset.p));
  var ls=null;function toBottom(){if(ls)ls.scrollTop=ls.scrollHeight;}
  // logs: one tab per log, sections remember open/closed, the view stays at the bottom unless scrolled up
  var lt=[].slice.call(document.querySelectorAll('.lgt'));
  function showLog(id){lt.forEach(function(b){var on=b.dataset.l===id;b.setAttribute('aria-selected',on);
    document.getElementById(b.dataset.l).hidden=!on;});S.set('autose.log',id);}
  lt.forEach(function(b){b.addEventListener('click',function(){showLog(b.dataset.l);toBottom();});});
  if(lt.length){var wl=S.get('autose.log');showLog(wl&&document.getElementById(wl)?wl:lt[0].dataset.l);}
  var opened={};try{opened=JSON.parse(S.get('autose.logopen')||'{}')}catch(e){}
  [].slice.call(document.querySelectorAll('details.ls')).forEach(function(d){
    if(d.dataset.id in opened)d.open=opened[d.dataset.id];
    d.addEventListener('toggle',function(){opened[d.dataset.id]=d.open;S.set('autose.logopen',JSON.stringify(opened));});});
  // the log box always opens at the bottom (newest lines)
  ls=document.querySelector('.lscroll');
  toBottom();window.addEventListener('load',toBottom);
  if(document.fonts&&document.fonts.ready)document.fonts.ready.then(toBottom);
  // scroll position survives the refresh
  var y=+S.get('autose.y')||0; if(y) window.scrollTo(0,y);
  // refresh every 10 s while the run is going 
  if(document.body.dataset.live==='1'){
    setInterval(function(){if(lp&&lp.value)return;S.set('autose.y',window.scrollY);location.reload();},10000);
  }
})();
"""

def table(head: list[str], rows: list[list[str]], num_cols=()) -> str:
    th = "".join(f'<th class="{"num" if i in num_cols else ""}">{h}</th>' for i, h in enumerate(head))
    body = "".join("<tr>" + "".join(f'<td class="{"id" if i == 0 else "num" if i in num_cols else ""}">{c}</td>'
                                    for i, c in enumerate(r)) + "</tr>" for r in rows)
    return f'<div class="tw"><table><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table></div>'


def flag(tip: str, text: str = "") -> str:
    return (f'<span class="flag{" t" if text else ""}" title="{esc(tip)}" role="img" aria-label="skipped">⚑'
            f'{(" " + esc(text)) if text else ""}</span>')


SKIP_KINDS = ["Docker problem", "No example in the report", "An earlier step was skipped", "Stopped with an error", "Other"]


def plain_reason(msg: str) -> tuple[str, str]:
    """(kind, plain sentence) for a skip message from a log or an output file."""
    m = msg.lower()
    if "imagenotfound" in m or "no such image" in m:
        return "Docker problem", "Docker does not have the test setup (image) for this bug on this computer"
    if "docker failures in a row" in m:
        return "Docker problem", "Not reached: the final check stopped after Docker failed 3 times in a row"
    if "docker" in m or "connection refused" in m or "permission denied" in m and "sock" in m:
        return "Docker problem", "Docker could not be reached (is it running?)"
    if m.startswith("crash"):
        return "Docker problem", "The test run crashed inside Docker"
    if "needs agent_report" in m or "layer 3 failed" in m:
        return "An earlier step was skipped", "Step 4 (investigate) gave nothing for this bug, so there was nothing to work from"
    if "needs repository_index" in m:
        return "An earlier step was skipped", "Steps 1 and 3 gave nothing for this bug, so there was nothing to work from"
    if "no usable trace" in m:
        return "An earlier step was skipped", "The example from step 2 did not run, so there was nothing to work from"
    if "no repository_index" in m:
        return "An earlier step was skipped", "The map from step 1 is missing for this bug"
    if "not a valid benchmark" in m:
        return "Other", "The benchmark cannot check this bug"
    return "Other", msg[:160]


def find_skips(ids: dict, span: dict, done_for, current) -> dict:
    """(bug, stage) -> (kind, plain reason, raw message) for every step this run skipped for a bug,
    from the run logs, the stages' own output files, and steps that ended without reaching a bug.
    A skip disappears as soon as that step has output for the bug (a re-run succeeded)."""
    proj_of = {i: k for k, v in ids.items() for i in v}
    skips: dict[tuple[str, str], tuple[str, str, str]] = {}
    head = re.compile(r"^=== (\w+) / (\w+)")
    line_re = re.compile(r"^([\w.-]+__[\w.-]+-\d+): (.*)$")
    for logname in ("run.log", "sweep.log"):
        lp = RUN / logname
        if not lp.exists():
            continue
        proj = stage = None
        for line in lp.read_text(encoding="utf-8", errors="replace").splitlines():
            h = head.match(line)
            if h:
                proj, stage = h.groups()
                if stage == "repo_index" and proj in ids and line.count(" / ") == 1:
                    # (bug-by-bug headers, "=== proj / step / bug", appear for every bug: not a restart)
                    # run.sh starts every project with this step: forget an earlier attempt's skips
                    for key in [key for key in skips if proj_of.get(key[0]) == proj]:
                        del skips[key]
                continue
            m = line_re.match(line.strip())
            if m and m.group(1) in proj_of:
                iid, rest = m.groups()
                if "NOT SCORED (" in rest:
                    raw = rest.split("NOT SCORED (", 1)[1].rstrip(")")
                    skips[(iid, "eval")] = (*plain_reason(raw), raw)
                elif rest.rstrip().endswith("skipped") and stage:
                    skips[(iid, "eval" if "benchmark" in rest else stage)] = (*plain_reason(rest), rest)
                elif (iid, "eval") in skips and stage == "eval" and "NOT SCORED" not in rest:
                    skips.pop((iid, "eval"), None)   # graded later in the log
            elif line.startswith("stopping:") and "Docker" in line and proj in ids:
                for iid in ids[proj]:
                    skips.setdefault((iid, "eval"), (*plain_reason(line), line))
    # what the stages wrote for each bug
    for k, bugs in ids.items():
        for iid in bugs:
            tr = load(WS / iid / "trace.json") or {}
            if tr.get("status") == "no_code":
                skips[(iid, "trace")] = ("No example in the report", "The bug report has no example code to run", "no_code")
            elif tr.get("timed_out") or tr.get("status") == "timeout":
                skips[(iid, "trace")] = ("Other", "The example took too long and was stopped", "timed out")
            for stage, fname in (("agents", "agent_report.json"), ("repro", "repro.json"), ("patch", "patch_report.json")):
                r = load(WS / iid / fname) or {}
                if r.get("status") == "error":
                    raw = str(r.get("error") or "error")
                    skips[(iid, stage)] = ("Stopped with an error", f"This step stopped with an error: {raw[:120]}", raw)
    # steps that ended without output for a bug and with no reason given
    order = [s for s, *_ in STAGES]
    for k, bugs in ids.items():
        for si, stage in enumerate(order):
            st = span.get((k, stage))
            if not st or st[1] is None or current == (k, stage):
                continue
            for iid in bugs:
                if done_for(iid, stage) or (iid, stage) in skips:
                    continue
                earlier = next((order.index(s) + 1 for s in order[:si] if (iid, s) in skips), None)
                if earlier:
                    skips[(iid, stage)] = ("An earlier step was skipped", f"Skipped because step {earlier} was skipped for this bug", "")
                elif st[2] not in (None, 0):
                    skips[(iid, stage)] = ("Stopped with an error", "This step stopped with an error before it reached this bug",
                                           f"exit code {st[2]}")
                elif stage != "trace":   # trace writes nothing when a report has no code; that is its own reason
                    skips[(iid, stage)] = ("Other", "This step finished but left nothing for this bug", "")
    return {key: v for key, v in skips.items() if not done_for(*key)}


ATTN = re.compile(r"Traceback|\w*Error:|Exception|NOT SCORED|skipped|\bfailed\b|\bfailure|crash|stopping:|timed out|"
                  r"\berror\b|not reachable|No such file|exit code [1-9]|Killed|out of memory|CUDA", re.I)
LOGS = [("run.log", "Run")]


def log_sections(path: Path, max_sections: int = 40, max_lines: int = 250) -> list[dict]:
    """The log split at its '=== project / step' headers; each line marked normal or needs attention."""
    try:
        text = path.read_text(encoding="utf-8", errors="replace").replace("\r", "\n")
    except OSError:
        return []
    sections = [{"title": "Start", "when": "", "lines": []}]
    head = re.compile(r"^=== (\w+) / (\w+)\s+\((.*)\)")
    in_tb = False
    for raw in text.splitlines():
        line = raw.rstrip()
        if not line.strip():
            continue
        h = head.match(line)
        if h:
            proj, stage, when = h.groups()
            num = next((t.split(" · ")[0] for k, _, _, t, _ in STAGES if k == stage), "")
            sections.append({"title": f"{proj} · step {num} · {NAME.get(stage, stage)}", "when": when[11:16], "lines": []})
            in_tb = False
            continue
        if line.startswith("=== "):
            sections.append({"title": line[4:].split("(")[0].strip().capitalize(), "when": "", "lines": []})
            continue
        if line.startswith("Traceback"):
            in_tb = True
        attn = in_tb or bool(ATTN.search(line))
        if in_tb and not line.startswith((" ", "Traceback")):
            in_tb = False      # the exception line ends the traceback
        sections[-1]["lines"].append((line[:400], attn))
    sections = [s for s in sections if s["lines"] or s["title"] != "Start"]
    for s in sections:
        s["attn"] = sum(a for _, a in s["lines"])
        s["cut"] = max(0, len(s["lines"]) - max_lines)
        s["lines"] = s["lines"][-max_lines:]
    return sections[-max_sections:]


def logs_panel() -> str:
    tabs, bodies = [], []
    for n, (fname, label) in enumerate(LOGS):
        secs = log_sections(RUN / fname)
        if not secs and fname != "run.log":
            continue
        total_attn = sum(s["attn"] for s in secs)
        tag = (f'<span class="lt bad">⚑ {total_attn}</span>' if total_attn else '<span class="lt ok">OK</span>') if secs else ""
        tabs.append(f'<button class="lgt" data-l="lg{n}">{esc(label)} {tag}</button>')
        parts = []
        for j, s in enumerate(secs):
            last = j >= len(secs) - 2
            state = (f'<span class="lt bad">Needs attention · {s["attn"]}</span>' if s["attn"]
                     else '<span class="lt ok">Normal</span>')
            lines = "".join(f'<div class="ll{" a" if a else ""}"><span class="lm">{"⚑" if a else "·"}</span>{esc(t)}</div>'
                            for t, a in s["lines"])
            cut = f'<div class="ll cut">… {s["cut"]} earlier lines not shown</div>' if s["cut"] else ""
            sid = f'{fname}:{j}:{s["title"]}'
            parts.append(f'<details class="ls{" att" if s["attn"] else ""}" data-id="{esc(sid)}">'
                         f'<summary><span class="lst">{esc(s["title"])}</span><span class="lw">{esc(s["when"])}</span>{state}</summary>'
                         f'<div class="lb">{cut}{lines}</div></details>')
        bodies.append(f'<div class="lgb" id="lg{n}">{"".join(parts) or "<p class=hint>(no output yet)</p>"}</div>')
    return f'''<section class="logcard" aria-label="Logs"><div class="lh"><h2>Logs</h2>
</div>
<div class="legend sm"><span><span class="lm">·</span> normal</span><span><span class="lm a">⚑</span> needs attention</span></div>
<div class="lscroll">{"".join(bodies)}</div></section>'''


def side_panel(skips: dict, ids: dict, gaps: dict) -> str:
    """Right column: a plain list of the bugs this run skipped (or an empty state), then the logs."""
    proj_of = {i: k for k, v in ids.items() for i in v}
    order = [s for s, *_ in STAGES]
    first: dict[str, tuple] = {}
    for (iid, stage), v in sorted(skips.items(), key=lambda kv: order.index(kv[0][1])):
        first.setdefault(iid, (stage, v))
    items = sorted(first.items(), key=lambda x: (list(ids).index(proj_of[x[0]]), x[0]))
    lis = "".join(f'<li><button class="goto" data-tab="p-{proj_of[iid]}">{esc(iid)}</button>'
                  f'<div class="why">{esc(NAME[st])}: {esc(why)}</div></li>' for iid, (st, (_, why, _r)) in items)
    body = f'<ul class="skl">{lis}</ul>' if items else '<p class="empty">No bugs skipped.</p>'
    return f'''<aside class="side" aria-label="Logs and skipped bugs">{logs_panel()}<div class="sidecard">
<h2>Skipped bugs{f' <span class="plain">({len(items)})</span>' if items else ""}</h2>
{body}</div></aside>'''


# every stored final-check run: label -> (model, what the run was). The live run comes first.
RUNS_SHOWN = [
    (LABEL, MODEL, "This run, all 84 bugs"),
    ("final", "qwen3:4b", "Earlier full run, 52 bugs"),
    ("l4_8b", "qwen3:8b", "Trial on 6 bugs"),
    ("l4_4b_json", "qwen3:4b", "Trial on 6 bugs"),
    ("l4_current", "qwen3:4b", "Trial on 6 bugs, later settings"),
    ("l4_ab_base", "qwen3:4b", "Settings test on 19 bugs: basic"),
    ("l4_ab_rules", "qwen3:4b", "Settings test: with extra rules"),
    ("l4_ab_sample", "qwen3:4b", "Settings test: several drafts"),
    ("l4_ab_repro", "qwen3:4b", "Settings test: with bug tests"),
]


def summary_panel(runs: dict, ids: dict, checking, live: bool, skips: dict) -> str:
    shown = [(lab, m, w) for lab, m, w in RUNS_SHOWN if lab in runs or lab == LABEL]
    shown += [(lab, "?", lab) for lab in runs if lab not in {x[0] for x in RUNS_SHOWN}]
    inst = {lab: runs.get(lab, {}).get("instances", {}) for lab, *_ in shown}

    def outcome(x):
        return "fix" if x.get("resolved") else "none" if x.get("empty") else "bad"

    # scorecard
    best = max((sum(outcome(x) == "fix" for x in inst[l].values()) / len(inst[l]) for l, *_ in shown if inst[l]), default=0)
    srows = []
    for lab, model, what in shown:
        xs = list(inst[lab].values())
        n, fx = len(xs), sum(outcome(x) == "fix" for x in xs)
        bad, none = sum(outcome(x) == "bad" for x in xs), sum(outcome(x) == "none" for x in xs)
        ver = sum(bool(x.get("verified")) for x in xs)
        ver_fx = sum(bool(x.get("verified")) and outcome(x) == "fix" for x in xs)
        rate = fx / n if n else 0
        live_tag = f' {SPIN}' if lab == LABEL and live else ""
        sk = sum(1 for (i, st) in skips if st == "eval") if lab == LABEL else None
        srows.append(f'<tr><td><b>{esc(model)}</b>{live_tag}</td><td>{esc(what)}</td><td class="num">{n}</td>'
                     f'<td class="num"><span class="y">{fx}</span></td><td class="num">{bad}</td><td class="num">{none}</td>'
                     f'<td><div class="rate"><div class="bar"><i style="width:{rate * 100:.0f}%;background:var(--ok)"></i></div>'
                     f'<span class="num{" y" if n and rate == best else ""}">{rate * 100:.0f}%</span></div></td>'
                     f'<td class="num">{ver}</td><td class="num">{f"{ver_fx} of {ver}" if ver else "—"}</td>'
                     f'<td class="num">{(flag("skipped in this run", str(sk)) if sk else "0") if sk is not None else "—"}</td></tr>')
    score = ('<div class="tw"><table><thead><tr><th>AI model</th><th>Which run</th><th class="num">Bugs tried</th>'
             '<th class="num">Fixed</th><th class="num">Not fixed</th><th class="num">No fix made</th><th>Share fixed</th>'
             '<th class="num">Fixes that passed their own tests</th><th class="num">…and really were fixed</th><th class="num">Skipped</th></tr></thead><tbody>'
             + "".join(srows) + "</tbody></table></div>")

    # fixed per project
    prow = []
    for lab, model, what in shown:
        cells = []
        for k, repo in PROJECTS:
            xs = [inst[lab][i] for i in ids[k] if i in inst[lab]]
            cells.append(f'<td class="num">{sum(outcome(x) == "fix" for x in xs)} of {len(xs)}</td>' if xs
                         else f'<td class="num">{NA}</td>')
        prow.append(f'<tr><td><b>{esc(model)}</b></td><td>{esc(what)}</td>{"".join(cells)}</tr>')
    per_proj = ('<div class="tw"><table><thead><tr><th>AI model</th><th>Which run</th>'
                + "".join(f'<th class="num">{esc(r)} fixed</th>' for _, r in PROJECTS) + '</tr></thead><tbody>'
                + "".join(prow) + "</tbody></table></div>")

    # the grid: one row per bug, one column per run
    label = {"fix": "Fixed", "bad": "Not fixed", "none": "No fix"}
    head = "".join(f'<th class="c">{esc(m)}<br><span class="na" style="font-weight:500">{esc(w)}</span></th>' for _, m, w in shown)
    grows = []
    for k, repo in PROJECTS:
        grows.append(f'<tr class="grp"><td colspan="{len(shown) + 2}">{esc(repo)}</td></tr>')
        for i in ids[k]:
            cells, fixed_by = [], 0
            for lab, *_ in shown:
                x = inst[lab].get(i)
                if x:
                    o = outcome(x)
                    fixed_by += o == "fix"
                    cells.append(f'<td class="g {o}">{label[o]}</td>')
                elif lab == LABEL and checking(i):
                    cells.append(f'<td class="g c">{SPIN}</td>')
                elif lab == LABEL and (i, "eval") in skips:
                    cells.append(f'<td class="g skip">{flag(skips[(i, "eval")][1], "Skipped")}</td>')
                else:
                    cells.append('<td class="g"></td>')
            fb = f'<span class="y">{fixed_by}</span>' if fixed_by else '<span class="na">0</span>'
            grows.append(f'<tr><td class="id">{esc(i)}</td>{"".join(cells)}<td class="num">{fb}</td></tr>')
    grid = (f'<div class="tw" style="max-height:80vh"><table class="grid"><thead><tr><th>Bug</th>{head}'
            f'<th class="num">Models that fixed it</th></tr></thead><tbody>{"".join(grows)}</tbody></table></div>')

    return f'''<div class="panel" id="p-summary" role="tabpanel">
<section class="card"><h2>How each AI model did</h2>
 <p class="d">Every run so far that went all the way to the final check. A bug counts as fixed only when the project's own hidden tests agree. “Passed their own tests” means the fix passed the tests the pipeline wrote for itself in step 5, which is a hint, not proof.</p>
 {score}</section>
<section class="card"><h2>Fixed, project by project</h2>
 <p class="d">How many bugs each run fixed in each project, out of the bugs it tried there.</p>
 {per_proj}</section>
<section class="card"><h2>Every bug against every model</h2>
 <p class="d">One line per bug, one column per run. An empty box means that run did not try the bug.</p>
 <div class="legend"><span><span class="sw fix"></span> Fixed</span><span><span class="sw bad"></span> Not fixed</span>
  <span><span class="sw none"></span> No fix made</span><span>{flag("skipped in this run", "Skipped")}</span><span><span class="sw"></span> Not tried</span><span>{SPIN} being checked now</span></div>
 {grid}</section>
</div>'''


def build() -> tuple[str, bool]:
    now = time.time()
    ev = events()
    alive = running()
    ids = {k: [l for l in (RUN / f"ids_{k}.txt").read_text().split() if l] for k, _ in PROJECTS}
    proj_of = {i: k for k, v in ids.items() for i in v}
    l4 = load(RES / "layer4_eval.json", {}) or {}
    live = l4.get("runs", {}).get(LABEL, {}).get("instances", {})
    prev = l4.get("runs", {}).get(PREV, {}).get("instances", {})
    L1, TR, L2, L3, FL = by_id("layer1"), by_id("trace"), by_id("layer2"), by_id("layer3"), by_id("failure")
    scored_on = {n: time.strftime("%a %H:%M", time.localtime((SCORES / f"{n}_eval.json").stat().st_mtime))
                 for n in ("layer1", "trace", "layer2", "layer3", "failure") if (SCORES / f"{n}_eval.json").exists()}

    span: dict[tuple[str, str], list] = {}
    # bug-by-bug mode (run.sh --bugwise): step events carry "bug". A step's record then adds up its
    # time over the bugs ([first start, end, worst exit code, seconds busy]) and only ends with the project.
    open_bug: dict[tuple[str, str], tuple[str, float]] = {}   # step running right now -> (bug, since)
    bugwise: set[str] = set()
    for e in ev:
        key = (e["project"], e["stage"])
        if e["event"] == "start" and e["stage"] == "project":
            # a project (re)starts: only this attempt's steps count, so an earlier attempt's
            # finished steps are not shown as "done but left nothing" (flask redo, 27 Nov)
            for k in [k for k in span if k[0] == e["project"]]:
                del span[k]
            bugwise.discard(e["project"])
            open_bug = {k: v for k, v in open_bug.items() if k[0] != e["project"]}
        if e.get("bug"):
            bugwise.add(e["project"])
            agg = span.setdefault(key, [e["t"], None, None, 0.0])
            if len(agg) < 4:            # an earlier step-by-step record of the same step
                agg[:] = [e["t"], None, None, 0.0]
            if e["event"] == "start":
                open_bug[key] = (e["bug"], e["t"])
            else:
                agg[3] += e["t"] - open_bug.pop(key, (None, e["t"]))[1]
                if e.get("rc") not in (None, 0):
                    agg[2] = e.get("rc")
            continue
        if e["event"] == "end" and e["stage"] == "project" and e["project"] in bugwise:
            for k, v in span.items():
                if k[0] == e["project"] and len(v) == 4 and v[1] is None:
                    v[1] = e["t"]
                    v[2] = v[2] or 0
        if e["event"] == "start":
            span[key] = [e["t"], None, None]
        elif e["event"] == "end" and key in span:
            span[key][1], span[key][2] = e["t"], e.get("rc")
    run_start = next((e["t"] for e in reversed(ev) if e["stage"] == "run" and e["event"] == "start"), None)
    first_start = next((e["t"] for e in ev if e["stage"] == "run" and e["event"] == "start"), None)
    run_end = next((e["t"] for e in ev if e["stage"] == "run" and e["event"] == "end"), None)
    finished = run_end is not None
    current = next(((p, s) for (p, s), v in reversed(list(span.items())) if v[1] is None and s not in ("project", "run")), None)
    if current and current[0] in bugwise:
        # bug-by-bug: the step that is running is the one with an open bug event
        current = next(reversed(list(open_bug)), None)
    if not alive:
        current = None
    state = "finished" if finished else "not started" if not ev else "in progress" if alive else "stopped"
    is_live = state == "in progress"

    def done_for(iid: str, stage: str) -> bool:
        fname = dict((k, f) for k, _, f, *_ in STAGES)[stage]
        return iid in live if stage == "eval" else (WS / iid / fname).exists()

    def working_on(proj: str, stage: str) -> str | None:
        """the bug the running stage is on: the first one without output (they go in order)."""
        if current != (proj, stage):
            return None
        if (proj, stage) in open_bug:
            return open_bug[(proj, stage)][0]
        return next((i for i in ids[proj] if not done_for(i, stage)), None)

    def busy(st) -> float | None:
        """seconds a step has worked: wall time, or in bug-by-bug mode its time summed over the bugs."""
        if not st:
            return None
        if len(st) == 4:
            return st[3] + sum(now - t for k, (_, t) in open_bug.items() if span.get(k) is st)
        return (st[1] or now) - st[0]

    skips = find_skips(ids, span, done_for, current)
    not_scored = {i for (i, s) in skips if s == "eval"}

    def flag_for(iid: str, stage: str, text: str = "") -> str | None:
        sk = skips.get((iid, stage))
        return flag(sk[1], text) if sk else None

    per_bug: dict[str, list[float]] = {}
    for (p, s), st in span.items():
        t0, t1 = st[0], st[1]
        if len(st) == 4 or not (t1 and s in GUESS and ids.get(p) and t1 - t0 > 1):
            continue
        per_bug.setdefault(s, []).append((t1 - t0) / len(ids[p]))
    rate = {s: sum(v) / len(v) for s, v in per_bug.items()}
    for (p, s), st in span.items():   # bug-by-bug steps: seconds per finished bug so far
        if len(st) == 4 and s in GUESS:
            n = sum(done_for(i, s) for i in ids.get(p, []))
            if n and st[3] > 0:
                rate[s] = st[3] / n
    if current and len(span.get(current, [])) == 3:
        p, s = current
        n = sum(done_for(i, s) for i in ids[p])
        if n:
            rate[s] = (now - span[(p, s)][0]) / n

    total_units = done_units = 0
    eta = 0.0
    tot_res = tot_eval = tot_ver = 0
    tabs, panels = [], []
    for key, repo in PROJECTS:
        bugs = ids[key]
        pspan = span.get((key, "project"))
        pstate = "done" if pspan and pspan[1] else "active" if pspan and alive else "waiting"
        ptime = (pspan[1] or now) - pspan[0] if pspan else None

        # stage progress for this project
        srows = []
        for skey, sname, _, title, desc in STAGES:
            n = sum(done_for(i, skey) for i in bugs)
            total_units += len(bugs)
            done_units += n
            st = span.get((key, skey))
            if not (st and st[1]):
                eta += (len(bugs) - n) * rate.get(skey, GUESS[skey])
            dur = busy(st)
            rc = st[2] if st and st[1] else None
            if current == (key, skey):
                status = f'<span class="st">{SPIN} working</span>'
            elif st and len(st) == 4 and st[1] is None:
                status = '<span class="st"><span class="dot"></span> bug by bug</span>'
            elif st and st[1]:
                status = ('<span class="pill bad">stopped with an error</span>' if rc not in (None, 0)
                          else '<span class="st"><span class="check">✓</span> done</span>')
            elif st:
                status = '<span class="pill bad">interrupted</span>'
            else:
                status = '<span class="st"><span class="dot"></span> waiting</span>'
            p100 = 100 * n / len(bugs) if bugs else 0
            srows.append([esc(title.split(" · ", 1)[1]), f'<span class="na">{esc(desc.split(". ")[0])}.</span>',
                          f'<div class="bar"><i style="width:{p100:.0f}%"></i></div>', f"{n} of {len(bugs)}",
                          fmt(dur) if dur is not None else "—", status])
        stage_tbl = (f'<div class="tw"><table><thead><tr><th>Step</th><th>What it does</th><th style="width:16%">Progress</th>'
                     f'<th class="num">Bugs done</th><th class="num">Time</th><th>Status</th></tr></thead><tbody>'
                     + "".join(f'<tr><td><b>{r[0]}</b></td><td class="wrap">{r[1]}</td><td>{r[2]}</td><td class="num">{r[3]}</td>'
                               f'<td class="num">{r[4]}</td><td>{r[5]}</td></tr>' for r in srows) + "</tbody></table></div>")

        def live_mark(iid: str, stage: str) -> str:
            if done_for(iid, stage):
                return '<span class="check" title="done in this run">✓</span>'
            if working_on(key, stage) == iid:
                return SPIN
            return flag_for(iid, stage) or '<span class="dot" title="not reached yet in this run"></span>'

        def unscored(what: str) -> list[str]:
            return [flag(f"Not scored yet: this run's scores are added every 15 minutes while it runs, and once more at the end ({what})", "not scored yet")]

        # bug-by-bug overview
        orow = []
        res = ver = ev_n = 0
        for i in bugs:
            l1, tr, l2, l3, fl = L1.get(i, {}), TR.get(i, {}), L2.get(i, {}), L3.get(i, {}), FL.get(i, {})
            sc, pv = live.get(i), prev.get(i)
            pr = load(WS / i / "patch_report.json", {}) or {}
            ver += bool(pr.get("verified"))
            g = l1.get("gold", {})
            map_c = yn(g.get("files_in_index") == g.get("py_files"), "found", "missing") if g.get("py_files") else NA
            if tr.get("status") == "no_code":
                ex_c = '<span class="na">no example</span>'
            elif tr and tr.get("has_gold"):
                ex_c = yn(tr.get("executed"), "touched it", "missed it")
            else:
                ex_c = NA
            sl_c = rank(l2.get("metrics", {}).get("fused", {}).get("files", {}).get("mrr")) if l2 else NA
            s3 = (l3.get("strict") or {}).get("agent_primary") or {}
            inv_c = yn(s3.get("entity_hit"), "right function", "wrong function") if l3 else NA
            f4 = fl.get("l4", {})
            fix_c = (yn(f4.get("patch_on_gold"), "right place", "wrong place") if f4 else NA)
            if sc:
                ev_n += 1
                res += bool(sc.get("resolved"))
                fin = ('<span class="pill ok">Fixed</span>' if sc.get("resolved") else
                       '<span class="pill">No fix made</span>' if sc.get("empty") else '<span class="pill bad">Not fixed</span>')
            elif working_on(key, "eval") == i:
                fin = SPIN
            elif (i, "eval") in skips:
                fin = flag_for(i, "eval", "Skipped")
            else:
                fin = '<span class="dot" title="not checked yet in this run"></span>'
            pfin = (NA if not pv else '<span class="pill ok">Fixed</span>' if pv.get("resolved") else
                    '<span class="pill">No fix made</span>' if pv.get("empty") else '<span class="pill bad">Not fixed</span>')
            loss = fl.get("first_loss")
            where = esc(LOSS.get(loss, loss or "")) + (f'<span class="na">: {esc(WHY.get(fl.get("why"), fl.get("why")))}</span>'
                                                         if fl.get("why") else "") if loss else NA
            prog = "".join(live_mark(i, s) + " " for s, *_ in STAGES)
            orow.append([esc(i), f'<span class="st">{prog}</span>', map_c, ex_c, sl_c, inv_c, fix_c, fin, pfin, where])
        tot_res += res
        tot_eval += ev_n
        tot_ver += ver
        overview = ('<div class="tw"><table><thead><tr><th>Bug</th><th>This run, step by step</th><th>1 · Map: file to fix</th>'
                    '<th>2 · Example</th><th class="num">3 · Shortlist: place of right file</th><th>4 · Investigate</th>'
                    '<th>6 · Fix written in</th><th>7 · Result, this run</th><th>7 · Result, earlier run</th>'
                    '<th>Where this run went wrong</th></tr></thead><tbody>'
                    + "".join("<tr>" + "".join(f'<td class="{"id" if j == 0 else "num" if j == 4 else "wrap" if j == 9 else ""}">{c}</td>'
                                               for j, c in enumerate(r)) + "</tr>" for r in orow) + "</tbody></table></div>")

        # one detailed table per step
        detail = []
        for skey, sname, _, title, desc in STAGES:
            rows, src = [], ""
            if skey == "repo_index":
                head = ["Bug", "This run", "Files read", "Pieces of code found", "Found every piece?", "Tests linked to their code",
                        "File that needs fixing is on the map", "Lines to fix that sit inside known code", "Time to build", "Size of the map"]
                for i in bugs:
                    r = L1.get(i)
                    if not r:
                        rows.append([esc(i), live_mark(i, skey)] + unscored(skey) + [NA] * 7)
                        continue
                    c, e, t, g = r["cost"], r["entities"], r["tests"], r["gold"]
                    rows.append([esc(i), live_mark(i, skey), f'{c["files"]:,}', f'{c["entities"]:,}',
                                 f'<span class="{"y" if e["recall"] >= .999 else "n"}">{pct(e["recall"])}</span>',
                                 frac(t["tagged"], t["p2p_total"]),
                                 frac(g["files_in_index"], g["py_files"]) if g["py_files"] else '<span class="na">fix only adds new files</span>',
                                 frac(g["lines_in_entity"], g["lines"]) if g["lines"] else NA,
                                 fmt(c["build_seconds"]), f'{c["mb"]:.1f} MB'])
                src = f"This run's scores, last scored ({scored_on.get('layer1', '—')})."
                nums = (2, 3, 4, 5, 6, 7, 8, 9)
            elif skey == "trace":
                head = ["Bug", "This run", "What happened", "Lines from the report that ran", "Parts of the project used",
                        "Parts used only by the example", "Touched the code that needed fixing?",
                        "…among the parts only the example used?", "Was it where the error showed up?", "Touched the right file?"]
                for i in bugs:
                    r = TR.get(i)
                    if not r:
                        rows.append([esc(i), live_mark(i, skey)] + unscored(skey) + [NA] * 7)
                        continue
                    what = {"ran": "Ran", "no_code": "No example in the report", "timeout": "Took too long"}.get(r["status"], r["status"])
                    if r.get("timed_out"):
                        what = "Took too long"
                    g = r.get("has_gold")
                    rows.append([esc(i), live_mark(i, skey), esc(what), frac(r.get("ok_statements"), r.get("statements")),
                                 f'{r.get("n_executed", 0):,}', f'{r.get("n_new", 0):,}'] +
                                ([yn(r.get("executed")), yn(r.get("new")), yn(r.get("frame")), yn(r.get("file"))] if g
                                 else ['<span class="na">nothing to compare</span>'] + [NA] * 3))
                src = f"This run's scores, last scored ({scored_on.get('trace', '—')})."
                nums = (3, 4, 5)
            elif skey == "retrieval":
                head = ["Bug", "This run", "Place of the right file", "Right file at the very top?", "Right file in the top 5?",
                        "Right file in the top 10?", "Right class in the top 10?", "Right function in the top 10?",
                        "Place of the right file using word-matching only", "Time"]
                for i in bugs:
                    r = L2.get(i)
                    if not r:
                        rows.append([esc(i), live_mark(i, skey)] + unscored(skey) + [NA] * 7)
                        continue
                    m = r["metrics"]["fused"]
                    gc = r.get("gold_counts", {})
                    rows.append([esc(i), live_mark(i, skey), rank(m["files"]["mrr"]), yn(m["files"]["hit@1"]),
                                 yn(m["files"]["hit@5"]), yn(m["files"]["hit@10"]),
                                 yn(m["classes"]["hit@10"]) if gc.get("classes") else '<span class="na">no class involved</span>',
                                 yn(m["entities"]["hit@10"]) if gc.get("entities") else NA,
                                 rank(r["metrics"].get("fused_no_embedding", {}).get("files", {}).get("mrr")), fmt(r.get("seconds"))])
                src = (f"This run's scores, last scored ({scored_on.get('layer2', '—')}). "
                       "#1 is the top of the list.")
                nums = (2, 8, 9)
            elif skey == "agents":
                head = ["Bug", "This run", "Finished?", "Named the right function?", "Named the right file?",
                        "Share of its picks that were right", "Was the shortlist's #1 already right?", "Look-ups made",
                        "Text read (thousand word-pieces)", "Text written (thousand word-pieces)", "Time"]
                for i in bugs:
                    r = L3.get(i)
                    if not r:
                        rows.append([esc(i), live_mark(i, skey)] + unscored(skey) + [NA] * 8)
                        continue
                    s = r.get("strict") or {}
                    a, top1 = s.get("agent_primary") or {}, s.get("layer2_top1") or {}
                    rows.append([esc(i), live_mark(i, skey), yn(r["status"] == "ok", "Yes", "Error"), yn(a.get("entity_hit")),
                                 yn(a.get("file_hit")), pct((s.get("agent") or {}).get("entity_precision")),
                                 yn(top1.get("entity_hit")), str(r.get("tool_calls", "—")),
                                 f'{r.get("tokens_in", 0) / 1000:.1f}', f'{r.get("tokens_out", 0) / 1000:.1f}', fmt(r.get("seconds"))])
                src = f"This run's scores, last scored ({scored_on.get('layer3', '—')})."
                nums = (5, 7, 8, 9, 10)
            elif skey == "repro":
                head = ["Bug", "This run", "Outcome", "Tests kept", "Tests thrown out", "Attempts", "Time"]
                for i in bugs:
                    r = load(WS / i / "repro.json")
                    if not r:
                        rows.append([esc(i), live_mark(i, skey)] + [flag_for(i, skey, 'Skipped') or NA] + [NA] * 4)
                        continue
                    kept, rej = r.get("kept") or [], r.get("rejected") or []
                    out = {"ok": '<span class="y">Wrote a test that shows the bug</span>',
                           "none_kept": '<span class="n">No usable test</span>',
                           "error": '<span class="n">Stopped with an error</span>'}.get(r.get("status"), esc(r.get("status")))
                    rows.append([esc(i), live_mark(i, skey), out, str(len(kept) if isinstance(kept, list) else kept),
                                 str(len(rej) if isinstance(rej, list) else rej), str(r.get("rounds", "—")), fmt(r.get("seconds"))])
                src = "From this run only: this step has no separate scoring yet."
                nums = (3, 4, 5, 6)
            elif skey == "patch":
                head = ["Bug", "This run", "Outcome, this run", "Passed its own tests, this run", "Drafts written",
                        "Drafts that changed the right place", "Final fix in the right function?", "Final fix in the right file?",
                        "Compared with the real fix", "Passed its own tests (scored)"]
                for i in bugs:
                    r = load(WS / i / "patch_report.json") or {}
                    f4, vg = (FL.get(i) or {}).get("l4") or {}, (FL.get(i) or {}).get("vs_gold") or {}
                    out = ({"patched": '<span class="y">Wrote a fix</span>', "no_patch": '<span class="n">No fix kept</span>',
                            "no_targets": '<span class="n">Nothing to change</span>',
                            "error": '<span class="n">Stopped with an error</span>'}.get(r.get("status"), esc(r.get("status")))
                           if r else (SPIN if working_on(key, skey) == i else flag_for(i, skey, 'Skipped') or NA))
                    rows.append([esc(i), live_mark(i, skey), out, yn(r.get("verified")) if r else NA,
                                 str(f4["candidates"]) if f4 else NA,
                                 frac(f4.get("candidates_on_gold"), f4.get("candidates"), False) if f4 else NA,
                                 yn(f4.get("patch_on_gold")) if f4 else NA, yn(f4.get("patch_on_gold_file")) if f4 else NA,
                                 esc(VS_GOLD.get(vg.get("kind"), vg.get("kind") or "")) or NA, yn(f4.get("verified")) if f4 else NA])
                src = f"“This run” columns are live. The other columns are this run's scores (last scored {scored_on.get('failure', '—')})."
                nums = (4, 5)
            else:
                head = ["Bug", "Result, this run", "Bug's tests now passing", "Other tests still passing", "Time",
                        "Result, earlier run", "Bug's tests (earlier)", "Other tests (earlier)", "Where this run went wrong"]
                for i in bugs:
                    sc, pv, fl = live.get(i), prev.get(i), FL.get(i) or {}

                    def res_pill(x):
                        if not x:
                            return NA
                        return ('<span class="pill ok">Fixed</span>' if x.get("resolved") else
                                '<span class="pill">No fix made</span>' if x.get("empty") else '<span class="pill bad">Not fixed</span>')
                    now_c = res_pill(sc) if sc else (SPIN if working_on(key, "eval") == i else
                                                     flag_for(i, "eval", "Skipped") or '<span class="dot"></span>')
                    loss = fl.get("first_loss")
                    where = (esc(LOSS.get(loss, loss)) + (f'<span class="na">: {esc(WHY.get(fl.get("why"), fl.get("why")))}</span>'
                                                         if fl.get("why") else "")) if loss else NA
                    rows.append([esc(i), now_c, ftests(sc.get("f2p")) if sc else NA, ftests(sc.get("p2p")) if sc else NA,
                                 fmt(sc.get("seconds")) if sc else NA, res_pill(pv), ftests(pv.get("f2p")) if pv else NA,
                                 ftests(pv.get("p2p")) if pv else NA, where])
                src = f"“This run” is live. The earlier full run is shown next to it for comparison."
                nums = (2, 3, 4, 6, 7)
            detail.append(f'<section class="card"><h2>{esc(title)}</h2><p class="d">{esc(desc)}</p>'
                          f'<p class="src">{esc(src)}</p>{table(head, rows, nums)}</section>')

        spin_tab = SPIN if pstate == "active" else '<span class="check">✓</span>' if pstate == "done" else ""
        nsk = len({i for (i, _) in skips if i in bugs})
        badge = f'<small class="fl" title="{nsk} bug(s) skipped a step">⚑ {nsk}</small>' if nsk else ""
        tabs.append(f'<button class="tab" role="tab" data-p="p-{key}">{spin_tab}{esc(repo)}<small>{len(bugs)} bugs</small>{badge}</button>')
        pv_res = sum(bool((prev.get(i) or {}).get("resolved")) for i in bugs)
        pv_n = sum(i in prev for i in bugs)
        panels.append(f'''<div class="panel" id="p-{key}" role="tabpanel">
<section class="card"><h2>{esc(repo)}: how far along</h2>
 <p class="d">Each bug goes through seven steps, one step at a time for all of this project's bugs.</p>
 <div class="kpis"><div><b>{len(bugs)}</b><span>bugs</span></div><div><b>{fmt(ptime)}</b><span>time so far</span></div>
  <div><b>{res} of {ev_n}</b><span>fixed, this run (of those checked)</span></div>
  <div><b>{ver}</b><span>fixes that passed their own tests, this run</span></div>
  <div><b>{pv_res} of {pv_n}</b><span>fixed in the earlier run</span></div></div></section>
<section class="card"><h2>Bug by bug: the whole picture</h2>
 <p class="d">One line per bug. Each column is the short answer from one step. The detailed tables for each step are further down.</p>
 <div class="legend"><span><span class="check">✓</span> done in this run</span><span>{SPIN} working on it now</span>
  <span><span class="dot"></span> not reached yet</span><span>{flag("skipped")} skipped (hover for why)</span><span><span class="y">green</span> went right</span><span><span class="n">red</span> went wrong</span></div>
 {overview}</section>
{"".join(detail)}
</div>''')

    tabs.insert(0, '<button class="tab" role="tab" data-p="p-summary">Summary<small>all models</small></button>')
    panels.insert(0, summary_panel(l4.get("runs", {}), ids, lambda i: working_on(proj_of[i], "eval") == i, is_live, skips))

    all_ids = [i for v in ids.values() for i in v]
    gaps = {NAME[s]: [i for i in all_ids if i not in d] for s, d in (("repo_index", L1), ("trace", TR), ("retrieval", L2), ("agents", L3))}
    # fix rate before (earlier full run) and after (this run), on the bugs both have checked
    both = [i for i in live if i in prev]
    b_fx, a_fx = sum(bool(prev[i].get("resolved")) for i in both), sum(bool(live[i].get("resolved")) for i in both)
    if both:
        b_r, a_r = 100 * b_fx / len(both), 100 * a_fx / len(both)
        cls = "y" if a_r > b_r else "n" if a_r < b_r else "na"
        arrow = "▲" if a_r > b_r else "▼" if a_r < b_r else "="
        fix_tile = (f'<span class="na">{b_r:.0f}%</span> → <span class="{cls}">{a_r:.0f}%</span>'
                    f' <small class="{cls}" style="font-size:13px">{arrow} {abs(a_r - b_r):.0f} pts</small>')
        fix_sub = f"fix rate, before → after · same {len(both)} bugs: {b_fx} → {a_fx} fixed"
    else:
        fix_tile, fix_sub = "—", "fix rate, before → after (no bug checked by both runs yet)"
    elapsed = ((run_end or now) - first_start) if first_start else None
    pct_all = 100 * done_units / total_units if total_units else 0
    eta_txt = (f"{fmt(eta)}", f"around {time.strftime('%a %H:%M', time.localtime(now + eta))}") if is_live else ("—", "")
    cur_txt = f"{current[0]} · {NAME[current[1]]}" if current else "—"
    tail = "\n".join(esc(l[:240]) for l in log_tail())
    gpu_txt, model_txt = gpu_info()
    total_bugs = sum(len(v) for v in ids.values())
    status_tile = {"in progress": f"{SPIN} {esc(cur_txt)}", "finished": '<span class="check">✓</span> finished',
                   "stopped": '<span class="n">stopped</span>', "not started": '<span class="na">not started</span>'}[state]
    active = next((f"p-{k}" for k, _ in PROJECTS if current and current[0] == k), f"p-{PROJECTS[0][0]}")

    page = f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>ReproAgent evaluation</title>
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=DM+Sans:opsz,wght@9..40,400;9..40,500;9..40,600;9..40,700&display=swap">
<style>{CSS}</style></head>
<body data-live="{1 if is_live else 0}" data-active="{active}"><div class="wrap">
<h1>ReproAgent evaluation <button class="relock" id="relock" type="button">Show IN USE note</button></h1>
<div class="sub">AI model {MODEL} · settings {PROFILE} · updated {time.strftime('%H:%M:%S')}{" · refreshes every 10 s" if is_live else ""}</div>
<div class="top">
 <div class="tile"><b>{status_tile}</b><span class="l">run status</span></div>
 <div class="tile"><b>{fmt(elapsed)}</b><span class="l">total time{" (started " + time.strftime('%a %H:%M', time.localtime(first_start)) + ")" if first_start else ""}</span></div>
 <div class="tile"><b>{eta_txt[0]}</b><span class="l">estimated time left{" · " + eta_txt[1] if eta_txt[1] else ""}</span></div>
 <div class="tile"><b>{tot_res} of {tot_eval}</b><span class="l">bugs fixed, of those checked ({total_bugs} bugs in all)</span></div>
 <div class="tile"><b>{fix_tile}</b><span class="l">{fix_sub}<br>before = earlier run (qwen3:4b) · after = this run ({MODEL})</span></div>
 <div class="tile"><b>{tot_ver}</b><span class="l">fixes that passed their own tests</span></div>
 <div class="tile"><b>{esc(gpu_txt)}</b><span class="l">graphics card (GPU)</span></div>
 <div class="tile"><b style="font-size:14px">{esc(model_txt)}</b><span class="l">where the AI model is running</span></div>
</div>

<div class="overall"><div class="bar"><i style="width:{pct_all:.1f}%"></i></div>
 <div class="meta"><span>Overall <b>{pct_all:.0f}%</b> ({done_units} of {total_units} bug-steps)</span><span>Now <b>{esc(cur_txt)}</b></span>
 <span>Projects done <b>{sum(1 for k, _ in PROJECTS if span.get((k, "project"), [0, None])[1])} of {len(PROJECTS)}</b></span></div></div>
<div class="layout"><main class="main">
<div class="tabs" role="tablist">{"".join(tabs)}</div>
{"".join(panels)}
</main>
{side_panel(skips, ids, gaps)}</div>
<p class="sub" style="margin-top:14px">The time left is worked out from how fast each step has gone so far (rough guesses until a step has run). Steps that use the AI model vary a lot from bug to bug.</p>
</div>
{LOCK}
<script>{JS}</script></body></html>'''
    return page, finished or (bool(ev) and not alive)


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
