import type { ThemeMode } from "@/theme"
import { useState } from "react"
import { CircleCheckIcon, CircleDashedIcon, CircleDotIcon, CircleXIcon, EllipsisIcon, MonitorIcon, MoonIcon, PanelLeftIcon, PlusIcon, SearchIcon, SunIcon, Trash2Icon, TriangleAlertIcon, XIcon } from "lucide-react"
import { cn } from "@/lib/utils"
import { Menu, MenuContent, MenuItem, MenuTrigger } from "@/components/ui/menu"
import type { Recent } from "@/lib/demo"

/* The ReproAgent mark (same as the results dashboard): an orbit with one blue point. */
export function Mark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" className={cn("size-6 shrink-0", className)} aria-hidden="true">
      <circle cx="12" cy="12" r="8.5" fill="none" stroke="currentColor" strokeOpacity="0.35" />
      <ellipse cx="12" cy="12" rx="10.5" ry="4" fill="none" stroke="currentColor" strokeOpacity="0.6" transform="rotate(-24 12 12)" />
      <circle cx="18.6" cy="7.6" r="1.8" fill="#5266eb" />
    </svg>
  )
}

export function Brand({ className }: { className?: string }) {
  return (
    <div className={cn("flex items-center gap-2.5 text-[19px] leading-tight font-[480] tracking-[0.01em] text-ink-strong", className)}>
      <Mark />ReproAgent
    </div>
  )
}

/* One status glyph per chat. */
export function RunGlyph({ r, running, className }: { r: Recent; running?: boolean; className?: string }) {
  const cls = cn("size-4 shrink-0", className)
  if (running) return <CircleDotIcon className={cn(cls, "animate-pulse text-peach")} />
  if (r.ok === true) return <CircleCheckIcon className={cn(cls, "text-ok")} />
  if (r.ok === false && /Not graded/.test(r.headline)) return <TriangleAlertIcon className={cn(cls, "text-warn")} />
  if (r.ok === false) return <CircleXIcon className={cn(cls, "text-bad")} />
  return <CircleDashedIcon className={cn(cls, "text-muted-foreground")} />
}

const navRow = "flex w-full items-center gap-3 rounded-lg px-3 py-2 text-left text-[15px] text-ink-strong hover:bg-action"

export function SideContent({ recents, current, running, onNew, onPick, onDelete, themeMode, onSetTheme, onCollapse, live, model }: {
  recents: Recent[]; current: string | null; running: boolean; onNew: () => void; onPick: (r: Recent) => void; onDelete: (id: string) => void
  themeLabel: string; onTheme: () => void; themeMode: ThemeMode; onSetTheme: (m: ThemeMode) => void; onCollapse?: () => void; live: boolean; model: string
}) {
  const [searching, setSearching] = useState(false)
  const [q, setQ] = useState("")
  const x = q.trim().toLowerCase()
  const rows = recents.filter((r) => !x || r.title.toLowerCase().includes(x) || r.id.toLowerCase().includes(x) || r.headline.toLowerCase().includes(x))

  return (
    <div className="flex h-full min-h-0 flex-col px-2.5 pt-4 pb-2.5">
      <div className="flex items-center justify-between gap-2 px-2 pb-4">
        <Brand />
        {onCollapse && (
          <button type="button" onClick={onCollapse} className="rounded-md p-1.5 text-muted-foreground hover:bg-action hover:text-ink-strong" aria-label="Hide sidebar">
            <PanelLeftIcon className="size-[18px]" />
          </button>
        )}
      </div>

      <nav className="grid gap-0.5">
        <button type="button" onClick={onNew} className={cn(navRow, !current && "bg-action")}>
          <PlusIcon className="size-[18px]" /> New chat
        </button>
        {searching ? (
          <div className={cn(navRow, "bg-action")}>
            <SearchIcon className="size-[18px] shrink-0" />
            <input autoFocus value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => e.key === "Escape" && (setQ(""), setSearching(false))}
              placeholder="Search chats" className="min-w-0 flex-1 bg-transparent outline-none placeholder:text-muted-foreground" />
            <button type="button" onClick={() => (setQ(""), setSearching(false))} aria-label="Clear search" className="text-muted-foreground hover:text-ink-strong">
              <XIcon className="size-4" />
            </button>
          </div>
        ) : (
          <button type="button" onClick={() => setSearching(true)} className={navRow}>
            <SearchIcon className="size-[18px]" /> Search
          </button>
        )}
      </nav>

      <div className="px-3 pt-6 pb-1.5 text-[13px] font-medium text-muted-foreground">{x ? `Results (${rows.length})` : "Recents"}</div>
      <div className="grid min-h-0 flex-1 grid-cols-[minmax(0,1fr)] content-start gap-px overflow-x-hidden overflow-y-auto" role="list">
        {rows.length === 0 && <div className="px-3 py-2 text-sm text-muted-foreground">{x ? "No matching chats" : "No chats yet"}</div>}
        {rows.map((r) => (
          <RunRow key={r.id} r={r} active={current === r.id} running={running && current === r.id} onPick={onPick} onDelete={onDelete} />
        ))}
      </div>

      <div className="mt-2 flex items-center gap-2.5 border-t px-2 pt-3">
        <span className="grid size-8 place-items-center rounded-full bg-primary text-[13px] font-semibold text-primary-foreground">q3</span>
        <div className="min-w-0 flex-1 leading-tight">
          <div className="truncate text-[15px] text-ink-strong">{live ? model : "qwen3:14b"}</div>
          <div className="text-xs text-muted-foreground">Local · {live ? "live runs on, replays use qwen3:14b" : "replay only"}</div>
        </div>
      </div>
      {/* Light / Dark / Auto (follows the computer) */}
      <div role="radiogroup" aria-label="Theme" className="mx-2 mt-2.5 grid grid-cols-3 rounded-[10px] bg-action p-[3px] text-[13px]">
        {([["light", "Light", SunIcon], ["dark", "Dark", MoonIcon], ["auto", "Auto", MonitorIcon]] as const).map(([m, label, Icon]) => (
          <button key={m} type="button" role="radio" aria-checked={themeMode === m} onClick={() => onSetTheme(m)}
            title={m === "auto" ? "Follow this computer's setting" : `${label} theme`}
            className={cn("flex items-center justify-center gap-1.5 rounded-[8px] py-1", themeMode === m ? "bg-paper text-ink-strong shadow-[0_0_3px_var(--shadow)]" : "text-muted-foreground hover:text-ink-strong")}>
            <Icon className="size-3.5" />{label}
          </button>
        ))}
      </div>
    </div>
  )
}

/* One past chat: title truncated; on hover the status icon swaps for a ⋯ menu with Delete. */
function RunRow({ r, active, running, onPick, onDelete }: { r: Recent; active: boolean; running: boolean; onPick: (r: Recent) => void; onDelete: (id: string) => void }) {
  const [menu, setMenu] = useState(false)
  return (
    <div role="listitem" className={cn("group relative flex min-w-0 items-center rounded-lg hover:bg-action", (active || menu) && "bg-action")}>
      <button type="button" title={`${r.title} · ${r.headline || r.id}`} onClick={() => onPick(r)} aria-current={active ? "true" : undefined}
        className="min-w-0 flex-1 truncate py-[7px] pr-9 pl-3 text-left text-[15px] text-ink-strong">
        {r.title}
      </button>
      <span className={cn("pointer-events-none absolute right-3 group-hover:hidden", menu && "hidden")}>
        <RunGlyph r={r} running={running} className="opacity-80" />
      </span>
      <Menu open={menu} onOpenChange={setMenu}>
        <MenuTrigger className="absolute right-1.5 hidden rounded-md p-1 text-muted-foreground group-hover:block hover:bg-canvas hover:text-ink-strong focus-visible:block data-[state=open]:block data-[state=open]:text-ink-strong" aria-label={`More for ${r.title}`}>
          <EllipsisIcon className="size-4" />
        </MenuTrigger>
        <MenuContent align="start" className="min-w-[160px]">
          <MenuItem className="items-center text-bad data-highlighted:bg-bad-soft" onSelect={() => onDelete(r.id)}>
            <Trash2Icon className="size-4" /> Remove from list
          </MenuItem>
        </MenuContent>
      </Menu>
    </div>
  )
}
