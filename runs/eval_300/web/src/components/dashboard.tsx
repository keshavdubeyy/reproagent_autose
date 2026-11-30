import { Activity, AlertTriangle, ArrowUpRight, Blocks, Check, GitBranch, LayoutDashboard, ListTree, MessageSquare, ScrollText, X } from "lucide-react"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Separator } from "@/components/ui/separator"
import { Legend, ProgressChart, ProjectBars } from "@/components/charts"
import { Bugs, ByProject, Glossary, LogPanel, Spinner } from "@/components/live"
import { Funnel, Heatmap } from "@/components/pipeline"
import { Landscape } from "@/components/scenes"
import { clock, dur, durShort, pct } from "@/lib/format"
import { cn } from "@/lib/utils"
import type { RunData } from "@/types"
import { Confetti, SidebarReaction, type Reaction } from "@/components/reactions"

export type Page = "overview" | "how" | "bugs" | "pipeline" | "log"
export const PAGES: { key: Page; label: string; icon: typeof Activity }[] = [
  { key: "overview", label: "Overview", icon: LayoutDashboard },
  { key: "how", label: "How it works", icon: Blocks },
  { key: "bugs", label: "Bugs", icon: ListTree },
  { key: "pipeline", label: "Pipeline", icon: GitBranch },
  { key: "log", label: "Log", icon: ScrollText },
]

/* The agent chat is its own app (chat/), served by runs/demo/demo_server.py at "/" (this page is at /dashboard there). */
export const CHAT_URL = location.protocol.startsWith("http") && location.pathname.startsWith("/dashboard") ? "/" : "http://127.0.0.1:8770/"

export function Mark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" className={cn("size-6", className)} aria-hidden="true">
      <circle cx="12" cy="12" r="8.5" fill="none" stroke="#ededf3" strokeOpacity="0.35" />
      <ellipse cx="12" cy="12" rx="10.5" ry="4" fill="none" stroke="#ededf3" strokeOpacity="0.6" transform="rotate(-24 12 12)" />
      <circle cx="18.6" cy="7.6" r="1.8" fill="#5266eb" />
    </svg>
  )
}

function RunStatus({ d }: { d: RunData }) {
  return d.running
    ? <span className="inline-flex items-center gap-2 text-[13px] text-[#8fd8ad]"><span className="m-breathe size-2 rounded-full bg-[#8fd8ad]" />Running</span>
    : <span className="inline-flex items-center gap-2 text-[13px] text-silver"><span className="size-2 rounded-full bg-silver" />{d.ended ? "Finished" : "Not running"}</span>
}

export function Sidebar({ d, page, show, leaving }: { d: RunData; page: Page; show: Reaction | null; leaving: boolean }) {
  return (
    <aside className="dark sticky top-0 hidden h-screen w-[248px] shrink-0 flex-col overflow-hidden bg-canvas px-4 py-5 text-pearl lg:flex">
      <a href="#overview" className="flex items-center gap-2.5 px-2 text-[17px] font-[480] tracking-[0.01em]"><Mark />ReproAgent</a>
      <nav aria-label="Dashboard" className="mt-8 flex flex-col gap-1">
        {PAGES.map(({ key, label, icon: Icon }) => (
          <a key={key} href={`#${key}`} aria-current={page === key ? "page" : undefined}
            className={cn("t-action flex h-10 items-center gap-3 rounded-[40px] px-3.5 transition-colors duration-300",
              page === key ? "bg-[rgba(156,180,232,0.2)] text-pearl" : "text-silver hover:bg-[rgba(156,180,232,0.08)] hover:text-pearl")}>
            <Icon className="size-[18px]" />{label}
            {key === "bugs" && <span className="ml-auto text-[12px] tabular-nums text-silver">{d.done}/{d.total}</span>}
            {key === "log" && d.problems.length > 0 && <span className="ml-auto rounded-full bg-bad-bg px-2 text-[12px] text-bad">{d.problems.length}</span>}
          </a>
        ))}
        <a href={CHAT_URL} className="t-action flex h-10 items-center gap-3 rounded-[40px] px-3.5 text-silver transition-colors duration-300 hover:bg-[rgba(156,180,232,0.08)] hover:text-pearl">
          <MessageSquare className="size-[18px]" />Agent chat<ArrowUpRight className="ml-auto size-4" />
        </a>
      </nav>
      <SidebarReaction d={d} show={show} leaving={leaving} />
      {show?.ok && !leaving && <Confetti key={show.src} origin={{ x: 0.5, y: 0.5 }} ms={show.ms} />}
      <div className="flex shrink-0 flex-col gap-4">
        <div className="rounded-[12px] bg-panel p-4">
          <RunStatus d={d} />
          <div className="mt-3 truncate font-mono text-[12.5px] text-pearl" title={d.label}>{d.label}</div>
          <div className="mt-1 text-[12.5px] text-silver">qwen3:14b · final fixer</div>
          <Separator className="my-3 bg-border" />
          <dl className="grid grid-cols-2 gap-y-1.5 text-[12.5px]">
            <dt className="text-silver">Started</dt><dd className="text-right tabular-nums">{d.t0 ? clock(d.t0, true) : "—"}</dd>
            <dt className="text-silver">Free disk</dt><dd className="text-right tabular-nums">{d.freeGb.toFixed(0)} GB</dd>
          </dl>
        </div>
      </div>
    </aside>
  )
}

export function Topbar({ d, page, left }: { d: RunData; page: Page; left: number }) {
  const title = PAGES.find((p) => p.key === page)?.label
  return (
    <header className="sticky top-0 z-30 border-b border-[rgba(39,39,53,0.1)] bg-[rgba(247,246,253,0.85)] backdrop-blur-[20px]">
      <div className="flex h-16 items-center gap-4 px-4 sm:px-6">
        <a href="#overview" className="dark flex size-9 items-center justify-center rounded-full bg-canvas lg:hidden" aria-label="ReproAgent"><Mark className="size-5" /></a>
        <div className="min-w-0">
          <h1 className="text-[20px] font-[480] leading-tight tracking-[0.01em] text-ink">{title}</h1>
          <p className="truncate text-[12.5px] text-subdued">300 SWE-bench Lite bugs · located, fixed, self-tested, then graded by hidden tests</p>
        </div>
        <div className="ml-auto flex items-center gap-2">
          <span className="hidden items-center gap-2 rounded-full bg-white px-3.5 py-2 text-[13px] text-subdued shadow-[0_0_3px_rgba(28,28,35,0.09)] sm:inline-flex">
            {d.refresh ? <><span className="m-breathe size-1.5 rounded-full bg-blue" />Updated {clock(d.updated, false, true)} · next in {left} s</> : <>Final · {clock(d.updated, true)}</>}
          </span>
        </div>
      </div>
      <nav aria-label="Dashboard" className="flex gap-1 overflow-x-auto px-4 pb-2 lg:hidden">
        {PAGES.map(({ key, label }) => (
          <a key={key} href={`#${key}`} className={cn("t-action rounded-[40px] px-3.5 py-2 text-[14px] whitespace-nowrap", page === key ? "bg-white text-ink shadow-[0_0_3px_rgba(28,28,35,0.09)]" : "text-subdued")}>{label}</a>
        ))}
        <a href={CHAT_URL} className="t-action rounded-[40px] px-3.5 py-2 text-[14px] whitespace-nowrap text-subdued">Agent chat ↗</a>
      </nav>
    </header>
  )
}

function Kpi({ label, value, sub, bar, tone }: { label: string; value: React.ReactNode; sub?: React.ReactNode; bar?: number; tone?: "ok" | "bad" }) {
  return (
    <Card className="flex flex-col justify-between gap-3 p-5 shadow-[0_0_3px_rgba(28,28,35,0.06)]">
      <span className="text-[13px] text-subdued">{label}</span>
      <span className={cn("text-[32px] font-[480] leading-none tracking-[0.005em] tabular-nums text-ink", tone === "ok" && "text-ok", tone === "bad" && "text-bad")}>{value}</span>
      {bar != null && <span className="h-1.5 overflow-hidden rounded-full bg-chart-3"><i className="block h-full rounded-full bg-blue" style={{ width: `${bar}%` }} /></span>}
      {sub && <span className="text-[12.5px] text-subdued">{sub}</span>}
    </Card>
  )
}

export function Kpis({ d }: { d: RunData }) {
  return (
    <div className="grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-6">
      <Kpi label="Bugs done" value={<>{d.done}<span className="text-[18px] text-subdued"> / {d.total}</span></>} bar={(100 * d.done) / d.total} sub={`${pct(d.done, d.total, 1)}% complete`} />
      <Kpi label="Officially fixed" value={d.fixed} tone={d.fixed ? "ok" : undefined} sub={`${pct(d.fixed, d.done, 1)}% of done · ${pct(d.fixed, d.gradable ?? d.total, 1)}% of ${d.gradable ?? d.total}`} />
      <Kpi label="Self-test could judge" value={d.judged} sub="not “can't tell”" />
      <Kpi label="Wrong hand-ins" value={d.wrong} tone={d.wrong ? "bad" : undefined} sub="self-test said fixed, tests said no" />
      <Kpi label="Average per bug" value={durShort(d.avg)} sub={d.t0 ? `${durShort(d.updated - d.t0)} elapsed` : undefined} />
      <Kpi label="Expected finish" value={d.eta ? clock(d.eta) : "—"} sub={d.eta ? `${clock(d.eta, true).split(" ")[0]} · ${durShort(d.left)} left` : d.ended ? "run finished" : undefined} />
    </div>
  )
}

export function NowPanel({ d }: { d: RunData }) {
  const c = d.current
  return (
    <Card className="dark overflow-hidden bg-panel">
      <div className="relative h-[196px] overflow-hidden">
        <Landscape progress={d.total ? d.done / d.total : 0} />
        <div className="relative flex h-full flex-col justify-between p-5">
          <div className="flex flex-wrap items-center gap-2">
            {c ? <Badge className="border-[rgba(175,178,206,0.36)] bg-[rgba(175,178,206,0.2)] text-pearl backdrop-blur-[20px]"><Spinner className="size-3.5" />Now running</Badge>
              : <Badge variant={d.ended ? "ok" : "quiet"}>{d.ended ? "Finished" : d.running ? "Starting" : "Not running"}</Badge>}
            {c && <span className="text-[13px] text-[#dcdce6]">bug {c.index} of {d.total} · {c.project}</span>}
          </div>
          <div>
            <h2 className="font-mono text-[22px] leading-tight break-all text-pearl">{c ? c.id : d.ended ? "All bugs done" : "Waiting for the first bug"}</h2>
            {c?.step && <p className="mt-1 text-[14px] text-[#dcdce6]">Step {c.step} of {c.track.length}: {c.stepName}</p>}
          </div>
        </div>
      </div>
      {c && (
        <ol className="grid grid-cols-2 gap-px bg-border sm:grid-cols-4">
          {c.track.map((s, k) => (
            <li key={s.key} className={cn("bg-panel px-3.5 py-3", s.state === "cur" && "bg-[#262a45]", s.state === "todo" && "opacity-50")}>
              <div className="flex items-center gap-1.5 text-[11.5px] text-silver">
                {s.state === "done" ? <Check className="size-3.5 text-ok" /> : s.state === "fail" ? <X className="size-3.5 text-bad" />
                  : s.state === "cur" ? <Spinner className="size-3.5 text-[#9fb0ff]" /> : <span className="tabular-nums">{k + 1}</span>}
                <span className="ml-auto tabular-nums">{s.secs != null && s.secs >= 1 ? dur(s.secs) : ""}</span>
              </div>
              <div className="mt-1 truncate text-[13.5px] font-[480] text-pearl">{s.name}</div>
            </li>
          ))}
        </ol>
      )}
    </Card>
  )
}

export function RateCard({ d }: { d: RunData }) {
  const fixed = d.fixed, total = d.total
  const r = 62, C = 2 * Math.PI * r, f = total ? fixed / total : 0, df = total ? d.done / total : 0
  const projected = d.done ? Math.round((total * fixed) / d.done) : 0
  const g = d.gradable ?? total, gd = d.gradableDone ?? d.done
  const projectedG = gd ? Math.round((g * fixed) / gd) : 0
  return (
    <Card className="dark relative overflow-hidden bg-canvas">
      <svg viewBox="0 0 200 200" className="pointer-events-none absolute -top-6 -right-10 size-[260px]" aria-hidden="true">
        <defs><filter id="rc-b" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="6" /></filter>
          <radialGradient id="rc-g"><stop offset="0" stopColor="#d8f1ff" stopOpacity="0.14" /><stop offset="1" stopColor="#d8f1ff" stopOpacity="0" /></radialGradient></defs>
        <circle cx="100" cy="100" r="96" fill="url(#rc-g)" />
        <ellipse cx="100" cy="100" rx="92" ry="30" fill="none" stroke="#ededf3" strokeOpacity="0.14" transform="rotate(-20 100 100)" />
        <ellipse cx="100" cy="100" rx="84" ry="44" fill="none" stroke="#ededf3" strokeOpacity="0.1" transform="rotate(28 100 100)" />
        <circle cx="100" cy="100" r={r} fill="none" stroke="#ededf3" strokeOpacity="0.1" strokeWidth="2" />
        <circle cx="100" cy="100" r={r} fill="none" stroke="#9fb0ff" strokeOpacity="0.4" strokeWidth="2" strokeDasharray={`${df * C} ${C}`} transform="rotate(-90 100 100)" strokeLinecap="round" />
        <circle cx="100" cy="100" r={r} fill="none" stroke="#cfe0ff" strokeWidth="7" strokeOpacity="0.6" filter="url(#rc-b)" strokeDasharray={`${f * C} ${C}`} transform="rotate(-90 100 100)" />
        <circle cx="100" cy="100" r={r} fill="none" stroke="#ededf3" strokeWidth="2.5" strokeDasharray={`${Math.max(f * C, 0.01)} ${C}`} transform="rotate(-90 100 100)" strokeLinecap="round" />
      </svg>
      <CardContent className="relative flex h-full flex-col justify-between gap-6">
        <div>
          <p className="text-[13px] text-silver">Final bug fix rate</p>
          <p className="mt-3 text-[56px] font-[480] leading-none tabular-nums text-pearl">{pct(fixed, total, 1)}<span className="text-[24px] text-silver">%</span></p>
          <p className="mt-2 text-[14px] text-silver">{fixed} of {total} bugs, graded by hidden tests</p>
          {g < total && (
            <p className="mt-3 text-[14px] text-silver" title={`${total - g} bugs can't be graded here: even the official fix fails some of their hidden tests (requests tests that need the internet)`}>
              <span className="text-[22px] font-[480] tabular-nums text-pearl">{pct(fixed, g, 1)}%</span> · {fixed} of {g} gradable bugs
            </p>
          )}
        </div>
        <div className="grid grid-cols-2 gap-4 border-t border-border pt-4">
          <div><div className="text-[12px] text-silver">Of bugs done</div><div className="mt-1 text-[18px] font-[480] tabular-nums">{pct(fixed, d.done, 1)}%</div></div>
          <div><div className="text-[12px] text-silver">At this rate</div><div className="mt-1 text-[18px] font-[480] tabular-nums">≈ {projected} <span className="text-[13px] text-silver">/ {total}</span></div></div>
          {g < total && <>
            <div><div className="text-[12px] text-silver">Of gradable bugs done</div><div className="mt-1 text-[18px] font-[480] tabular-nums">{pct(fixed, gd, 1)}%</div></div>
            <div><div className="text-[12px] text-silver">At this rate</div><div className="mt-1 text-[18px] font-[480] tabular-nums">≈ {projectedG} <span className="text-[13px] text-silver">/ {g}</span></div></div>
          </>}
        </div>
      </CardContent>
    </Card>
  )
}

function Problems({ d }: { d: RunData }) {
  return (
    <Card>
      <CardHeader><CardTitle>Problems</CardTitle><CardDescription>Steps that exited with an error.</CardDescription></CardHeader>
      <CardContent className="flex flex-col gap-2">
        {d.problems.length ? d.problems.map((p, k) => (
          <div key={k} className="flex flex-wrap items-center gap-2 rounded-[10px] bg-bad-bg px-3.5 py-2.5 text-[13.5px]">
            <AlertTriangle className="size-4 text-bad" /><span className="font-mono text-[12.5px] text-ink">{p.bug}</span>
            <span className="text-subdued">“{p.step}” failed (exit {p.rc})</span>
          </div>
        )) : <p className="flex items-center gap-2 text-[14px] text-subdued"><Check className="size-4 text-ok" />None so far.</p>}
      </CardContent>
    </Card>
  )
}

function ChartCard({ title, desc, children, className }: { title: string; desc: string; children: React.ReactNode; className?: string }) {
  return (
    <Card className={className}>
      <CardHeader><CardTitle>{title}</CardTitle><CardDescription>{desc}</CardDescription></CardHeader>
      <CardContent>{children}</CardContent>
    </Card>
  )
}

export function Overview({ d }: { d: RunData }) {
  return (
    <div className="flex flex-col gap-4">
      <Kpis d={d} />
      <div className="grid gap-4 xl:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
        <NowPanel d={d} />
        <RateCard d={d} />
      </div>
      <div className="grid gap-4 xl:grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)]">
        <ChartCard title="Progress and finish time" desc="Bugs done over time; the dashed line projects the current pace.">
          <ProgressChart times={d.doneTimes} total={d.total} t0={d.t0} eta={d.eta} />
        </ChartCard>
        <ChartCard title="Per project" desc="Officially fixed, done but not fixed, and not run yet.">
          <div className="flex flex-col gap-4"><Legend /><ProjectBars rows={d.pipeline.per_project} /></div>
        </ChartCard>
      </div>
      <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)]">
        <Funnel d={d} />
        <div className="flex flex-col gap-4">
          <LogPanel log={d.log.slice(0, 12)} height="h-[420px]" />
          <Problems d={d} />
        </div>
      </div>
    </div>
  )
}

export function BugsPage({ d }: { d: RunData }) {
  return (
    <div className="flex flex-col gap-4">
      <Kpis d={d} />
      <ChartCard title="By project" desc="Progress, fixes and average time for each project.">
        <ByProject d={d} />
      </ChartCard>
      <ChartCard title="Every bug" desc="Filter by project. Times under each bug are the steps that took five seconds or more.">
        <Bugs d={d} />
      </ChartCard>
      <ChartCard title="What the words mean" desc="How to read the columns above.">
        <Glossary />
      </ChartCard>
    </div>
  )
}

export function PipelinePage({ d }: { d: RunData }) {
  return (
    <div className="flex flex-col gap-4">
      <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)]">
        <Funnel d={d} />
        <div className="flex flex-col gap-4">
          <RateCard d={d} />
          <ChartCard title="Per project" desc="Officially fixed, done but not fixed, and not run yet.">
            <div className="flex flex-col gap-4"><Legend /><ProjectBars rows={d.pipeline.per_project} /></div>
          </ChartCard>
        </div>
      </div>
      <Heatmap d={d} />
    </div>
  )
}

export function LogPage({ d }: { d: RunData }) {
  return (
    <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,1fr)_360px]">
      <LogPanel log={d.log} height="h-[calc(100vh-180px)]" />
      <div className="flex flex-col gap-4">
        <NowPanel d={d} />
        <Problems d={d} />
      </div>
    </div>
  )
}
