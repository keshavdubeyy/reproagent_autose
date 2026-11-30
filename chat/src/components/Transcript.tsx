import { Fragment, useEffect, useMemo, useRef, useState, type ReactNode } from "react"
import {
  AlertTriangleIcon, BrainIcon, BugIcon, CheckIcon, ChevronRightIcon, CircleCheckIcon, CircleXIcon, CopyIcon, CornerDownRightIcon, DownloadIcon,
  FileCodeIcon, FileTextIcon, FlaskConicalIcon, FolderTreeIcon, GavelIcon, GitForkIcon, LightbulbIcon, ListChecksIcon, ListTreeIcon, MapPinIcon,
  PackageIcon, PencilLineIcon, RotateCcwIcon, SearchIcon, SendIcon, SkipForwardIcon, SquareIcon, TargetIcon, XIcon, type LucideIcon,
} from "lucide-react"
import { Button } from "@/components/ui/button"
import { ThinkingState, type TraceNode } from "@/components/ui/ai-thinking-and-tool-calls"
import { DiffView } from "@/components/bits"
import { cn } from "@/lib/utils"
import { firstLine, fmt, nowText, rowsOf, short, stepOf, STEPS, stepStates, type Bug, type Ev, type Row, type Session } from "@/lib/demo"

/* The agent's work as one message, the way a person would tell it: what it is about to do, the thinking and tool
   calls while it does it, and a short plain summary after each step. Locating ends on the code itself, with the bug's
   lines highlighted. The message ends with the fix and exactly where to paste it, or with why it could not be fixed. */

const LEAD = [
  "First I'll open the project at the version that has the bug, and map its code so I know what is there.",
  "Next I'll run the code from the report, to see the bug happen for myself.",
  "Now I'll search the code for the likeliest places and read them, to find where the bug is.",
  "Now I'll write the smallest change that removes the cause, and test it against the report's example.",
  "Last, the project's own hidden tests decide whether the bug is fixed. I never see these tests.",
]
const VERB = ["Opening the project", "Running the report's code", "Looking for the bug", "Writing and testing a fix", "Running the hidden tests"]
const DONE = ["Opened the project", "Ran the report's code", "Looked for the bug", "Wrote and tested a fix", "Ran the hidden tests"]

/* ── small helpers ─────────────────────────────────────────────────────────── */

const resultOf = (events: Ev[], stage: string) => events.find((e) => e.type === "result" && e.stage === stage)?.data
const plural = (n: number, one: string, many = one + "s") => `${n.toLocaleString()} ${n === 1 ? one : many}`
const times = (n: number) => (n === 1 ? "once" : n === 2 ? "twice" : `${n} times`)
const list = (xs: string[]) => (xs.length <= 1 ? xs.join("") : `${xs.slice(0, -1).join(", ")} and ${xs[xs.length - 1]}`)

/** `code` and **bold** inside a sentence. */
function Md({ text }: { text: string }) {
  return (
    <>
      {text.split(/(`[^`]+`|\*\*[^*]+\*\*)/).map((p, i) =>
        p.startsWith("`") && p.endsWith("`") && p.length > 2 ? <code key={i} className="rounded-[5px] bg-action px-1.5 py-px font-mono text-[0.86em] text-ink-strong wrap-anywhere">{p.slice(1, -1)}</code>
        : p.startsWith("**") && p.endsWith("**") ? <b key={i} className="font-semibold text-ink-strong">{p.slice(2, -2)}</b>
        : <Fragment key={i}>{p}</Fragment>)}
    </>
  )
}
function Say({ children, className }: { children: string; className?: string }) {
  return <p className={cn("m-0 text-[16px] leading-[1.65] text-ink-strong", className)}><Md text={children} /></p>
}

/** The code the fixer was shown: "path:node (lines a-b):\n<code>". The located function's source, with real line numbers. */
type Src = { file: string; node: string; start: number; lines: string[] }
function sourceOf(events: Ev[], primary?: string): Src | null {
  let best: Src | null = null
  for (const e of events) {
    if (e.type !== "fix" || e.tool !== "view_code" || typeof e.result !== "string") continue
    const m = e.result.match(/^(\S+?):(\S+) \(lines (\d+)-(\d+)\):\n([\s\S]*)$/)
    if (!m) continue
    const src = { file: m[1], node: m[2], start: +m[3], lines: m[5].split("\n").slice(0, +m[4] - +m[3] + 1) }
    if (!best) best = src
    if (primary && `${m[1]}:${m[2]}` === primary) return src
  }
  return best
}

/** A unified diff, as hunks with old line numbers, so it can be shown as "find this, replace it with that". */
type Hunk = { file: string; oldStart: number; ctx: string; lines: string[]; removed: number[]; at: number }
function hunksOf(diff?: string): Hunk[] {
  const out: Hunk[] = []
  let file = "", h: Hunk | null = null, old = 0
  for (const l of String(diff ?? "").split("\n")) {
    const f = l.match(/^\+\+\+ b\/(.+)/)
    if (f) { file = f[1]; continue }
    if (/^(diff --git|index |--- )/.test(l)) continue
    const m = l.match(/^@@ -(\d+)(?:,\d+)? \+\d+(?:,\d+)? @@ ?(.*)/)
    if (m) { h = { file, oldStart: +m[1], ctx: m[2], lines: [], removed: [], at: +m[1] }; out.push(h); old = +m[1]; continue }
    if (!h || l.startsWith("\\")) continue
    h.lines.push(l)
    if (l.startsWith("-")) { h.removed.push(old); old++ }
    else if (l.startsWith("+")) { if (!h.removed.length && h.at === h.oldStart) h.at = old }
    else old++
  }
  for (const x of out) if (x.removed.length) x.at = x.removed[0]
  return out.filter((x) => x.lines.some((l) => l.startsWith("+") || l.startsWith("-")))
}
const sideOf = (h: Hunk, keep: "-" | "+") => h.lines.filter((l) => !l.startsWith(keep === "-" ? "+" : "-")).map((l) => l.slice(1)).join("\n")
const fnOf = (h: Hunk, primary?: string) => h.ctx.match(/(?:def|class)\s+(\w+)/)?.[1] ?? (primary ? short(primary) : "")

/* ── nodes of the thinking tree, from the rows of one step ───────────────────── */

const THOUGHT: Record<string, [string, LucideIcon]> = { Thinking: ["Thought", BrainIcon], Plan: ["Plan", ListChecksIcon], Cause: ["Cause", LightbulbIcon], "Cause sent back": ["Cause sent back", LightbulbIcon] }
const ROW_ICON: Record<string, LucideIcon> = {
  Read: FileTextIcon, Search: SearchIcon, Callers: GitForkIcon, Outline: ListTreeIcon, Edit: PencilLineIcon, "Self-test": FlaskConicalIcon,
  "Handed in": SendIcon, "Hand-in refused": SendIcon, Mapped: FolderTreeIcon, "Bug seen": BugIcon, "No code": BugIcon, "Not seen": BugIcon, Ran: BugIcon,
  "Could not run": BugIcon, Suspect: TargetIcon, Suspects: TargetIcon, Located: MapPinIcon, "Not located": MapPinIcon, Pass: GavelIcon, Fail: GavelIcon,
  "Not graded": GavelIcon, "Nothing to grade": GavelIcon, "No change": PencilLineIcon, Nudged: CornerDownRightIcon, Stopped: XIcon, Environment: PackageIcon, Reused: RotateCcwIcon,
}
const lines = (t?: string) => (t ?? "").split("\n").map((l) => l.trimEnd()).filter((l) => l.trim())
function nodesOf(rows: Row[]): TraceNode[] {
  return rows.map((r, i): TraceNode => {
    const failed = r.tone === "bad", warn = r.tone === "warn"
    const th = THOUGHT[r.title]
    if (th) {
      let json = false
      try { json = typeof JSON.parse(r.text ?? "") === "object" } catch { /* prose */ }
      return { id: i, kind: "thought", label: th[0], icon: th[1], detail: r.body, sentences: json ? [r.body] : lines(r.text ?? r.body), failed, warn }
    }
    let add = 0, del = 0
    if (r.diff) for (const l of r.diff.split("\n")) { if (l.startsWith("+") && !l.startsWith("+++")) add++; else if (l.startsWith("-") && !l.startsWith("---")) del++ }
    const long = r.body.length > 72
    const file = r.file ?? (r.title === "Read" || r.title === "Outline" ? r.body : undefined)
    return {
      id: i, kind: "tool", label: r.title, icon: ROW_ICON[r.title], failed, warn, file, detail: file ? (r.file ? r.body : undefined) : r.body,
      add: r.diff ? add : undefined, del: r.diff ? del : undefined, lines: r.text && r.text !== r.body ? lines(r.text) : undefined,
      body: long || r.diff ? (
        <div className="grid gap-2 py-1">
          {long && <p className={cn("m-0 text-[14px] leading-[1.5] wrap-anywhere", failed ? "text-bad" : "text-ink-strong")}>{r.body}</p>}
          {r.diff && <DiffView diff={r.diff} />}
        </div>
      ) : undefined,
    }
  })
}
function countsOf(rows: Row[]): string {
  const c = (f: (r: Row) => boolean) => rows.filter(f).length
  const seg: string[] = []
  const sus = c((r) => r.title === "Suspect"), thought = c((r) => !!THOUGHT[r.title]), read = c((r) => ["Read", "Callers", "Outline"].includes(r.title))
  const search = c((r) => r.title === "Search"), edits = c((r) => r.title === "Edit"), tests = c((r) => r.title === "Self-test")
  if (sus) seg.push(plural(sus, "suspect"))
  if (thought) seg.push(`thought ${times(thought)}`)
  if (read) seg.push(`read code ${times(read)}`)
  if (search) seg.push(`searched ${times(search)}`)
  if (edits) seg.push(plural(edits, "edit"))
  if (tests) seg.push(`tested ${times(tests)}`)
  return seg.join(" · ")
}

/* ── what each step comes to, in a sentence or two ───────────────────────────── */

function summaryOf(i: number, events: Ev[], bug?: Bug): string[] {
  const st: Record<string, string> = {}
  for (const e of events) if (e.type === "stage") st[e.key] = e.state
  const project = bug?.project ?? "the project"
  if (i === 0) {
    if (st.image === "fail") return ["I couldn't set up the project's environment, so I had to stop here."]
    if (st.repo_index === "fail") return ["I got the project, but couldn't map its code, so I had to stop here."]
    const r = resultOf(events, "repo_index")
    return r ? [`I opened **${project}** at the buggy version and mapped its code: ${plural(r.files ?? 0, "file")}, ${plural(r.classes ?? 0, "class", "classes")} and ${plural(r.functions ?? 0, "function")}.`]
      : [`I opened **${project}** at the buggy version. Its code map came from an earlier run.`]
  }
  if (i === 1) {
    const r = resultOf(events, "trace")
    if (st.trace === "fail") return ["Running the report's code failed, so I'll work from what the report says."]
    if (!r) return []
    if (r.errors?.length) return [`I ran the report's example and the bug showed up: \`${r.errors[0]}\`. I'll use that example to test my fix.`]
    if (r.status === "no_interpreter") return ["I couldn't run the report's code: there is no sandbox for this project on this computer. So I can't watch the bug happen, and I'll work from what the report says."]
    if (r.status === "no_code" || r.statements === 0) return ["The report has no code I can run, so I can't watch the bug happen. I'll work from what the report says."]
    return [`I ran the report's code (${plural(r.statements ?? 0, "line")}), but none of it showed the bug. So I can't watch it fail, and I'll work from what the report says.`]
  }
  if (i === 2) {
    const r = resultOf(events, "agents")
    if (st.agents === "fail" || st.retrieval === "fail" || (r && !r.primary)) return ["I couldn't settle on where the bug is."]
    if (!r) return []
    const out = [`The bug is in \`${short(r.primary)}\`, in \`${r.primary.split(":")[0]}\`.`]
    const bugLine = events.filter((e) => e.type === "agent_say").map((e) => String(e.text).match(/^BUG:\s*(.+)$/m)?.[1]).find(Boolean)
    if (bugLine) out[0] += ` ${bugLine}`
    const others = (r.edit ?? []).filter((x: string) => x !== r.primary).map(short)
    if (others.length) out.push(`The fix may also need to touch ${list(others.map((x: string) => `\`${x}\``))}.`)
    return out
  }
  if (i === 3) {
    const r = resultOf(events, "patch")
    if (st.patch === "fail") return ["The fixer stopped with an error before it could hand in a change."]
    if (!r) return []
    const fx = events.filter((e) => e.type === "fix")
    const applied = fx.filter((e) => (e.tool === "replace" || e.tool === "write_function") && e.outcome === "edit_applied").length
    const tried = fx.filter((e) => e.tool === "replace" || e.tool === "write_function").length
    const out: string[] = []
    if (!r.diff) out.push(tried ? `I tried ${plural(tried, "edit")}, but none of them held, so I handed in no change.` : "I didn't manage to write a change.")
    else {
      const hs = hunksOf(r.diff)
      const files = [...new Set(hs.map((h) => h.file.split("/").pop()))]
      let add = 0, del = 0
      for (const h of hs) for (const l of h.lines) { if (l.startsWith("+")) add++; else if (l.startsWith("-")) del++ }
      out.push(`I changed ${list(files.map((f) => `\`${f}\``))}: ${plural(add, "line")} added, ${plural(del, "line")} removed.`
        + (tried > applied ? ` Along the way ${plural(tried - applied, "other attempt")} ${tried - applied === 1 ? "was" : "were"} refused or rejected, and I tried again.` : ""))
    }
    const check = [...fx].reverse().find((e) => e.tool === "run_check")
    const head = firstLine(check?.result)
    if (/^FIXED/.test(head)) out.push("Then I ran the report's example again: every line that showed the bug now works, and nothing else broke.")
    else if (/^PARTLY/.test(head)) out.push(`Then I ran the report's example again: it only partly works. ${head.replace(/^PARTLY[^:]*:\s*/, "")}`)
    else if (/^NOT FIXED/.test(head)) out.push(`Then I ran the report's example again: the bug is still there. ${head.replace(/^NOT FIXED[^:]*:\s*/, "")}`)
    else if (head) out.push("My own test couldn't tell whether the change works, so I don't have a reliable signal.")
    else if (r.diff) out.push("I had no example to test it on, so only the hidden tests can tell.")
    return out
  }
  const r = resultOf(events, "eval")
  if (!r) return []
  const [a, b] = String(r.f2p ?? "0/0").split("/"), [c, d] = String(r.p2p ?? "0/0").split("/")
  if (!r.graded) return ["Even the developers' own fix fails some of the hidden tests on this computer, so this bug can't be graded here."]
  if (r.empty) return ["There was no change to grade."]
  if (r.resolved) return [`The hidden tests pass. ${a} of ${b} tests that show the bug now pass, and ${c} of ${d} other tests still pass.`]
  return [`The hidden tests don't pass. ${a} of ${b} tests that show the bug pass, and ${c} of ${d} other tests still pass.`]
}

/* ── the message ──────────────────────────────────────────────────────────── */

export function Transcript({ s, bug, onAgain, onAnother }: { s: Session; bug?: Bug; onAgain: () => void; onAnother: () => void }) {
  const rows = useMemo(() => rowsOf(s.events), [s.events])
  const states = stepStates(s.events, s.running)
  const diag = s.events.find((e) => e.type === "diagnosis")
  const end = s.events.find((e) => e.type === "end")
  const secs = useMemo(() => {
    const out = STEPS.map(() => 0)
    for (const e of s.events) if (e.type === "stage" && e.secs != null) out[stepOf(e.key)] += Number(e.secs)
    return out
  }, [s.events])
  const [, tick] = useState(0)
  useEffect(() => { if (!s.running) return; const h = setInterval(() => tick((n) => n + 1), 1000); return () => clearInterval(h) }, [s.running])

  /* follow the newest line while the agent works, unless the reader has scrolled up */
  const tail = useRef<HTMLDivElement | null>(null)
  useEffect(() => {
    if (!s.running) return
    const near = window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 500
    if (near) tail.current?.scrollIntoView({ block: "end", behavior: "smooth" })
  }, [s.events.length, s.running])

  const shown = STEPS.map((_, i) => states[i] === "active" || states[i] === "done" || states[i] === "fail" || rows[i].length > 0)
  const agents = resultOf(s.events, "agents")
  const patch = resultOf(s.events, "patch")
  const src = useMemo(() => sourceOf(s.events, agents?.primary), [s.events, agents?.primary])
  const lastShown = shown.lastIndexOf(true)

  return (
    <div className="grid min-w-0 gap-5" aria-live="polite">
      <Say>{`I'll start with the report. It says: **${(bug?.title ?? s.bug ?? "").replace(/[.\s]+$/, "")}**. ${LEAD[0]}`}</Say>
      {STEPS.map((_, i) => {
        if (!shown[i]) return null
        const st = states[i], working = st === "active", settled = st === "done" || st === "fail" || (!s.running && rows[i].length > 0)
        const counts = countsOf(rows[i])
        const title = working ? `${VERB[i]}…` : [DONE[i], counts, secs[i] >= 1 ? fmt(secs[i]) : ""].filter(Boolean).join(" · ")
        const sum = settled ? summaryOf(i, s.events, bug) : []
        const stoppedHere = !s.running && end?.stopped && i === lastShown && !diag
        return (
          <section key={i} className="grid min-w-0 gap-3">
            {i > 0 && <Say>{LEAD[i]}</Say>}
            {(rows[i].length > 0 || working) && (
              <ThinkingState nodes={nodesOf(rows[i])} title={title} working={working} defaultExpanded />
            )}
            {sum.map((x, k) => <Say key={k}>{x}</Say>)}
            {stoppedHere && <Say className="text-muted-foreground">{`I was stopped here, while ${VERB[i].toLowerCase()}.`}</Say>}
            {/* where the bug is: the located code itself, with the lines that matter highlighted */}
            {i === 2 && settled && agents?.primary && src && (
              <Say>{`${src.file}:${src.node}` === agents.primary ? "Here is that code, with the lines that matter highlighted:"
                : `I didn't open \`${short(agents.primary)}\` itself while fixing. The code I went on to change is \`${short(src.node)}\`, in \`${src.file}\`:`}</Say>
            )}
            {i === 2 && settled && agents?.primary && src && (
              <CodeCanvas src={src} events={s.events} patch={patch?.diff} wrong={!!diag && !diag.ok && stepOf(diag.stage) === 2} />
            )}
          </section>
        )
      })}

      {diag && <Answer d={diag} events={s.events} bug={bug} primary={agents?.primary} onAgain={onAgain} onAnother={onAnother} />}
      {end?.stopped && !diag && !s.running && (
        <div className="flex flex-wrap items-center gap-2">
          <Say className="mr-2">Nothing was graded, because the run was stopped before the end.</Say>
          <Button variant="secondary" size="sm" onClick={onAgain}>Run it again</Button>
        </div>
      )}
      <div ref={tail} className="h-px scroll-mb-[200px]" />
    </div>
  )
}

/* What the agent is doing right now, with Skip and Stop. Sits in the sticky bar above the message box. */
export function RunStatus({ s }: { s: Session }) {
  const [, tick] = useState(0)
  useEffect(() => { if (!s.running) return; const h = setInterval(() => tick((n) => n + 1), 1000); return () => clearInterval(h) }, [s.running])
  if (!s.running) return null
  const el = s.t0 ? (Date.now() - s.t0) / 1000 : null
  return (
    <div className="mb-2 flex items-center gap-3 rounded-[14px] border bg-paper py-1.5 pr-1.5 pl-4 text-[15px] shadow-[0_2px_24px_var(--shadow)]">
      <span className="pulse m-0 shrink-0" aria-hidden />
      <span className="agent-shimmer min-w-0 truncate">{nowText(s.events)}…</span>
      {s.mode === "live" && el != null && <span className="shrink-0 text-muted-foreground tabular-nums">{fmt(el)}</span>}
      <span className="flex-1" />
      {s.mode === "replay" && <Button size="sm" variant="ghost" className="shrink-0" onClick={s.skip}><SkipForwardIcon className="size-3.5" /> <span className="max-sm:hidden">Skip to the end</span></Button>}
      <Button size="sm" variant="ghost" className="shrink-0 text-bad hover:bg-bad-soft hover:text-bad" onClick={s.stop}>
        <SquareIcon className="size-3.5 fill-current" /> Stop <span className="text-[11px] opacity-60 max-sm:hidden">esc</span>
      </Button>
    </div>
  )
}

/* ── the located code, with the bug's lines highlighted ──────────────────────── */

function CodeCanvas({ src, events, patch, wrong }: { src: Src; events: Ev[]; patch?: string; wrong: boolean }) {
  /* highlight what the fix changes; before there is a fix, the lines that use the name from the error */
  const { marked, why } = useMemo(() => {
    const m = new Set<number>()
    for (const h of hunksOf(patch)) if (src.file.endsWith(h.file) || h.file.endsWith(src.file)) { for (const n of h.removed) m.add(n); if (!h.removed.length) m.add(h.at) }
    if (m.size) return { marked: m, why: "Highlighted: the lines the fix changes." }
    const err = resultOf(events, "trace")?.errors?.[0] as string | undefined
    const name = err?.match(/name '(\w+)'/)?.[1] ?? err?.match(/attribute '(\w+)'/)?.[1]
    if (name) src.lines.forEach((l, k) => { if (new RegExp(`\\b${name}\\b`).test(l)) m.add(src.start + k) })
    return { marked: m, why: m.size ? `Highlighted: the lines that use \`${name}\`, the name in the error.` : "" }
  }, [src, events, patch])
  /* long functions: a window around the highlighted lines */
  const nums = [...marked].sort((a, b) => a - b)
  const total = src.lines.length
  const box = useRef<HTMLDivElement | null>(null)
  useEffect(() => {
    const el = box.current, on = el?.querySelector<HTMLElement>("[data-on]")
    if (el && on) el.scrollTop = Math.max(0, on.offsetTop - el.clientHeight / 3)
  }, [marked])
  let from = 0, to = total
  if (total > 60 && nums.length) { from = Math.max(0, nums[0] - src.start - 10); to = Math.min(total, nums[nums.length - 1] - src.start + 11) }
  return (
    <figure className="m-0 overflow-hidden rounded-[14px] border bg-paper">
      <figcaption className="flex flex-wrap items-center gap-x-3 gap-y-1 border-b bg-canvas px-4 py-2.5">
        <FileCodeIcon className="size-4 text-muted-foreground" />
        <span className="font-mono text-[13px] text-ink-strong">{src.file}</span>
        <span className="text-[13px] text-muted-foreground">{short(src.node)} · lines {src.start}–{src.start + total - 1}</span>
        {wrong && <span className="ml-auto inline-flex items-center gap-1 rounded-full bg-bad-soft px-2 py-0.5 text-[12px] text-bad"><AlertTriangleIcon className="size-3" />Turned out to be the wrong place</span>}
      </figcaption>
      <div ref={box} className="relative max-h-[460px] overflow-auto py-2 font-mono text-[13px] leading-[1.65]">
        {from > 0 && <div className="px-4 text-muted-foreground">  ⋯ {from} lines above</div>}
        {src.lines.slice(from, to).map((l, k) => {
          const n = src.start + from + k, on = marked.has(n)
          return (
            <div key={n} data-on={on || undefined} className={cn("flex min-w-max", on ? "bg-bad-soft" : "")}>
              <span className={cn("w-1 shrink-0", on && "bg-bad")} />
              <span className={cn("w-14 shrink-0 pr-4 text-right tabular-nums select-none", on ? "text-bad" : "text-muted-foreground/70")}>{n}</span>
              <span className={cn("pr-4 whitespace-pre", on ? "text-ink-strong" : "text-ink-strong/85")}>{l || " "}</span>
            </div>
          )
        })}
        {to < total && <div className="px-4 text-muted-foreground">  ⋯ {total - to} lines below</div>}
      </div>
      {why && <div className="border-t px-4 py-2 text-[13px] text-muted-foreground"><Md text={why} /></div>}
    </figure>
  )
}

/* ── the end of the message: the fix and where it goes, or why it failed ─────── */

function Answer({ d, events, bug, primary, onAgain, onAnother }: { d: Ev; events: Ev[]; bug?: Bug; primary?: string; onAgain: () => void; onAnother: () => void }) {
  const ok = d.ok === true || d.ok === "true" || d.ok === "True"
  const ungraded = !ok && /Not graded/.test(d.headline)
  const patch = resultOf(events, "patch")?.diff as string | undefined
  const ref = useRef<HTMLDivElement | null>(null)
  useEffect(() => { ref.current?.scrollIntoView({ block: "start", behavior: "smooth" }) }, [])
  const checks: { label: string; state: string; text: string }[] = d.checks ?? []
  const limits = checks.filter((c) => c.state === "bad" || c.state === "warn")
  const went = checks.filter((c) => c.state === "ok")
  return (
    <div ref={ref} className="grid scroll-mt-24 gap-4 border-t pt-6">
      {ok ? (
        <>
          <h2 className="m-0 flex items-center gap-2.5 text-[24px] leading-tight font-semibold text-ok"><CircleCheckIcon className="size-6" /> Fixed</h2>
          <Say>{`The project's own hidden tests pass with my change. Here is how to put it in your copy of **${bug?.project ?? "the project"}**.`}</Say>
          {patch && <PasteSteps patch={patch} primary={primary} />}
        </>
      ) : ungraded ? (
        <>
          <h2 className="m-0 flex items-center gap-2.5 text-[24px] leading-tight font-semibold text-warn"><AlertTriangleIcon className="size-6" /> I made a change, but it couldn't be graded here</h2>
          {(d.reasons ?? []).map((r: string, i: number) => <Say key={i}>{r}</Say>)}
          {patch && <><Say>This is the change. Test it yourself before you rely on it.</Say><PasteSteps patch={patch} primary={primary} /></>}
        </>
      ) : (
        <>
          <h2 className="m-0 flex items-center gap-2.5 text-[24px] leading-tight font-semibold text-bad"><CircleXIcon className="size-6" /> I tried, but I couldn't fix this bug</h2>
          <Say className="text-muted-foreground">{d.headline}</Say>
          {(d.reasons ?? []).length > 0 && (
            <div className="grid gap-2">
              <h3 className="m-0 text-[16px] font-semibold text-ink-strong">Why it didn't work</h3>
              <ul className="m-0 grid list-none gap-2 p-0">
                {(d.reasons as string[]).map((r, i) => <li key={i} className="flex gap-2.5 text-[16px] leading-[1.6]"><span className="mt-[9px] size-1.5 shrink-0 rounded-full bg-bad" /><span><Md text={r} /></span></li>)}
              </ul>
            </div>
          )}
          {limits.length > 0 && (
            <div className="grid gap-2">
              <h3 className="m-0 text-[16px] font-semibold text-ink-strong">Limitations I ran into</h3>
              <ul className="m-0 grid list-none gap-2.5 p-0">
                {limits.map((c, i) => (
                  <li key={i} className="flex gap-2.5 text-[15px] leading-[1.55]">
                    {c.state === "bad" ? <XIcon className="mt-[3px] size-4 shrink-0 text-bad" /> : <AlertTriangleIcon className="mt-[3px] size-4 shrink-0 text-warn" />}
                    <span><b className="font-semibold text-ink-strong">{c.label}.</b> <Md text={c.text} /></span>
                  </li>
                ))}
              </ul>
            </div>
          )}
          {went.length > 0 && (
            <div className="grid gap-2">
              <h3 className="m-0 text-[16px] font-semibold text-ink-strong">What did work</h3>
              <ul className="m-0 grid list-none gap-2 p-0">
                {went.map((c, i) => <li key={i} className="flex gap-2.5 text-[15px] leading-[1.55]"><CheckIcon className="mt-[3px] size-4 shrink-0 text-ok" /><span><b className="font-semibold text-ink-strong">{c.label}.</b> <Md text={c.text} /></span></li>)}
              </ul>
            </div>
          )}
          {patch && <Fold label="The change I tried (don't apply it: the hidden tests fail with it)"><DiffView diff={patch} /></Fold>}
          {d.post_mortem && <p className="m-0 text-[13px] text-muted-foreground">Some of these checks compare my work with the developers' real fix, after grading. I never see that fix while working.</p>}
        </>
      )}
      <div className="flex flex-wrap gap-2 pt-1">
        <Button variant="secondary" size="sm" onClick={onAgain}>Run it again</Button>
        <Button variant="secondary" size="sm" onClick={onAnother}>Try another bug</Button>
      </div>
    </div>
  )
}

/* Where to paste the fix: for each changed place, the file, the function and line, the code to find and the code to put instead. */
function PasteSteps({ patch, primary }: { patch: string; primary?: string }) {
  const hs = hunksOf(patch)
  return (
    <div className="grid gap-5">
      <ol className="m-0 grid list-none gap-5 p-0">
        {hs.map((h, k) => (
          <li key={k} className="grid gap-2.5">
            <div className="flex gap-3 text-[16px] leading-[1.6] text-ink-strong">
              <span className="grid size-6 shrink-0 place-items-center rounded-full bg-peach-soft text-[13px] font-semibold text-peach">{k + 1}</span>
              <span><Md text={`Open \`${h.file}\`${fnOf(h, primary) ? `, go to \`${fnOf(h, primary)}\`` : ""} around **line ${h.at}**, and find this:`} /></span>
            </div>
            <CodeBox code={sideOf(h, "-")} label="Find" tone="bad" />
            <div className="pl-9 text-[16px] text-ink-strong">Replace it with this:</div>
            <CodeBox code={sideOf(h, "+")} label="Replace with" tone="ok" />
          </li>
        ))}
      </ol>
      <div className="grid gap-2.5">
        <Say>{"Or apply the whole change at once. Save it as `fix.patch` in the project's root folder and run:"}</Say>
        <CodeBox code="git apply fix.patch" label="Terminal" />
        <div className="flex flex-wrap gap-2">
          <CopyButton text={patch} label="Copy the patch" />
          <a href={`data:text/x-diff;charset=utf-8,${encodeURIComponent(patch)}`} download="fix.patch"
            className="inline-flex h-8 items-center gap-1.5 rounded-[10px] border px-3 text-[14px] text-ink-strong hover:bg-action"><DownloadIcon className="size-4" />Download fix.patch</a>
        </div>
        <Fold label="See it as a diff"><DiffView diff={patch} /></Fold>
      </div>
    </div>
  )
}

function CodeBox({ code, label, tone }: { code: string; label: string; tone?: "ok" | "bad" }) {
  return (
    <div className={cn("ml-9 overflow-hidden rounded-[12px] border bg-code", tone === "ok" && "border-ok/40", tone === "bad" && "border-bad/30")}>
      <div className="flex items-center justify-between gap-2 border-b px-3.5 py-1.5">
        <span className={cn("text-[12.5px] font-medium", tone === "ok" ? "text-ok" : tone === "bad" ? "text-bad" : "text-muted-foreground")}>{label}</span>
        <CopyButton text={code} small />
      </div>
      <pre className="m-0 max-h-[360px] overflow-auto px-3.5 py-2.5 font-mono text-[13px] leading-[1.6] text-ink-strong">{code}</pre>
    </div>
  )
}

function CopyButton({ text, label = "Copy", small }: { text: string; label?: string; small?: boolean }) {
  const [done, setDone] = useState(false)
  const copy = async () => {
    try { await navigator.clipboard.writeText(text) } catch {
      const t = document.createElement("textarea"); t.value = text; document.body.appendChild(t); t.select(); document.execCommand("copy"); t.remove()
    }
    setDone(true); setTimeout(() => setDone(false), 1500)
  }
  return (
    <button type="button" onClick={copy} aria-label={label}
      className={cn("inline-flex items-center gap-1.5 rounded-[8px] text-ink-strong hover:bg-action", small ? "h-7 px-2 text-[12.5px] text-muted-foreground" : "h-8 rounded-[10px] border px-3 text-[14px]")}>
      {done ? <CheckIcon className="size-4 text-ok" /> : <CopyIcon className="size-4" />}{done ? "Copied" : label}
    </button>
  )
}

function Fold({ label, children }: { label: string; children: ReactNode }) {
  const [open, setOpen] = useState(false)
  return (
    <div className="grid gap-2">
      <button type="button" onClick={() => setOpen(!open)} aria-expanded={open} className="inline-flex w-fit items-center gap-1 text-[14px] text-muted-foreground hover:text-ink-strong">
        <ChevronRightIcon className={cn("size-4 transition-transform", open && "rotate-90")} />{label}
      </button>
      {open && children}
    </div>
  )
}
