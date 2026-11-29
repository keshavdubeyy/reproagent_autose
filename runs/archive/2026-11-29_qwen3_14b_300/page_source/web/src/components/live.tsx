import { useEffect, useState } from "react"
import { AlertTriangle, Check, ChevronDown, Loader2 } from "lucide-react"
import { Badge } from "@/components/ui/badge"
import { Card } from "@/components/ui/card"
import { ScrollArea } from "@/components/ui/scroll-area"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { clock, dur } from "@/lib/format"
import { cn } from "@/lib/utils"
import type { Bug, LogBlock, RunData } from "@/types"

export function Spinner({ className }: { className?: string }) {
  return <Loader2 className={cn("m-spin size-4", className)} aria-label="in progress" />
}

const NA = <span className="text-muted-foreground">—</span>
const EXCLUDED_TIP = "Not in the official score: even the official fix fails some of this bug's hidden tests here " +
  "(they need the internet), so it cannot be graded fairly and is left out of the score."
function AdjustedBadge(_: { a: string }) {
  return <span title={EXCLUDED_TIP}><Badge variant="quiet">not graded</Badge></span>
}

export function StatusBadge({ b }: { b: Bug }) {
  if (b.status === "cur") return <Badge variant="cur"><Spinner className="size-3.5" /> {b.curStep ?? "working"}</Badge>
  if (b.status === "problem") return <Badge variant="warn"><AlertTriangle className="size-3.5" /> done with problems</Badge>
  if (b.status === "done") return <Badge variant="ok"><Check className="size-3.5" /> done</Badge>
  return <Badge variant="outline">waiting</Badge>
}

const VERDICT: Record<string, [string, "ok" | "bad" | "quiet"]> = {
  confirmed: ["fixed", "ok"], partial: ["partly fixed", "quiet"], inconclusive: ["can't tell", "quiet"], not_fixed: ["not fixed", "bad"],
}

function BugTable({ bugs }: { bugs: Bug[] }) {
  return (
    <div className="overflow-hidden rounded-[12px] bg-white">
      <Table className="min-w-[820px]">
        <TableHeader>
          <TableRow className="hover:bg-transparent">
            <TableHead className="pl-5">Bug</TableHead><TableHead>Status</TableHead><TableHead>Self-test said</TableHead>
            <TableHead className="text-right">Checks</TableHead><TableHead>Official result</TableHead><TableHead className="pr-5 text-right">Time</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {bugs.map((b) => (
            <TableRow key={b.id} className={cn(b.status === "cur" && "bg-[rgba(82,102,235,0.05)]", b.status === "waiting" && "text-subdued")}>
              <TableCell className="pl-5">
                <div className="font-mono text-[13.5px] text-ink">{b.id}</div>
                {b.stepTimes.length > 0 && (
                  <div className="mt-1 text-[12px] text-muted-foreground">
                    {b.stepTimes.map((s) => `${s.name.split(" ")[0].toLowerCase()} ${dur(s.secs)}`).join(" · ")}
                  </div>
                )}
              </TableCell>
              <TableCell><StatusBadge b={b} /></TableCell>
              <TableCell>{b.verdict ? <Badge variant={VERDICT[b.verdict]?.[1] ?? "quiet"}>{VERDICT[b.verdict]?.[0] ?? b.verdict}</Badge> : NA}</TableCell>
              <TableCell className="text-right tabular-nums">{b.checks ?? NA}</TableCell>
              <TableCell>
                {b.official == null && b.adjusted ? <AdjustedBadge a={b.adjusted} /> : b.official == null ? NA : b.official === "fixed" ? <Badge variant="ok"><Check className="size-3.5" /> fixed</Badge>
                  : <Badge variant="bad">{b.official === "no_patch" ? "no patch" : "not fixed"}</Badge>}
              </TableCell>
              <TableCell className="pr-5 text-right whitespace-nowrap tabular-nums">{b.secs ? dur(b.secs) : NA}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  )
}

function readTab() { try { return localStorage.getItem("autose.tab") } catch { return null } }

export function Bugs({ d }: { d: RunData }) {
  const [tab, setTab] = useState(() => readTab() ?? "all")
  useEffect(() => { try { localStorage.setItem("autose.tab", tab) } catch { /* private mode */ } }, [tab])
  const projects = d.projects
  const valid = tab === "all" || projects.some((p) => p.name === tab)
  return (
    <Tabs value={valid ? tab : "all"} onValueChange={setTab}>
      <TabsList aria-label="Filter bugs by project">
        <TabsTrigger value="all">All <span className="tabular-nums opacity-60">{d.total}</span></TabsTrigger>
        {projects.map((p) => (
          <TabsTrigger key={p.name} value={p.name}>{p.name} <span className="tabular-nums opacity-60">{p.done}/{p.n}</span></TabsTrigger>
        ))}
      </TabsList>
      <TabsContent value="all" className="overflow-x-auto"><BugTable bugs={d.bugs} /></TabsContent>
      {projects.map((p) => (
        <TabsContent key={p.name} value={p.name} className="overflow-x-auto"><BugTable bugs={d.bugs.filter((b) => b.project === p.name)} /></TabsContent>
      ))}
    </Tabs>
  )
}

export function ByProject({ d }: { d: RunData }) {
  return (
    <div className="overflow-x-auto rounded-[12px] bg-white">
      <Table className="min-w-[560px]">
        <TableHeader>
          <TableRow className="hover:bg-transparent">
            <TableHead className="pl-5">Project</TableHead><TableHead className="text-right">Done</TableHead>
            <TableHead className="text-right">Officially fixed</TableHead><TableHead className="text-right">Self-test could judge</TableHead>
            <TableHead className="pr-5 text-right">Avg per bug</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {d.projects.map((p) => (
            <TableRow key={p.name}>
              <TableCell className="pl-5 font-[480] text-ink">{p.name}</TableCell>
              <TableCell className="text-right tabular-nums">
                <span className="inline-flex items-center gap-3">
                  <span className="hidden h-1.5 w-20 overflow-hidden rounded-full bg-chart-3 sm:block"><i className="block h-full rounded-full bg-blue" style={{ width: `${(100 * p.done) / p.n}%` }} /></span>
                  <span className="w-[72px] text-right">{p.done} of {p.n}</span>
                </span>
              </TableCell>
              <TableCell className="text-right font-[480] tabular-nums text-ink">{p.fixed}</TableCell>
              <TableCell className="text-right tabular-nums">{p.judged}</TableCell>
              <TableCell className="pr-5 text-right tabular-nums">{dur(p.avg)}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  )
}

const TERMS: [string, string][] = [
  ["Self-test said", "The fixer's own check of its last change: fixed, partly fixed, not fixed, or can't tell (nothing in the bug report can show whether the fix works)."],
  ["Official result", "The project's real hidden tests, run in the official environment: the final judge."],
  ["Wrong hand-in", "The self-test said fixed, but the official tests disagree."],
  ["Not graded", "Left out of the official score: even the official fix fails some of the bug's hidden tests here (requests tests that need the internet), so the bug cannot be graded fairly. The score is out of the bugs that can be graded."],
  ["Checks", "How many times the fixer tested its change."],
]

export function Glossary() {
  const [open, setOpen] = useState<number | null>(0)
  return (
    <div className="max-w-[672px] border-b border-silver">
      {TERMS.map(([q, a], k) => (
        <div key={q} className="border-t border-silver">
          <button type="button" aria-expanded={open === k} onClick={() => setOpen(open === k ? null : k)}
            className="t-body-heading flex w-full cursor-pointer items-center justify-between gap-4 pt-6 pb-5 text-left text-ink transition-colors duration-300 hover:text-subdued focus-visible:outline-2 focus-visible:outline-ring">
            {q}<ChevronDown className={cn("size-4 shrink-0 transition-transform duration-300", open === k && "rotate-180")} />
          </button>
          {open === k && <p className="t-body -mt-1 pb-6 text-subdued">{a}</p>}
        </div>
      ))}
    </div>
  )
}

export function LogPanel({ log, height = "h-[min(72vh,760px)]", className }: { log: LogBlock[]; height?: string; className?: string }) {
  let day: string | null = null
  return (
    <aside className={cn("dark", className)}>
      <Card className="flex h-full flex-col overflow-hidden">
        <div className="flex items-baseline justify-between gap-3 px-5 pt-5">
          <h3 className="text-[17px] font-[480]">Log</h3>
          <span className="text-[12px] text-silver">newest first</span>
        </div>
        <p className="px-5 pt-1 pb-3 text-[13px] text-silver">One block per step, with its start time and how long it took.</p>
        <ScrollArea className={cn("border-t border-border [&_[data-radix-scroll-area-viewport]>div]:!block", height)}>
          <div className="px-5 pb-5">
            {log.length === 0 && <p className="pt-4 text-[14px] text-silver">Nothing yet.</p>}
            {log.map((b, k) => {
              const sep = b.day !== day
              day = b.day
              return (
                <div key={`${b.t}-${b.bug}-${b.what}-${k}`}>
                  {sep && <div className="pt-5 pb-1 text-[12px] tracking-[0.04em] text-silver">{b.day}</div>}
                  <div className="border-t border-border py-3 first:border-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className={cn("rounded-[6px] px-1.5 py-0.5 text-[12px] font-[480] tabular-nums",
                        b.state === "cur" ? "bg-blue text-white" : b.state === "fail" ? "bg-bad-bg text-bad" : "bg-[rgba(175,178,206,0.14)] text-pearl")}>
                        {clock(b.t, false, true)}
                      </span>
                      <span className="flex items-center gap-1.5 text-[14px] font-[480]">{b.state === "cur" && <Spinner className="size-3.5" />}{b.what}</span>
                      <span className="ml-auto text-[12px] tabular-nums text-silver">{b.state === "cur" ? "running " : ""}{b.secs != null ? dur(b.secs) : ""}</span>
                      <span className="w-full truncate text-[12px] text-silver">{b.bug}</span>
                    </div>
                    {b.lines.length > 0 && (
                      <pre className="mt-2 max-h-40 overflow-auto rounded-[8px] bg-[rgba(0,0,0,0.25)] px-3 py-2 font-mono text-[11.5px] leading-[1.4] break-words whitespace-pre-wrap text-[#c9cad6]">
                        {b.more > 0 && `… ${b.more} earlier lines\n`}{b.lines.join("\n")}
                      </pre>
                    )}
                  </div>
                </div>
              )
            })}
          </div>
        </ScrollArea>
      </Card>
    </aside>
  )
}

