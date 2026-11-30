import { useEffect, useMemo, useRef, useState, type ReactNode } from "react"
import { ArrowDownIcon, ArrowLeftIcon, ArrowRightIcon, ArrowUpIcon, CheckIcon, CircleCheckIcon, CircleXIcon, CornerDownLeftIcon, FileTextIcon, SearchIcon, TriangleAlertIcon, XIcon, ZapIcon } from "lucide-react"
import { cn } from "@/lib/utils"
import { LOST, type Bug, type Mode } from "@/lib/demo"

/* "Attach a bug report": a command-palette style picker over the 300 bugs. Search, filter tabs (← →), arrow keys to move,
   Enter to attach, and a preview of the highlighted report on the right. */

type Filter = { key: string; label: string; test: (b: Bug) => boolean }
const FILTERS: Filter[] = [
  { key: "all", label: "All", test: () => true },
  { key: "fixed", label: "Fixed", test: (b) => b.lost === "fixed" },
  { key: "locate", label: "Lost at Locate", test: (b) => b.lost === "locate-file" || b.lost === "locate-function" },
  { key: "fix", label: "Lost at Fix", test: (b) => b.lost === "no-patch" || b.lost === "wrong-change" },
  { key: "ready", label: "Ready to run live", test: (b) => b.ready },
]

const outcomeIcon = (b: Bug) => {
  const tone = LOST[b.lost ?? ""]?.[1]
  return tone === "ok" ? <CircleCheckIcon className="size-[18px] text-ok" /> : tone === "warn" ? <TriangleAlertIcon className="size-[18px] text-warn" /> : <CircleXIcon className="size-[18px] text-bad" />
}

export function AttachModal({ bugs, examples, mode, attached, onPick, onClose }: {
  bugs: Bug[]; examples: [Bug, string][]; mode: Mode; attached: string | null; onPick: (b: Bug) => void; onClose: () => void
}) {
  const [q, setQ] = useState("")
  const [f, setF] = useState(mode === "live" ? "ready" : "all")
  const [hi, setHi] = useState(0)
  const input = useRef<HTMLInputElement | null>(null)
  const listRef = useRef<HTMLDivElement | null>(null)
  useEffect(() => { input.current?.focus() }, [])

  /* the list, in sections: examples first (only with no search on "All"), then by project */
  const sections = useMemo(() => {
    const test = FILTERS.find((x) => x.key === f)?.test ?? (() => true)
    const x = q.trim().toLowerCase()
    const match = (b: Bug) => test(b) && (!x || b.id.toLowerCase().includes(x) || b.title.toLowerCase().includes(x))
    const out: { head: string; rows: { b: Bug; hint?: string }[] }[] = []
    if (!x && f === "all" && examples.length) out.push({ head: "Examples · one for each way a run can end", rows: examples.map(([b, hint]) => ({ b, hint })) })
    const by = new Map<string, Bug[]>()
    for (const b of bugs) if (match(b)) by.set(b.project, [...(by.get(b.project) ?? []), b])
    for (const [p, list] of [...by.entries()].sort((a, b) => b[1].length - a[1].length)) out.push({ head: `${p} · ${list.length}`, rows: list.map((b) => ({ b })) })
    return out
  }, [bugs, examples, q, f])
  const flat = useMemo(() => sections.flatMap((s) => s.rows), [sections])
  const cur = flat[Math.min(hi, flat.length - 1)]
  useEffect(() => { setHi(0) }, [q, f])
  useEffect(() => {
    listRef.current?.querySelector<HTMLElement>(`[data-row="${hi}"]`)?.scrollIntoView({ block: "nearest" })
  }, [hi])

  const onKey = (e: React.KeyboardEvent) => {
    if (e.key === "ArrowDown") { e.preventDefault(); setHi((h) => Math.min(h + 1, flat.length - 1)) }
    else if (e.key === "ArrowUp") { e.preventDefault(); setHi((h) => Math.max(h - 1, 0)) }
    else if (e.key === "Enter") { e.preventDefault(); if (cur) onPick(cur.b) }
    else if (e.key === "Escape") { e.preventDefault(); onClose() }
    else if ((e.key === "ArrowLeft" || e.key === "ArrowRight") && (!q || e.altKey)) {
      e.preventDefault()
      const i = FILTERS.findIndex((x) => x.key === f)
      setF(FILTERS[(i + (e.key === "ArrowRight" ? 1 : FILTERS.length - 1)) % FILTERS.length].key)
    }
  }

  let n = -1
  return (
    <div role="dialog" aria-modal="true" aria-label="Attach a bug report" onKeyDown={onKey}
      className="fixed inset-0 z-50 flex items-start justify-center bg-[rgba(23,23,33,0.55)] p-4 pt-[7vh] backdrop-blur-[6px] max-sm:p-0 max-sm:pt-0"
      onMouseDown={(e) => { if (e.target === e.currentTarget) onClose() }}>
      <div className="flex w-full max-w-[1120px] items-start gap-4">
        <div className="flex max-h-[84vh] min-w-0 flex-1 flex-col overflow-hidden rounded-[20px] border bg-popover text-popover-foreground shadow-[0_30px_80px_var(--shadow)] max-sm:max-h-dvh max-sm:rounded-none">
          {/* search */}
          <div className="flex items-center gap-3 px-6 pt-5 pb-3">
            <SearchIcon className="size-5 shrink-0 text-muted-foreground" />
            <input ref={input} value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search bug reports by project, id or title"
              aria-label="Search bug reports" className="h-9 min-w-0 flex-1 bg-transparent text-[18px] text-ink-strong outline-none placeholder:text-muted-foreground" />
            <span className="shrink-0 rounded-full bg-action px-2.5 py-0.5 text-[13px] text-muted-foreground">SWE-bench Lite</span>
            <button type="button" onClick={onClose} aria-label="Close" className="rounded-md p-1 text-muted-foreground hover:bg-action hover:text-ink-strong"><XIcon className="size-5" /></button>
          </div>
          {/* filters */}
          <div className="border-b px-6 pb-3">
            <div role="tablist" aria-label="Filter" className="inline-flex max-w-full flex-wrap gap-1 rounded-[12px] bg-action p-1">
              {FILTERS.map((x) => (
                <button key={x.key} type="button" role="tab" aria-selected={f === x.key} onClick={() => setF(x.key)}
                  className={cn("inline-flex items-center gap-1.5 rounded-[9px] px-3 py-1.5 text-[14px]", f === x.key ? "bg-paper text-ink-strong shadow-[0_0_3px_var(--shadow)]" : "text-muted-foreground hover:text-ink-strong")}>
                  {x.key === "ready" && <ZapIcon className="size-3.5" />}{x.label}
                  <span className="text-[12px] opacity-60">{bugs.filter(x.test).length}</span>
                </button>
              ))}
            </div>
            {mode === "live" && f !== "ready" && <p className="mt-2 mb-0 text-[13px] text-muted-foreground">Live runs start fastest on bugs marked <ZapIcon className="inline size-3.5" /> ready: their environment is already on this computer. Others download it first.</p>}
          </div>
          {/* list */}
          <div ref={listRef} className="min-h-0 flex-1 overflow-y-auto px-3 py-2" role="listbox" aria-label="Bug reports">
            {flat.length === 0 && <p className="px-3 py-8 text-center text-[15px] text-muted-foreground">No bug reports match.</p>}
            {sections.map((s) => (
              <div key={s.head}>
                <div className="px-3 pt-3 pb-1.5 text-[13px] text-muted-foreground">{s.head}</div>
                {s.rows.map(({ b, hint }) => {
                  n++
                  const i = n, on = i === hi, picked = attached === b.id
                  const [lt] = LOST[b.lost ?? ""] ?? ["", ""]
                  return (
                    <button key={`${s.head}-${b.id}`} type="button" data-row={i} role="option" aria-selected={on}
                      onMouseMove={() => setHi(i)} onClick={() => onPick(b)}
                      className={cn("flex w-full items-center gap-3.5 rounded-[12px] px-3 py-2.5 text-left", on && "bg-action")}>
                      <span className={cn("grid size-[22px] shrink-0 place-items-center rounded-[6px] border-[1.5px]", picked ? "border-primary bg-primary text-primary-foreground" : "border-muted-foreground/45")}>
                        {picked && <CheckIcon className="size-3.5" strokeWidth={3} />}
                      </span>
                      <span className="min-w-0 flex-1 truncate text-[16px] text-ink-strong">
                        {hint ? <>{hint} <span className="text-muted-foreground">· {b.title}</span></> : b.title}
                        <span className="ml-1.5 text-[13px] text-muted-foreground">· {b.id}</span>
                      </span>
                      {b.ready && <ZapIcon className="size-4 shrink-0 text-peach" aria-label="ready to run live" />}
                      {on && <CornerDownLeftIcon className="size-4 shrink-0 text-muted-foreground" />}
                      <span className="hidden shrink-0 text-[14px] text-muted-foreground sm:inline">{lt}</span>
                      {outcomeIcon(b)}
                    </button>
                  )
                })}
              </div>
            ))}
          </div>
          {/* keys */}
          <div className="flex flex-wrap items-center gap-x-6 gap-y-2 border-t px-6 py-3 text-[14px] text-muted-foreground max-sm:hidden">
            <span className="flex items-center gap-2">Navigate <Key><ArrowUpIcon /></Key><Key><ArrowDownIcon /></Key></span>
            <span className="flex items-center gap-2">Attach <Key><CornerDownLeftIcon /></Key></span>
            <span className="flex items-center gap-2">Change filter <Key><ArrowLeftIcon /></Key><Key><ArrowRightIcon /></Key></span>
            <span className="ml-auto">The label is how the saved 300-bug run did.</span>
          </div>
        </div>
        {/* preview of the highlighted report */}
        {cur && (
          <aside className="w-[340px] shrink-0 self-center overflow-hidden rounded-[20px] border bg-popover p-3 shadow-[0_30px_80px_var(--shadow)] max-[1100px]:hidden" aria-label="Preview">
            <div className="h-[300px] overflow-hidden rounded-[12px] bg-white px-5 pt-5 text-[#272735] [mask-image:linear-gradient(to_bottom,black_75%,transparent)]">
              <div className="flex items-center gap-2 text-[12px] text-[#535461]"><FileTextIcon className="size-3.5" />bug report</div>
              <div className="mt-2 text-[19px] leading-[1.2] font-[480]">{cur.b.title}</div>
              <div className="mt-2 inline-block rounded-[4px] bg-[#edecf9] px-1.5 py-0.5 font-mono text-[11px] text-[#535461]">{cur.b.id}</div>
              <p className="mt-3 text-[12.5px] leading-[1.5] whitespace-pre-wrap text-[#535461]">{cur.b.report.slice(0, 900)}</p>
            </div>
            <div className="px-2 pt-3 pb-1">
              <div className="truncate text-[16px] text-ink-strong">{cur.b.title}</div>
              <div className="mt-0.5 flex items-center gap-1.5 text-[13px] text-muted-foreground">
                {cur.b.project} · {LOST[cur.b.lost ?? ""]?.[0] ?? "not run"}{cur.b.ready && <> · <ZapIcon className="size-3.5 text-peach" /> ready to run live</>}
              </div>
            </div>
          </aside>
        )}
      </div>
    </div>
  )
}

function Key({ children }: { children: ReactNode }) {
  return <kbd className="grid size-6 place-items-center rounded-[6px] border bg-paper text-muted-foreground [&_svg]:size-3.5">{children}</kbd>
}
