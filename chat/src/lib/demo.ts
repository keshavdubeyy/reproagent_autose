import { useEffect, useRef, useState } from "react"

/* The chat's data: the demo server's API (runs/demo/demo_server.py) and how its events read in plain words.
     GET  /api/demo/bugs          the 300 bugs (+ whether live runs work on this machine)
     GET  /api/demo/replay?id=    a saved run of one bug, as events (runs/demo/explain.py)
     POST /api/demo/start {id}    a live run (GPU machine only); then poll GET /api/demo/events?since=n
     POST /api/demo/stop */

export type Lost = "fixed" | "locate-file" | "locate-function" | "no-patch" | "wrong-change" | "ungraded" | null
export type Bug = { id: string; project: string; title: string; report: string; ready: boolean; lost: Lost; recorded: boolean }
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export type Ev = { seq: number; type: string; [k: string]: any }
export type Mode = "replay" | "live"
export type Tone = "ok" | "bad" | "warn" | "info" | "skip" | ""

export const store = {
  get: (k: string) => { try { return localStorage.getItem(k) } catch { return null } },
  set: (k: string, v: string) => { try { localStorage.setItem(k, v) } catch { /* private mode */ } },
}

export const fmt = (s: number | null | undefined): string => {
  if (s == null || !isFinite(s)) return ""
  s = Math.round(s)
  if (s < 60) return `${s} s`
  const m = Math.floor(s / 60), r = s % 60
  if (m < 60) return r ? `${m} min ${r} s` : `${m} min`
  return `${Math.floor(m / 60)} h ${m % 60} min`
}
export const short = (id?: string) => (id ? id.split(":").pop() ?? id : "?")
export const firstLine = (s?: unknown) => String(s ?? "").split("\n").find((l) => l.trim())?.trim() ?? ""
export const TICK: Record<string, string> = { ok: "✓", bad: "✕", warn: "!", info: "•", skip: "–", unknown: "?" }

export const LOST: Record<string, [string, Tone]> = {
  fixed: ["Fixed", "ok"], "locate-file": ["Lost at Locate · wrong file", "bad"], "locate-function": ["Lost at Locate · wrong function", "bad"],
  "no-patch": ["Lost at Fix · no change", "bad"], "wrong-change": ["Lost at Fix · wrong change", "bad"], ungraded: ["Not graded", "warn"],
}

/* ---------------- the five steps shown in the chat, and the pipeline stages inside each ---------------- */

export type StepState = "done" | "active" | "todo" | "fail" | "skip"
/* The five questions the chat answers, in order, and the pipeline stages behind each. */
export const STEPS: { title: string; short: string; idle: string; stages: string[] }[] = [
  { title: "Can it open the project?", short: "Set up", idle: "Gets the project at the buggy version and maps its code.", stages: ["image", "repo_index"] },
  { title: "Can it see the bug happen?", short: "Reproduce", idle: "Runs the code from the report in a sandbox.", stages: ["trace"] },
  { title: "Where in the code is the bug?", short: "Locate", idle: "Searches the code and reads it to pin down the cause.", stages: ["retrieval", "agents"] },
  { title: "What is the fix, and does it work?", short: "Fix", idle: "Edits only the located code and tests each change.", stages: ["patch"] },
  { title: "Do the project's own hidden tests pass?", short: "Grade", idle: "The project's hidden tests decide: fixed or not.", stages: ["eval", "cleanup"] },
]
const STAGE_NOW: Record<string, string> = {
  image: "Getting the project at the buggy version", repo_index: "Mapping every file, class and function",
  trace: "Running the report's code to see the bug", retrieval: "Searching the code for the places the report points to",
  agents: "Reading the code to pin down the cause", patch: "Writing a fix and testing it", eval: "Running the project's hidden tests",
  cleanup: "Cleaning up",
}
const AGENT_STAGE: Record<string, string> = {
  cp1: "identifying the bug", choose_primary: "choosing the main suspect", cp23: "reading around it",
  cp4: "proposing a fix, then challenging it", choose_edit: "choosing what the fix may edit", cp5: "final analysis",
  report: "writing its report", reviewer: "re-checking the draft", location: "pinning down the locations",
}
export const stepOf = (stage?: string) => Math.max(0, STEPS.findIndex((s) => s.stages.includes(stage ?? "")))

/** One row in a step's details. */
export type Row = { title: string; body: string; tone: Tone; diff?: string; text?: string; file?: string }

const TOOL_NAME: Record<string, (a: any) => [string, string]> = { // eslint-disable-line @typescript-eslint/no-explicit-any
  get_code: (a) => ["Read", short(a?.node)],
  get_file_context: (a) => ["Read", `${a?.file?.split("/").pop()} lines ${a?.start_line}–${a?.end_line}`],
  search_codebase: (a) => ["Search", `“${a?.pattern}”`],
  get_subgraph: (a) => ["Callers", `what calls ${short(a?.node)}`],
  get_outline: (a) => ["Outline", a?.file?.split("/").pop() ?? ""],
}

function resultRow(stage: string, r: any): Row | null { // eslint-disable-line @typescript-eslint/no-explicit-any
  if (!r) return null
  if (stage === "repo_index") return { title: "Mapped", body: `${r.files?.toLocaleString()} files, ${r.classes?.toLocaleString()} classes, ${r.functions?.toLocaleString()} functions.`, tone: "ok" }
  if (stage === "trace") {
    if (r.errors?.length) return { title: "Bug seen", body: `The report's code fails here, as reported: ${r.errors[0]}`, tone: "ok", text: r.errors.join("\n") }
    if (r.status === "no_code" || r.statements === 0) return { title: "No code", body: "The report has no code that can be run, so it works from the report's words alone.", tone: "warn" }
    if (r.status === "ran") return { title: "Not seen", body: `Ran ${r.statements} line${r.statements === 1 ? "" : "s"} of the report's code; none showed the bug.`, tone: "warn" }
    return { title: "Ran", body: `Ran the report's code (${r.statements ?? "?"} lines).`, tone: "" }
  }
  if (stage === "retrieval") return { title: "Suspects", body: `Most likely places: ${(r.top ?? []).slice(0, 4).map((t: { id: string }) => short(t.id)).join(", ")}`, tone: "" }
  if (stage === "agents") return r.primary
    ? { title: "Located", body: `The bug is in ${short(r.primary)} (${r.primary.split(":")[0]}).${r.edit?.length ? ` The fix may edit ${r.edit.map(short).join(", ")}.` : ""}`, tone: "info", text: r.analysis }
    : { title: "Not located", body: "The locator could not settle on a location.", tone: "bad" }
  if (stage === "patch") {
    const v: Record<string, [string, Tone]> = { confirmed: ["its self-test says it is fixed", "ok"], partial: ["its self-test says partly fixed", "warn"],
      not_fixed: ["its self-test says not fixed", "bad"], inconclusive: ["its self-test could not tell", "warn"] }
    const [vt, tone] = v[r.verdict] ?? ["", ""]
    return r.diff ? { title: "Handed in", body: `A change${vt ? `; ${vt}` : ""}.`, tone: tone || "ok", diff: r.diff } : { title: "No change", body: "No change was handed in.", tone: "bad" }
  }
  if (stage === "eval") {
    if (!r.graded) return { title: "Not graded", body: "Even the official fix fails some hidden tests on this machine.", tone: "warn" }
    if (r.empty) return { title: "Nothing to grade", body: "No change was handed in.", tone: "bad" }
    const [a, b] = String(r.f2p ?? "0/0").split("/"), [c, d] = String(r.p2p ?? "0/0").split("/")
    return { title: r.resolved ? "Pass" : "Fail", body: `${a} of ${b} hidden tests that show the bug pass; ${c} of ${d} other tests still pass.`, tone: r.resolved ? "ok" : "bad" }
  }
  return null
}

function fixRow(e: Ev): Row | null {
  const a = e.args || {}, fn = a.function ? String(a.function) : "the code", res = String(e.result ?? "")
  if (e.no_tool || e.outcome === "nudged") return { title: "Nudged", body: "It answered without a tool; it was sent back to its tools.", tone: "warn" }
  switch (e.tool) {
    case "view_code": return { title: "Read", body: e.outcome === "view_unknown" ? firstLine(res) : fn, tone: e.outcome === "view_unknown" ? "warn" : "" }
    case "state_cause": return {
      title: e.outcome === "cause_rejected" ? "Cause sent back" : "Cause", tone: e.outcome === "cause_rejected" ? "warn" : "info",
      body: a.cause ? String(a.cause) : firstLine(res),
      text: [a.observed && `Sees: ${a.observed}`, a.expected && `Should be: ${a.expected}`, a.cause && `Because: ${a.cause}`, e.outcome === "cause_rejected" && `Sent back: ${firstLine(res)}`].filter(Boolean).join("\n"),
    }
    case "replace": case "write_function": {
      const ok = e.outcome === "edit_applied"
      const body = ok ? `Changed ${fn}.${a.justification ? ` Why: ${a.justification}` : ""}`
        : e.outcome === "edit_refused_no_cause" ? "Refused: no edit before a cause is stated."
        : e.outcome === "edit_refused_large" ? "Refused: it rewrites over half the function without a reason."
        : e.outcome === "edit_noop" ? "The edit changed nothing." : `Rejected: ${firstLine(res).replace(/^Error:\s*/, "")}`
      const diff = e.tool === "replace" && a.old != null
        ? [...String(a.old).split("\n").map((l) => "-" + l), ...String(a.new ?? "").split("\n").map((l) => "+" + l)].join("\n")
        : a.code ? String(a.code).split("\n").map((l) => "+" + l).join("\n") : undefined
      return { title: "Edit", body, tone: ok ? "ok" : e.outcome?.startsWith("edit_refused") ? "warn" : "bad", diff }
    }
    case "run_check": {
      const head = firstLine(res)
      const tone: Tone = /^FIXED/.test(head) ? "ok" : /^PARTLY|^CANNOT TELL/.test(head) ? "warn" : /^NOT FIXED/.test(head) ? "bad" : ""
      return { title: "Self-test", body: head, tone, text: res }
    }
    case "submit": return e.outcome === "submit_refused" ? { title: "Hand-in refused", body: firstLine(res), tone: "warn" } : { title: "Handed in", body: "It submitted its change.", tone: "ok" }
    default: return { title: e.tool ?? "Tool", body: firstLine(res), tone: "" }
  }
}

/** A step's rows, built from the events that belong to it. */
export function rowsOf(events: Ev[]): Row[][] {
  const out: Row[][] = STEPS.map(() => [])
  let cur = 0
  for (const e of events) {
    let row: Row | null = null, k = cur
    if (e.type === "stage") { k = stepOf(e.key); cur = k; if (e.state === "fail") row = { title: "Stopped", body: "This step stopped with an error.", tone: "bad" } }
    else if (e.type === "line") {
      /* the environment line, and "reused" notes; raw log lines stay out of the transcript */
      k = stepOf(e.stage)
      if (e.stage === "image") row = { title: "Environment", body: String(e.text).replace(/^swebench\/\S+ is/, "The project's image is"), tone: "" }
      else if (/^Reused/.test(e.text)) row = { title: "Reused", body: String(e.text), tone: "" }
    }
    else if (e.type === "result" && e.stage === "retrieval") {
      /* every suspect the search turned up, one row each */
      k = stepOf(e.stage)
      for (const t of (e.data?.top ?? []).slice(0, 8)) out[k].push({ title: "Suspect", body: t.id.split(":")[0], file: short(t.id), tone: "" })
    }
    else if (e.type === "result" && e.stage === "trace" && e.data?.status === "no_interpreter") {
      k = stepOf(e.stage)
      row = { title: "Could not run", body: "There is no sandbox for this project on this computer, so the report's code could not run.", tone: "warn", text: (e.data.code ?? []).join("\n") }
    }
    else if (e.type === "result") { k = stepOf(e.stage); row = resultRow(e.stage, e.data) }
    else if (e.type === "agent_tool") { k = 2; const [t, b] = (TOOL_NAME[e.tool] ?? (() => [e.tool, ""]))(e.args); row = { title: t, body: b, tone: "" } }
    else if (e.type === "agent_say") {
      k = 2
      const t = String(e.text).replace(/^CHECKPOINT \d DONE\s*/i, "").trim()
      let body = firstLine(t)
      try { const j = JSON.parse(t); body = j.ranked ? `Main suspects: ${j.ranked.slice(0, 3).map(short).join(", ")}` : j.edit ? `The fix may edit: ${j.edit.map(short).join(", ")}` : j.Title ? `Calls the bug: “${j.Title}”` : body } catch { /* text */ }
      row = { title: "Thinking", body: `${AGENT_STAGE[e.stage_name] ? `${AGENT_STAGE[e.stage_name][0].toUpperCase()}${AGENT_STAGE[e.stage_name].slice(1)}: ` : ""}${body}`, tone: "info", text: t }
    }
    else if (e.type === "plan") { k = 3; row = { title: "Plan", body: (e.steps as string[]).join(" · "), tone: "info", text: (e.steps as string[]).map((s, i) => `${i + 1}. ${s}`).join("\n") } }
    else if (e.type === "fix") { k = 3; row = fixRow(e) }
    if (row) out[k].push(row)
  }
  return out
}

/** Each step's state, from the stage events and the final diagnosis. */
export function stepStates(events: Ev[], running: boolean): StepState[] {
  const st: Record<string, string> = {}
  for (const e of events) if (e.type === "stage") st[e.key] = e.state
  const diag = events.find((e) => e.type === "diagnosis")
  const lost = diag && !diag.ok ? stepOf(diag.stage) : -1
  return STEPS.map((s, i) => {
    if (i === lost) return "fail"
    const xs = s.stages.map((k) => st[k]).filter(Boolean)
    if (xs.includes("fail")) return "fail"
    if (xs.includes("start")) return running ? "active" : "skip"
    if (xs.length && xs.every((x) => x === "done")) return "done"
    if (xs.includes("done")) return running ? "active" : "done"
    return running || !events.length ? "todo" : "skip"
  })
}

/** Each question's answer, once its stages are done. */
export type Answer = { text: string; tone: Tone }
const diffStat = (d: string) => {
  const files = new Set<string>(); let add = 0, del = 0
  for (const l of d.split("\n")) {
    const m = l.match(/^\+\+\+ b\/(\S+)/); if (m) { files.add(m[1].split("/").pop()!); continue }
    if (l.startsWith("+") && !l.startsWith("+++")) add++
    else if (l.startsWith("-") && !l.startsWith("---")) del++
  }
  return `${[...files].join(", ") || "the code"} (+${add} −${del})`
}
export function answers(events: Ev[]): (Answer | null)[] {
  const res: Record<string, any> = {} // eslint-disable-line @typescript-eslint/no-explicit-any
  const st: Record<string, string> = {}
  for (const e of events) { if (e.type === "result") res[e.stage] = e.data; if (e.type === "stage") st[e.key] = e.state }
  const out: (Answer | null)[] = STEPS.map(() => null)
  if (st.image === "fail") out[0] = { text: "No: the project's environment could not be set up.", tone: "bad" }
  else if (st.repo_index === "fail") out[0] = { text: "No: its code could not be mapped.", tone: "bad" }
  else if (res.repo_index) out[0] = { text: `Yes. It mapped ${res.repo_index.files?.toLocaleString()} files and ${res.repo_index.functions?.toLocaleString()} functions.`, tone: "ok" }
  const tr = res.trace
  if (st.trace === "fail") out[1] = { text: "Unclear: running the report's code failed.", tone: "warn" }
  else if (tr?.errors?.length) out[1] = { text: `Yes. ${tr.errors[0]}`, tone: "ok" }
  else if (tr && (tr.status === "no_code" || tr.statements === 0)) out[1] = { text: "No: the report has no code to run, so it works from the report's words alone.", tone: "warn" }
  else if (tr) out[1] = { text: `No: the report's code ran without showing the bug.`, tone: "warn" }
  const ag = res.agents
  if (st.agents === "fail" || st.retrieval === "fail") out[2] = { text: "It could not settle on a place.", tone: "bad" }
  else if (ag?.primary) out[2] = { text: `In ${short(ag.primary)}, in ${ag.primary.split(":")[0]}.`, tone: "ok" }
  else if (ag) out[2] = { text: "It could not settle on a place.", tone: "bad" }
  const pa = res.patch
  if (st.patch === "fail") out[3] = { text: "The fixer stopped with an error.", tone: "bad" }
  else if (pa) {
    const v: Record<string, [string, Tone]> = { confirmed: ["its own test says it works", "ok"], partial: ["its own test says it partly works", "warn"],
      not_fixed: ["its own test says it does not work", "bad"], inconclusive: ["its own test could not tell", "warn"] }
    const [vt, tone] = v[pa.verdict] ?? ["", "ok"]
    out[3] = pa.diff ? { text: `It changed ${diffStat(pa.diff)}${vt ? `; ${vt}` : ""}.`, tone } : { text: "It did not write a change.", tone: "bad" }
  }
  const ev = res.eval
  if (ev) {
    const [a, b] = String(ev.f2p ?? "0/0").split("/"), [c, d] = String(ev.p2p ?? "0/0").split("/")
    out[4] = !ev.graded ? { text: "Not graded: even the official fix fails some hidden tests on this machine.", tone: "warn" }
      : ev.empty ? { text: "Nothing to grade: no change was handed in.", tone: "bad" }
      : ev.resolved ? { text: `Yes. ${a} of ${b} tests that show the bug now pass, and ${c} of ${d} other tests still pass.`, tone: "ok" }
      : { text: `No. ${a} of ${b} tests that show the bug pass; ${c} of ${d} other tests still pass.`, tone: "bad" }
  }
  return out
}

/** What is happening right now, in one sentence. */
export function nowText(events: Ev[]): string {
  for (let i = events.length - 1; i >= 0; i--) {
    const e = events[i]
    if (e.type === "agent_tool") { const [t, b] = (TOOL_NAME[e.tool] ?? (() => [e.tool, ""]))(e.args); return t === "Search" ? `Searching the code for ${b}` : t === "Callers" ? `Looking at ${b}` : `Reading ${b}` }
    if (e.type === "agent_say") return `Thinking: ${AGENT_STAGE[e.stage_name] ?? "reasoning about the cause"}`
    if (e.type === "plan") return "Planning its change"
    if (e.type === "fix") {
      const fn = e.args?.function ?? "the code"
      return ({ view_code: `Reading ${fn}`, state_cause: "Writing down why the bug happens", replace: `Editing ${fn}`, write_function: `Rewriting ${fn}`,
        run_check: "Running its self-test on the changed code", submit: "Handing in its change" } as Record<string, string>)[e.tool] ?? "Working on the fix"
    }
    if (e.type === "stage" && e.state === "start") return STAGE_NOW[e.key] ?? e.key
    if (e.type === "stage" && e.state === "done") return "Moving on to the next step"
  }
  return "Starting"
}

/* ---------------- recent chats (this browser) ---------------- */

export type Recent = { id: string; title: string; mode: Mode; at: number; ok: boolean | null; headline: string }
export const loadRecents = (): Recent[] => { try { return JSON.parse(store.get("autose-chat-recents") || "[]") } catch { return [] } }
export const saveRecents = (r: Recent[]) => store.set("autose-chat-recents", JSON.stringify(r.slice(0, 30)))

/* ---------------- the catalogue and a session (replay paced in the browser, live polled) ---------------- */

export function useCatalogue() {
  const [bugs, setBugs] = useState<Bug[] | null>(null)
  const [live, setLive] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const [model, setModel] = useState("qwen3:14b")
  const [graded, setGraded] = useState("qwen3:14b")
  const [whyNot, setWhyNot] = useState("")
  useEffect(() => {
    fetch("/api/demo/bugs").then((r) => r.json()).then((j) => {
      setBugs(j.bugs); setLive(!!j.live); setModel(j.model ?? "qwen3:14b"); setGraded(j.graded_model ?? "qwen3:14b"); setWhyNot(j.why_not_live ?? "")
    })
      .catch(() => setErr("The demo server is not answering. Start it with: python3 runs/demo/demo_server.py"))
  }, [])
  return { bugs, live, err, model, graded, whyNot }
}

const DELAY: Record<string, number> = { start: 200, note: 900, stage: 450, line: 300, result: 800, plan: 1500, agent_tool: 450, agent_say: 1600, diagnosis: 900, end: 0 }
const FIX_DELAY: Record<string, number> = { view_code: 700, state_cause: 1600, replace: 1400, write_function: 1400, run_check: 1800, submit: 900 }
const delayOf = (e: Ev) => (e.type === "fix" ? FIX_DELAY[e.tool] ?? 700 : DELAY[e.type] ?? 500)

export function useSession() {
  const [bug, setBug] = useState<string | null>(null)
  const [mode, setMode] = useState<Mode>("replay")
  const [events, setEvents] = useState<Ev[]>([])
  const [running, setRunning] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const [speed, setSpeed] = useState(1)
  const [t0, setT0] = useState<number | null>(null)
  const queue = useRef<Ev[]>([])
  const timer = useRef(0)
  const since = useRef(0)
  const speedRef = useRef(speed)
  speedRef.current = speed

  const clear = () => { clearTimeout(timer.current); queue.current = [] }
  const pump = () => {
    const next = queue.current.shift()
    if (!next) { setRunning(false); return }
    setEvents((ev) => [...ev, next])
    if (next.type === "end") { setRunning(false); queue.current = []; return }
    timer.current = window.setTimeout(pump, delayOf(queue.current[0] ?? next) / speedRef.current)
  }
  const startReplay = async (id: string) => {
    clear(); setErr(null); setEvents([]); setBug(id); setMode("replay"); setRunning(true); setT0(Date.now())
    try {
      const j = await (await fetch(`/api/demo/replay?id=${encodeURIComponent(id)}`)).json()
      if (!j.events?.length) throw new Error(j.error || "nothing saved for this bug")
      queue.current = j.events
      timer.current = window.setTimeout(pump, 400)
    } catch (e) { setErr(`Could not load the replay: ${(e as Error).message}`); setRunning(false) }
  }
  const startLive = async (id: string) => {
    clear(); setErr(null)
    const r = await fetch("/api/demo/start", { method: "POST", body: JSON.stringify({ id }) })
    const j = await r.json()
    if (!r.ok) { setErr(j.error); return }
    since.current = 0; setEvents([]); setBug(id); setMode("live"); setRunning(true); setT0(Date.now())
  }
  const stop = () => {
    if (mode === "live") { fetch("/api/demo/stop", { method: "POST", body: "{}" }); return }
    clear(); setEvents((ev) => [...ev, { seq: -1, type: "end", stopped: true }]); setRunning(false)
  }
  const skip = () => {
    if (mode !== "replay") return
    clearTimeout(timer.current)
    const rest = queue.current
    queue.current = []
    setEvents((ev) => [...ev, ...rest]); setRunning(false)
  }
  const reset = () => { clear(); setEvents([]); setBug(null); setRunning(false); setErr(null); setT0(null) }

  // live: poll while a live run is on, and pick up a run already going when the page opens
  useEffect(() => {
    let on = true, h = 0
    const tick = async () => {
      try {
        const j = await (await fetch(`/api/demo/events?since=${since.current}`)).json()
        if (!on) return
        if (j.bug && j.running && mode !== "live") { setMode("live"); setBug(j.bug); setT0(Date.now()) }
        if ((mode === "live" || j.running) && j.events.length) {
          if (j.events[0].seq === 0) setEvents(j.events); else setEvents((e) => [...e, ...j.events])
          since.current = j.events[j.events.length - 1].seq + 1
        }
        if (mode === "live") setRunning(j.running)
      } catch { /* the next poll tries again */ }
      if (on && (mode === "live" || events.length === 0)) h = window.setTimeout(tick, 1000)
    }
    if (mode === "live" || events.length === 0) tick()
    return () => { on = false; clearTimeout(h) }
  }, [mode, events.length === 0]) // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => () => clearTimeout(timer.current), [])
  return { bug, mode, events, running, err, speed, setSpeed, t0, startReplay, startLive, stop, skip, reset }
}
export type Session = ReturnType<typeof useSession>

/* ---------------- diffs ---------------- */

export type DiffFile = { name: string; lines: string[] }
export function parseDiff(d: unknown): DiffFile[] {
  const text = String(d ?? "")
  if (!text.includes("diff --git") && !text.startsWith("---")) return [{ name: "", lines: text.split("\n") }]
  const files: DiffFile[] = []
  let cur: DiffFile | null = null
  for (const l of text.split("\n")) {
    const m = l.match(/^diff --git a\/(\S+)/)
    if (m) { cur = { name: m[1], lines: [] }; files.push(cur); continue }
    if (!cur) { cur = { name: "", lines: [] }; files.push(cur) }
    if (/^(index |--- |\+\+\+ |new file|deleted file)/.test(l)) { const n = l.match(/^\+\+\+ b\/(\S+)/); if (n && !cur.name) cur.name = n[1]; continue }
    cur.lines.push(l)
  }
  return files
}
