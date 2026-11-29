import { useEffect, useMemo, useRef, useState, type ReactNode } from "react"
import {
  ArrowLeft, Bug, Check, ChevronDown, Code2, FileSearch, FlaskConical, Hammer, Package, Play, Search, Server, Sparkles,
  Square, Terminal, Trash2, Wand2, X, Zap,
} from "lucide-react"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Mark } from "@/components/dashboard"
import { Markdown } from "@/components/ask"
import { Confetti } from "@/components/reactions"
import { Spinner } from "@/components/live"
import { dur } from "@/lib/format"
import { cn } from "@/lib/utils"

/* "Live demo" page: pick a bug, press Run, and watch the pipeline find and fix it, as a chat between the bug report
   and the pipeline. Served by runs/demo/demo_server.py, which runs the real steps in a scratch folder and streams
   every step, tool call and result; this page polls it once a second. */

interface DemoBug { id: string; project: string; title: string; report: string; saved: string | null; ready: boolean }
interface Ev { seq: number; t: number; type: string; [k: string]: any } // eslint-disable-line @typescript-eslint/no-explicit-any

const SERVED = location.protocol.startsWith("http")
const CMD = `sg docker -c ".venv/bin/python runs/demo/demo_server.py"`
const STEP_ICON: Record<string, typeof Bug> = {
  image: Package, repo_index: FileSearch, trace: Terminal, retrieval: Search, agents: Bug, patch: Hammer, eval: FlaskConical, cleanup: Trash2,
}
const STEPS: [string, string, string][] = [
  ["image", "Get environment", "The bug's own Docker image with the project at the buggy version"],
  ["repo_index", "Index the code", "Every file, class and function, and how they call each other"],
  ["trace", "Run the bug report", "Run the report's own code to see the bug happen"],
  ["retrieval", "Search the code", "Find the code the report points to"],
  ["agents", "Locate the bug", "An agent reads the code and pins down the cause"],
  ["patch", "Write and test a fix", "The fixer edits the code and checks it with its own self-test"],
  ["eval", "Official grading", "The project's hidden tests decide: fixed or not"],
  ["cleanup", "Clean up", "Remove what was downloaded"],
]
const WHY: Record<string, string> = { mentions: "named in the report", bm25: "matching words", embedding: "similar meaning", trace: "ran in the report" }
const TOOL_SAY: Record<string, (a: any) => string> = { // eslint-disable-line @typescript-eslint/no-explicit-any
  get_code: (a) => `Reading ${short(a?.node)}`,
  get_file_context: (a) => `Reading ${a?.file?.split("/").pop()} lines ${a?.start_line}–${a?.end_line}`,
  search_codebase: (a) => `Searching the code for “${a?.pattern}”`,
  get_subgraph: (a) => `Looking at what calls ${short(a?.node)} and what it calls`,
  get_outline: (a) => `Skimming the outline of ${a?.file?.split("/").pop() ?? "a file"}`,
}
const FIX_SAY: Record<string, string> = {
  view_code: "Looks at the code", state_cause: "States the cause", replace: "Edits the code", write_function: "Rewrites a function",
  run_check: "Runs its self-test", submit: "Hands in the fix",
}
const OUTCOME: Record<string, [string, "ok" | "bad" | "warn" | "quiet"]> = {
  edit_applied: ["edit applied", "ok"], edit_error: ["edit failed", "bad"], edit_noop: ["changed nothing", "warn"],
  edit_refused_no_cause: ["refused: cause first", "warn"], edit_refused_large: ["refused: too large", "warn"],
  cause_recorded: ["cause noted", "ok"], cause_rejected: ["cause rejected", "warn"], cause_repeat: ["same cause again", "quiet"],
  check_ran: ["self-test ran", "ok"], check_nothing_new: ["nothing new to test", "quiet"], check_no_change_yet: ["no change yet", "quiet"],
  submitted: ["handed in", "ok"], submit_refused: ["hand-in refused", "warn"], view: ["read", "quiet"], view_repeat: ["read again", "quiet"],
  view_in_prompt: ["already shown", "quiet"], view_unknown: ["not found", "warn"],
}
const VERDICT: Record<string, [string, "ok" | "bad" | "warn" | "quiet"]> = {
  confirmed: ["self-test: fixed", "ok"], partial: ["self-test: partly fixed", "warn"], not_fixed: ["self-test: not fixed", "bad"],
  inconclusive: ["self-test: can't tell", "quiet"],
}
function short(id?: string) { if (!id) return "some code"; const [, s] = id.split(":"); return s ? `${s}` : id.split("/").pop() ?? id }

/* ---------------- data ---------------- */
function useDemo() {
  const [bugs, setBugs] = useState<DemoBug[] | null>(null)
  const [events, setEvents] = useState<Ev[]>([])
  const [bug, setBug] = useState<string | null>(null)
  const [running, setRunning] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const since = useRef(0)
  useEffect(() => {
    if (!SERVED) return
    fetch("/api/demo/bugs").then((r) => r.json()).then((j) => setBugs(j.bugs)).catch(() => setErr("The demo server is not answering."))
  }, [])
  useEffect(() => {
    if (!SERVED) return
    let live = true, timer = 0
    const tick = async () => {
      try {
        const j = await (await fetch(`/api/demo/events?since=${since.current}`)).json()
        if (!live) return
        if (j.bug !== bug && j.bug) { setBug(j.bug) }
        if (j.events.length) {
          if (j.events[0].seq === 0) setEvents(j.events)
          else setEvents((e) => [...e, ...j.events])
          since.current = j.events[j.events.length - 1].seq + 1
        }
        setRunning(j.running)
        setErr(null)
      } catch { if (live) setErr("Lost the demo server. Is it still running?") }
      if (live) timer = window.setTimeout(tick, 1000)
    }
    tick()
    return () => { live = false; clearTimeout(timer) }
  }, [bug])
  const start = async (id: string) => {
    const r = await fetch("/api/demo/start", { method: "POST", body: JSON.stringify({ id }) })
    const j = await r.json()
    if (!r.ok) { setErr(j.error); return }
    since.current = 0
    setEvents([])
    setBug(id)
    setRunning(true)
  }
  const stop = () => fetch("/api/demo/stop", { method: "POST", body: "{}" })
  return { bugs, events, bug, running, err, start, stop, setBug }
}

/* ---------------- picking a bug ---------------- */
function Picker({ bugs, onRun, busy }: { bugs: DemoBug[]; onRun: (id: string) => void; busy: boolean }) {
  const [q, setQ] = useState("")
  const [proj, setProj] = useState("all")
  const [readyOnly, setReadyOnly] = useState(true)
  const [sel, setSel] = useState<string | null>(null)
  const projects = useMemo(() => [...new Set(bugs.map((b) => b.project))].sort(), [bugs])
  const picks = useMemo(() => bugs.filter((b) => b.ready && b.saved === "fixed").slice(0, 3), [bugs])
  const list = bugs.filter((b) => (proj === "all" || b.project === proj) && (!readyOnly || b.ready)
    && (!q || (b.id + " " + b.title).toLowerCase().includes(q.toLowerCase())))
  const chosen = bugs.find((b) => b.id === sel) ?? null
  return (
    <div className="flex flex-col gap-4">
      <Card className="dark relative overflow-hidden bg-canvas text-pearl">
        <CardContent className="relative flex flex-col gap-5 p-7 sm:p-9">
          <div className="flex items-center gap-3"><Mark className="size-8" /><Badge variant="cur" className="bg-[rgba(156,180,232,0.2)] text-pearl">Live · qwen3:14b</Badge></div>
          <div>
            <h2 className="text-[30px] font-[480] leading-[1.15] tracking-[0.005em] sm:text-[36px]">Watch it find and fix a bug, live</h2>
            <p className="mt-3 max-w-[640px] text-[15.5px] leading-[1.6] text-silver">
              Pick one of the 300 bugs. The pipeline starts from nothing: it runs the bug report, searches the code, reasons about the
              cause, writes a fix, tests it, and finally the project's hidden tests say whether it worked. Every step and every tool call appears below as it happens.
            </p>
          </div>
          {picks.length > 0 && (
            <div className="flex flex-col gap-2">
              <span className="text-[12px] font-[480] tracking-[0.04em] text-silver uppercase">Good first demos · ready now, fixed in the 300-bug run</span>
              <div className="grid gap-2 md:grid-cols-3">
                {picks.map((b) => (
                  <button key={b.id} type="button" disabled={busy} onClick={() => onRun(b.id)}
                    className="glass group flex flex-col gap-1.5 rounded-[14px] p-4 text-left transition-colors duration-300 hover:bg-[rgba(175,178,206,0.2)] disabled:opacity-50">
                    <span className="flex items-center gap-2 font-mono text-[12.5px] text-silver">{b.id.split("__")[1]}<Play className="ml-auto size-4 text-pearl opacity-60 group-hover:opacity-100" /></span>
                    <span className="line-clamp-2 text-[14.5px] leading-[1.4] text-pearl">{b.title}</span>
                  </button>
                ))}
              </div>
            </div>
          )}
        </CardContent>
      </Card>

      <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)]">
        <Card className="overflow-hidden p-0">
          <div className="flex flex-col gap-3 border-b border-border p-4">
            <div className="flex items-center gap-2 rounded-[26px] border border-border bg-white px-4 focus-within:border-[rgba(82,102,235,0.5)]">
              <Search className="size-4 text-subdued" />
              <label htmlFor="demo-q" className="sr-only">Search bugs</label>
              <input id="demo-q" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search by id or title…" className="h-10 flex-1 bg-transparent text-[15px] outline-none placeholder:text-subdued" />
            </div>
            <div className="flex flex-wrap items-center gap-1.5">
              {["all", ...projects].map((p) => (
                <button key={p} type="button" onClick={() => setProj(p)}
                  className={cn("rounded-full px-3 py-1.5 text-[13px] transition-colors", proj === p ? "bg-blue text-white" : "bg-paper text-subdued hover:text-ink")}>{p === "all" ? "All projects" : p}</button>
              ))}
              <label className="ml-auto inline-flex cursor-pointer items-center gap-2 text-[13px] text-subdued">
                <input type="checkbox" checked={readyOnly} onChange={(e) => setReadyOnly(e.target.checked)} className="accent-[var(--m-blue)]" />
                <Zap className="size-3.5" />Ready now only
              </label>
            </div>
          </div>
          <div className="max-h-[560px] overflow-y-auto">
            {list.length === 0 && <p className="p-6 text-center text-[14px] text-subdued">No bugs match.</p>}
            {list.map((b) => (
              <button key={b.id} type="button" onClick={() => setSel(b.id)} aria-pressed={sel === b.id}
                className={cn("flex w-full items-start gap-3 border-b border-border px-4 py-3 text-left transition-colors last:border-0",
                  sel === b.id ? "bg-[rgba(82,102,235,0.07)]" : "hover:bg-paper/60")}>
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2 font-mono text-[12.5px] text-subdued">{b.id}{b.ready && <Zap className="size-3.5 text-blue" aria-label="ready now" />}</div>
                  <div className="mt-0.5 line-clamp-2 text-[14px] leading-[1.4] text-ink">{b.title}</div>
                </div>
                <SavedBadge s={b.saved} />
              </button>
            ))}
          </div>
        </Card>

        <Card className="xl:sticky xl:top-[88px]">
          {chosen ? (
            <>
              <CardHeader>
                <div className="flex items-center gap-2 font-mono text-[13px] text-subdued">{chosen.id}<SavedBadge s={chosen.saved} /></div>
                <CardTitle className="text-[20px] leading-[1.3]">{chosen.title}</CardTitle>
                <CardDescription>{chosen.ready ? "Its environment is on this computer: starts right away." : "Its environment is downloaded first: a few extra minutes."}</CardDescription>
              </CardHeader>
              <CardContent className="flex flex-col gap-4">
                <div className="max-h-[340px] overflow-y-auto rounded-[12px] bg-paper/70 p-4 text-[13.5px] leading-[1.6] whitespace-pre-wrap text-ink">{chosen.report}</div>
                <Button disabled={busy} onClick={() => onRun(chosen.id)} className="h-12 text-[16px]"><Play className="fill-current" />Run live demo</Button>
                <p className="text-center text-[12.5px] text-subdued">Usually 2–6 minutes. Runs in its own folder: the saved results are not touched.</p>
              </CardContent>
            </>
          ) : (
            <CardContent className="flex flex-col items-center gap-3 p-10 text-center">
              <div className="flex size-12 items-center justify-center rounded-full bg-paper"><Bug className="size-5 text-blue" /></div>
              <p className="text-[16px] font-[480] text-ink">Choose a bug to see its report</p>
              <p className="max-w-[340px] text-[14px] text-subdued">The <Zap className="inline size-3.5 text-blue" /> ones start right away. The badge shows how the 300-bug run did on it.</p>
            </CardContent>
          )}
        </Card>
      </div>
    </div>
  )
}

function SavedBadge({ s }: { s: string | null }) {
  if (!s) return null
  return s === "fixed" ? <Badge variant="ok" className="shrink-0"><Check className="size-3.5" />fixed before</Badge>
    : s === "not graded" ? <Badge variant="quiet" className="shrink-0">not graded</Badge>
    : <Badge variant="quiet" className="shrink-0">{s === "no_patch" ? "no fix before" : "not fixed before"}</Badge>
}

/* ---------------- the live transcript ---------------- */
function Msg({ icon: Icon, title, state, secs, children, sub }: { icon: typeof Bug; title: string; state: string; secs?: number; sub?: string; children?: ReactNode }) {
  return (
    <div className="m-pop flex gap-3" style={{ animation: "m-pop .35s ease-out" }}>
      <div className={cn("mt-0.5 flex size-9 shrink-0 items-center justify-center rounded-full",
        state === "start" ? "bg-blue text-white" : state === "fail" ? "bg-bad-bg text-bad" : "dark bg-canvas text-pearl")}>
        <Icon className="size-[17px]" />
      </div>
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-baseline gap-x-2.5 gap-y-0.5">
          <span className="text-[15.5px] font-[480] text-ink">{title}</span>
          {sub && <span className="text-[13px] text-subdued">{sub}</span>}
          <span className="ml-auto inline-flex items-center gap-1.5 text-[12.5px] tabular-nums text-subdued">
            {state === "start" ? <><Spinner className="size-3.5 text-blue" />working…</> : state === "fail" ? <><X className="size-3.5 text-bad" />failed</>
              : state === "stopped" ? "stopped" : <><Check className="size-3.5 text-ok" />{secs != null ? dur(secs) : ""}</>}
          </span>
        </div>
        {children && <div className="mt-2 flex flex-col gap-2.5 rounded-[16px] rounded-tl-[6px] border border-border bg-white p-4 text-[14.5px] leading-[1.55] text-ink shadow-[0_0_3px_rgba(28,28,35,0.06)]">{children}</div>}
      </div>
    </div>
  )
}

function Fold({ label, children, open = false }: { label: string; children: ReactNode; open?: boolean }) {
  const [o, setO] = useState(open)
  return (
    <div>
      <button type="button" onClick={() => setO(!o)} aria-expanded={o} className="inline-flex items-center gap-1.5 text-[13px] font-[480] text-blue hover:text-blue-hover">
        <ChevronDown className={cn("size-4 transition-transform", o && "rotate-180")} />{label}
      </button>
      {o && <div className="mt-2">{children}</div>}
    </div>
  )
}

function Code({ text, diff = false }: { text: string; diff?: boolean }) {
  return (
    <pre className="max-h-[420px] overflow-auto rounded-[10px] bg-canvas p-3.5 font-mono text-[12.5px] leading-[1.6] text-pearl">
      {text.split("\n").map((l, i) => (
        <div key={i} className={cn(diff && l.startsWith("+") && !l.startsWith("+++") && "bg-[rgba(143,216,173,0.14)] text-[#b9ecc9]",
          diff && l.startsWith("-") && !l.startsWith("---") && "bg-[rgba(242,162,155,0.14)] text-[#f6c3bd]",
          diff && l.startsWith("@@") && "text-[#9fb0ff]")}>{l || " "}</div>
      ))}
    </pre>
  )
}

function Activity({ items }: { items: ReactNode[] }) {
  return (
    <ol className="relative flex flex-col gap-2 border-l-2 border-[rgba(82,102,235,0.18)] pl-4">
      {items.map((x, i) => <li key={i} className="m-pop relative text-[14px] leading-[1.5]" style={{ animation: "m-pop .3s ease-out" }}>
        <span className="absolute top-[8px] -left-[21px] size-2 rounded-full bg-chart-2" />{x}</li>)}
    </ol>
  )
}

function StageBody({ k, evs, result }: { k: string; evs: Ev[]; result: any }) { // eslint-disable-line @typescript-eslint/no-explicit-any
  const lines = evs.filter((e) => e.type === "line").map((e) => e.text as string)
  if (k === "image" || k === "cleanup") return lines.length ? <p className="text-[14px] text-subdued">{lines[lines.length - 1]}</p> : null
  if (k === "repo_index") {
    if (!result) return <p className="text-[14px] text-subdued">Reading every file of the project… big projects take a minute or two.</p>
    return <p>Mapped <b className="font-[520]">{result.files.toLocaleString()}</b> files, <b className="font-[520]">{result.classes.toLocaleString()}</b> classes and <b className="font-[520]">{result.functions.toLocaleString()}</b> functions.</p>
  }
  if (k === "trace") {
    if (!result) return null
    const rep = result.status === "ran" && result.errors.length > 0
    return <>
      {rep ? <div className="flex items-start gap-2.5 rounded-[12px] bg-bad-bg p-3 text-bad"><Bug className="mt-0.5 size-4 shrink-0" />
        <div><b className="font-[520]">Bug reproduced.</b> The report's code fails here, just as reported:
          {result.errors.map((e: string, i: number) => <div key={i} className="mt-1 font-mono text-[12.5px] break-words">{e}</div>)}</div></div>
        : <p className="text-subdued">The report's code ran ({result.ok ?? 0} of {result.statements ?? 0} lines without an error){result.status !== "ran" ? `: ${result.status}` : ""}. Nothing crashed, so the next steps work from the report's words.</p>}
      {result.frames?.length > 0 && <p className="text-[13.5px] text-subdued">It passed through {result.frames.map((f: string) => short(f)).slice(0, 4).join(", ")}.</p>}
      {result.code && <Fold label="The code that was run"><Code text={result.code} /></Fold>}
    </>
  }
  if (k === "retrieval") {
    if (!result) return null
    return <>
      <p>Most likely places, best first:</p>
      <ol className="flex flex-col gap-1.5">
        {result.top.map((t: { id: string; why: string[] }, i: number) => (
          <li key={t.id} className="flex flex-wrap items-center gap-2"><span className="w-5 text-right text-[13px] tabular-nums text-subdued">{i + 1}</span>
            <code className="rounded-[6px] bg-paper px-1.5 py-0.5 font-mono text-[12.5px]">{t.id}</code>
            {t.why.map((w) => <span key={w} className="text-[12px] text-subdued">· {WHY[w] ?? w}</span>)}</li>
        ))}
      </ol>
    </>
  }
  if (k === "agents") {
    const acts = evs.filter((e) => e.type === "agent_tool" || e.type === "agent_say")
    const items = acts.map((e) => e.type === "agent_tool"
      ? <span className="text-subdued"><Code2 className="mr-1.5 inline size-3.5 text-blue" />{(TOOL_SAY[e.tool] ?? ((a: unknown) => `${e.tool} ${JSON.stringify(a)}`))(e.args)}</span>
      : <AgentThought text={e.text} stage={e.stage_name} />)
    return <>
      {items.length ? <Activity items={items} /> : !result && <p className="text-[14px] text-subdued">Thinking about where to start…</p>}
      {result && (result.primary ? <div className="flex items-start gap-2.5 rounded-[12px] bg-[rgba(82,102,235,0.08)] p-3">
        <Sparkles className="mt-0.5 size-4 shrink-0 text-blue" />
        <div><b className="font-[520]">Bug located:</b> <code className="font-mono text-[13px]">{short(result.primary)}</code> in <code className="font-mono text-[13px]">{result.files?.[0] ?? result.primary.split(":")[0]}</code>
          {result.edit?.length > 0 && <div className="mt-1 text-[13.5px] text-subdued">To change: {result.edit.map(short).join(", ")}</div>}</div>
      </div> : <p className="text-subdued">It could not settle on a location.</p>)}
      {result?.analysis && <Fold label="Its diagnosis" open><div className="rounded-[12px] bg-paper/60 p-3.5 text-[14px]"><Markdown text={result.analysis} /></div></Fold>}
    </>
  }
  if (k === "patch") {
    const plan = lines.find((l) => l.trim().startsWith("plan:"))
    const turns = evs.filter((e) => e.type === "fix")
    return <>
      {plan && <p><b className="font-[520]">Plan.</b> {plan.trim().replace(/^plan: \d+ step\(s\): /, "")}</p>}
      {turns.length > 0 && <Activity items={turns.map((e) => <FixStep e={e} />)} />}
      {!result && turns.length === 0 && <p className="text-[14px] text-subdued">Reading the located code and planning the change…</p>}
      {result && <>
        <div className="flex flex-wrap items-center gap-2">
          {result.verdict && <Badge variant={VERDICT[result.verdict]?.[1] ?? "quiet"}>{VERDICT[result.verdict]?.[0] ?? result.verdict}</Badge>}
          <span className="text-[13.5px] text-subdued">{result.diff ? "The change it hands in:" : "It did not hand in a change."}</span>
        </div>
        {result.diff && <Code text={result.diff} diff />}
      </>}
    </>
  }
  if (k === "eval") {
    if (!result) return <p className="text-[14px] text-subdued">Running the project's hidden tests on the fixed code…</p>
    if (!result.graded) return <p className="text-subdued">Not graded: even the official fix fails some of this bug's tests here.</p>
    if (result.empty) return <p className="text-subdued">No change was handed in, so there is nothing to grade.</p>
    const [a, b] = (result.f2p || "0/0").split("/"), [c, d] = (result.p2p || "0/0").split("/")
    return <div className={cn("flex items-start gap-3 rounded-[14px] p-4", result.resolved ? "bg-ok-bg" : "bg-bad-bg")}>
      {result.resolved ? <Check className="mt-0.5 size-5 shrink-0 text-ok" /> : <X className="mt-0.5 size-5 shrink-0 text-bad" />}
      <div>
        <div className={cn("text-[18px] font-[520]", result.resolved ? "text-ok" : "text-bad")}>{result.resolved ? "Officially fixed" : "Not fixed"}</div>
        <div className="mt-1 text-[14px] text-ink">Tests that show the bug: <b className="font-[520] tabular-nums">{a} of {b}</b> pass · other tests: <b className="font-[520] tabular-nums">{c} of {d}</b> still pass</div>
      </div>
    </div>
  }
  return null
}

function AgentThought({ text, stage }: { text: string; stage?: string }) {
  const t = text.replace(/^CHECKPOINT \d DONE\s*/i, "").trim()
  if (t.startsWith("{")) {
    try {
      const j = JSON.parse(t)
      if (j.ranked) return <span className="text-subdued">Ranks the suspects: {j.ranked.slice(0, 3).map(short).join(" › ")}</span>
      if (j.edit) return <span className="text-subdued">Decides what to edit: {j.edit.map(short).join(", ")}</span>
      if (j.Title) return <span className="text-subdued">Reviewer rewrites the report: “{j.Title}”</span>
    } catch { /* fall through */ }
  }
  const label = stage === "reviewer" ? "Reviewer" : stage === "cp5" ? "Root cause" : "Thinks"
  return <div className="rounded-[12px] bg-paper/60 px-3 py-2 text-[13.5px] leading-[1.55]">
    <span className="mr-1.5 text-[12px] font-[520] tracking-[0.03em] text-blue uppercase">{label}</span>
    <span className="whitespace-pre-wrap">{t.length > 420 ? t.slice(0, 420) + "…" : t}</span></div>
}

function FixStep({ e }: { e: Ev }) {
  const [label, v] = OUTCOME[e.outcome] ?? [e.outcome ?? "", "quiet"]
  const a = e.args || {}
  return <div className="flex flex-col gap-1.5">
    <div className="flex flex-wrap items-center gap-2">
      <span className="text-[12px] tabular-nums text-subdued">turn {Number(e.turn) + 1}/{e.of}</span>
      <span className="font-[480]">{e.no_tool ? "Thinks without acting" : FIX_SAY[e.tool] ?? e.tool}</span>
      {a.function && <code className="rounded-[6px] bg-paper px-1.5 py-0.5 font-mono text-[12px]">{a.function}</code>}
      {e.outcome && <Badge variant={v}>{label}</Badge>}
    </div>
    {e.tool === "state_cause" && <div className="grid gap-1 rounded-[10px] bg-paper/60 p-2.5 text-[13px] sm:grid-cols-[auto_1fr] sm:gap-x-3">
      {a.observed && <><span className="text-subdued">Seen</span><span>{a.observed}</span></>}
      {a.expected && <><span className="text-subdued">Should be</span><span>{a.expected}</span></>}
      {a.cause && <><span className="text-subdued">Cause</span><span>{a.cause}</span></>}
    </div>}
    {(e.tool === "replace") && a.old != null && <Code diff text={[...String(a.old).split("\n").map((l: string) => "-" + l), ...String(a.new ?? "").split("\n").map((l: string) => "+" + l)].join("\n")} />}
    {e.tool === "write_function" && a.code && <Fold label="The new function"><Code text={String(a.code)} /></Fold>}
    {e.tool === "run_check" && e.result && <div className={cn("rounded-[10px] p-2.5 text-[13px] whitespace-pre-wrap",
      e.check?.confirmed ? "bg-ok-bg text-ok" : "bg-paper/60 text-ink")}>{String(e.result).slice(0, 700)}</div>}
  </div>
}

function Tracker({ events, running, onStop, onNew }: { events: Ev[]; running: boolean; onStop: () => void; onNew: () => void }) {
  const st: Record<string, Ev> = {}
  for (const e of events) if (e.type === "stage") st[e.key] = e
  const t0 = events[0]?.t, tEnd = events.find((e) => e.type === "end")?.t
  const [, force] = useState(0)
  useEffect(() => { if (!running) return; const id = setInterval(() => force((n) => n + 1), 1000); return () => clearInterval(id) }, [running])
  const total = t0 ? (tEnd ?? Date.now() / 1000) - t0 : 0
  return (
    <Card className="dark bg-canvas text-pearl xl:sticky xl:top-[88px]">
      <CardContent className="flex flex-col gap-5 p-5">
        <div>
          <div className="text-[12.5px] text-silver">{running ? "Running" : "Finished"} · elapsed</div>
          <div className="mt-1 text-[34px] font-[480] leading-none tabular-nums">{dur(total)}</div>
        </div>
        <ol className="flex flex-col">
          {STEPS.map(([k, name], i) => {
            const e = st[k], s = e?.state ?? "todo"
            const Icon = STEP_ICON[k]
            return <li key={k} className="flex gap-3">
              <div className="flex flex-col items-center">
                <span className={cn("flex size-7 items-center justify-center rounded-full border text-[12px]",
                  s === "done" ? "border-transparent bg-[rgba(143,216,173,0.16)] text-[#8fd8ad]" : s === "start" ? "border-transparent bg-blue text-white"
                    : s === "fail" ? "border-transparent bg-bad-bg text-bad" : "border-border text-silver")}>
                  {s === "done" ? <Check className="size-3.5" /> : s === "start" ? <Spinner className="size-3.5" /> : s === "fail" ? <X className="size-3.5" /> : <Icon className="size-3.5" />}
                </span>
                {i < STEPS.length - 1 && <span className={cn("my-0.5 w-px flex-1 min-h-3", s === "done" ? "bg-[rgba(143,216,173,0.4)]" : "bg-border")} />}
              </div>
              <div className="flex flex-1 items-start justify-between gap-2 pb-3">
                <span className={cn("text-[14px] leading-7", s === "todo" ? "text-silver" : "text-pearl")}>{name}</span>
                <span className="text-[12.5px] leading-7 tabular-nums text-silver">{e?.secs != null ? dur(e.secs) : s === "start" ? "…" : ""}</span>
              </div>
            </li>
          })}
        </ol>
        {running ? <Button variant="glass" onClick={onStop}><Square className="fill-current" />Stop the demo</Button>
          : <Button onClick={onNew}><Wand2 />Try another bug</Button>}
      </CardContent>
    </Card>
  )
}

function Transcript({ bug, events, running, onStop, onNew }: { bug: DemoBug | undefined; events: Ev[]; running: boolean; onStop: () => void; onNew: () => void }) {
  const end = useRef<HTMLDivElement>(null)
  const [follow, setFollow] = useState(true)
  useEffect(() => {
    const on = () => setFollow(window.innerHeight + window.scrollY >= document.body.scrollHeight - 160)
    window.addEventListener("scroll", on, { passive: true })
    return () => window.removeEventListener("scroll", on)
  }, [])
  useEffect(() => { if (follow && running) end.current?.scrollIntoView({ block: "end", behavior: "smooth" }) }, [events.length, follow, running])
  const fin = events.find((e) => e.type === "end")
  const stages: { key: string; name: string; state: string; secs?: number }[] = []
  const by: Record<string, Ev[]> = {}, res: Record<string, unknown> = {}
  for (const e of events) {
    if (e.type === "stage") {
      const s = stages.find((x) => x.key === e.key)
      if (s) Object.assign(s, { state: e.state, secs: e.secs }); else stages.push({ key: e.key, name: e.name, state: e.state })
    } else if (e.type === "result") res[e.stage] = e.data
    else {
      const k = e.stage ?? (e.type === "fix" ? "patch" : e.type.startsWith("agent") ? "agents" : "")
      ;(by[k] ||= []).push(e)
    }
  }
  return (
    <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,1fr)_300px]">
      <div className="flex min-w-0 flex-col gap-5">
        <button type="button" onClick={onNew} disabled={running} className="inline-flex w-fit items-center gap-1.5 text-[13.5px] text-subdued hover:text-ink disabled:opacity-40"><ArrowLeft className="size-4" />All bugs</button>
        {/* the bug report: the "question" */}
        <div className="flex justify-end">
          <div className="max-w-[min(680px,92%)] rounded-[20px] rounded-br-[6px] bg-blue px-5 py-4 text-white">
            <div className="flex items-center gap-2 font-mono text-[12.5px] text-[rgba(255,255,255,0.75)]"><Bug className="size-3.5" />Bug report · {bug?.id ?? ""}</div>
            <div className="mt-1.5 text-[16.5px] font-[480] leading-[1.35]">{bug?.title}</div>
            {bug?.report && <Fold label="Read the full report"><div className="max-h-[300px] overflow-y-auto rounded-[12px] bg-[rgba(255,255,255,0.12)] p-3 text-[13.5px] leading-[1.55] whitespace-pre-wrap">{bug.report}</div></Fold>}
          </div>
        </div>
        {stages.map((s) => (
          <Msg key={s.key} icon={STEP_ICON[s.key] ?? Bug} title={s.name} state={s.state} secs={s.secs}
            sub={STEPS.find(([k]) => k === s.key)?.[2]}>
            <StageBody k={s.key} evs={by[s.key] ?? []} result={res[s.key]} />
          </Msg>
        ))}
        {running && stages.length === 0 && <Msg icon={Server} title="Setting up" state="start" />}
        {fin && <Finale fin={fin} />}
        <div ref={end} />
      </div>
      <Tracker events={events} running={running} onStop={onStop} onNew={onNew} />
    </div>
  )
}

function Finale({ fin }: { fin: Ev }) {
  const good = fin.resolved
  return (
    <div className={cn("relative overflow-hidden rounded-[16px] p-6 text-center", good ? "dark bg-canvas text-pearl" : "bg-white border border-border")}>
      {good && <Confetti origin={{ x: 0.5, y: 0.35 }} ms={4200} />}
      <div className={cn("mx-auto flex size-12 items-center justify-center rounded-full", good ? "bg-[rgba(143,216,173,0.16)] text-[#8fd8ad]" : "bg-paper text-subdued")}>
        {good ? <Check className="size-6" /> : fin.stopped ? <Square className="size-5" /> : <X className="size-6" />}
      </div>
      <div className="mt-3 text-[24px] font-[480]">{good ? "Bug found and fixed" : fin.stopped ? "Demo stopped" : fin.error ? "The demo hit a problem" : fin.graded ? "Found, but not fixed this time" : "Finished"}</div>
      <p className={cn("mx-auto mt-1.5 max-w-[520px] text-[14.5px]", good ? "text-silver" : "text-subdued")}>
        {good ? "The project's own hidden tests pass with the fix the pipeline wrote, from the bug report alone."
          : fin.error ? String(fin.error) : fin.stopped ? "Nothing was graded." : "The hidden tests did not all pass. The steps above show where it went wrong."}
      </p>
    </div>
  )
}

/* ---------------- page ---------------- */
export function DemoPage() {
  const { bugs, events, bug, running, err, start, stop, setBug } = useDemo()
  if (!SERVED) return <OfflineDemo />
  const showRun = bug && events.length > 0
  return (
    <div className="flex flex-col gap-4">
      {err && <div role="alert" className="rounded-[12px] bg-bad-bg px-4 py-3 text-[14px] text-bad">{err}</div>}
      {!bugs ? <Card className="flex items-center justify-center gap-3 p-12 text-subdued"><Spinner />Loading the bugs…</Card>
        : showRun ? <Transcript bug={bugs.find((b) => b.id === bug)} events={events} running={running} onStop={stop}
          onNew={() => { if (!running) { setBug(null); window.scrollTo({ top: 0 }) } }} />
          : <Picker bugs={bugs} onRun={(id) => { start(id); window.scrollTo({ top: 0 }) }} busy={running} />}
    </div>
  )
}

function OfflineDemo() {
  const [done, setDone] = useState(false)
  return (
    <Card className="dark overflow-hidden bg-canvas text-pearl">
      <CardContent className="flex flex-col gap-5 p-8">
        <div className="flex size-11 items-center justify-center rounded-full bg-[rgba(156,180,232,0.2)]"><Server className="size-5" /></div>
        <div>
          <h2 className="text-[26px] font-[480] leading-tight">Start the demo server to run a live demo</h2>
          <p className="mt-2 max-w-[640px] text-[15px] leading-[1.6] text-silver">This page was opened as a file. A live demo runs the real pipeline on this computer, so it needs the small demo server. Run this from the project folder:</p>
        </div>
        <div className="glass grid h-12 max-w-[640px] grid-cols-[1fr_auto] items-center gap-3 rounded-[32px] pr-[3px] pl-5">
          <code className="truncate font-mono text-[13px] text-pearl">{CMD}</code>
          <Button onClick={() => navigator.clipboard?.writeText(CMD).then(() => { setDone(true); setTimeout(() => setDone(false), 1400) })}>{done ? <><Check />Copied</> : "Copy"}</Button>
        </div>
        <p className="text-[14px] text-silver">Then open <b className="font-[480] text-pearl">http://127.0.0.1:8770/#demo</b>.</p>
      </CardContent>
    </Card>
  )
}
