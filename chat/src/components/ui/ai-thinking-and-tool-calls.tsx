import * as React from "react"
import { Brain, ChevronDown, ChevronRight, FileText, Wrench, type LucideIcon } from "lucide-react"
import { cn } from "@/lib/utils"

/* The agent's thinking and tool calls as one tree: a group header (a running summary that shimmers while the
   agent works and folds the tree), and under it one row per action hanging off a rail (trunk, elbow, branch,
   icon at the tip). Thoughts are rows too; a live thought streams with its newest lines in view.
   Adapted from thinking.md (ai-thinking-and-tool-calls.tsx): same geometry, timings and behaviour, but driven
   by the caller's data (no internal autoplay) and drawn with the Mercury tokens. */

/* geometry (px) */
const GROUP_HEADER_HEIGHT = 28
const ROW_HEIGHT = 32
const CHIPS_TOP_PAD = 2
const TRUNK_X = 12.5
const BEND_RADIUS = 6
const BRANCH_END_X = 28
const ICON_LEFT = 32
const ICON_SIZE = 16
const GUTTER_WIDTH = 48
const TEXT_GAP = 8
const OUTPUT_LINE_HEIGHT = 19
const OUTPUT_MAX_LINES = 24
const THOUGHT_MAX_H = 184
const THOUGHT_FADE = 18
/* timing */
const ROW_STAGGER_MS = 65
const FIRST_ROW_DELAY_MS = 90
const FOLD_CLS = "duration-[140ms] ease-[cubic-bezier(0.23,1,0.32,1)]"

export type TraceNode = {
  id?: string | number
  /** "thought" rows stream their sentences; "tool" rows are one action */
  kind: "thought" | "tool"
  label: string
  icon?: LucideIcon
  /** one-line text after the label */
  detail?: string
  /** a file or function name, shown as a badge */
  file?: string
  /** a command, shown as a mono pill */
  pill?: string
  failed?: boolean
  warn?: boolean
  add?: number
  del?: number
  /** thought text, one entry per line */
  sentences?: string[]
  /** raw output, shown verbatim (mono, capped) when the row is open */
  lines?: string[]
  /** anything else to show when the row is open (a diff, a longer note) */
  body?: React.ReactNode
}

/* ── the rail: one SVG per row so every segment shares one pixel grid ── */
function ActivityRail({ hasPredecessor, continues }: { hasPredecessor: boolean; continues: boolean }) {
  const branchY = ROW_HEIGHT / 2
  const bendY = branchY - BEND_RADIUS
  const stroke = "stroke-border"
  return (
    <svg aria-hidden width={BRANCH_END_X} height={ROW_HEIGHT} className="pointer-events-none absolute inset-y-0 left-0 h-full flex-none overflow-visible">
      {/* incoming trunk; the first row reaches up toward the header chevron so the tree hangs from it */}
      <line x1={TRUNK_X} y1={hasPredecessor ? 0 : -8} x2={TRUNK_X} y2={bendY} strokeWidth={1} className={stroke} />
      {/* elbow + branch, stopping short of the icon */}
      <path d={`M${TRUNK_X} ${bendY} Q${TRUNK_X} ${branchY} ${TRUNK_X + BEND_RADIUS} ${branchY} H${BRANCH_END_X}`} fill="none" strokeWidth={1} className={stroke} />
      {continues && <line x1={TRUNK_X} y1={bendY} x2={TRUNK_X} y2="100%" strokeWidth={1} className={stroke} />}
    </svg>
  )
}

function OutputDetail({ lines: raw }: { lines: string[] }) {
  const lines = [...raw]
  while (lines.length && !lines[lines.length - 1].trim()) lines.pop()
  const more = Math.max(0, lines.length - OUTPUT_MAX_LINES)
  if (!lines.length) return null
  return (
    <div className="flex flex-col overflow-x-auto py-1.5 font-mono text-[12.5px] text-muted-foreground select-text">
      {lines.slice(0, OUTPUT_MAX_LINES).map((l, i) => (
        <div key={i} className="whitespace-pre" style={{ minHeight: OUTPUT_LINE_HEIGHT, lineHeight: `${OUTPUT_LINE_HEIGHT}px` }}>{l || " "}</div>
      ))}
      {more > 0 && <div className="text-[12px]" style={{ lineHeight: `${OUTPUT_LINE_HEIGHT}px` }}>… {more} more lines</div>}
    </div>
  )
}

/* ── one row on the rail: icon at the branch tip, label, a badge/pill/detail, and an optional fold ── */
function ToolChipRow({ first, last, failed, warn, label, labelSuffix, icon, detail, detailItalic, file, pill, isActive, expandable, open, onToggle, body, extraTrail, delay, bodyPadLeft = GUTTER_WIDTH + TEXT_GAP }: {
  first: boolean; last: boolean; failed?: boolean; warn?: boolean; label: string; labelSuffix?: React.ReactNode; icon: React.ReactNode
  detail?: string; detailItalic?: boolean; file?: string; pill?: string; isActive?: boolean; expandable?: boolean; open?: boolean
  onToggle?: () => void; body?: React.ReactNode; extraTrail?: React.ReactNode; delay: number; bodyPadLeft?: number
}) {
  const tone = failed ? "text-bad" : warn ? "text-warn" : "text-muted-foreground"
  return (
    <div className="relative flex w-full flex-col" style={{ animation: "agent-row-in 360ms cubic-bezier(0.16,1,0.3,1) both", animationDelay: `${delay}ms` }}>
      <ActivityRail hasPredecessor={!first} continues={!last || !!open} />
      <span className={cn("absolute z-[1] flex items-center justify-center", tone)}
        style={{ left: ICON_LEFT, top: ROW_HEIGHT / 2 - ICON_SIZE / 2, width: ICON_SIZE, height: ICON_SIZE }}>
        {isActive ? <span aria-hidden className="size-3.5 animate-spin rounded-full border-[1.5px] border-muted-foreground/30 border-t-primary" /> : icon}
      </span>
      <div className="flex min-w-0 flex-1 flex-col" style={{ marginLeft: GUTTER_WIDTH + TEXT_GAP }}>
        <button type="button" disabled={!expandable} aria-expanded={expandable ? open : undefined} onClick={onToggle}
          className={cn("group/chip flex w-full min-w-0 items-center gap-2 text-left", expandable ? "cursor-pointer active:scale-[0.995]" : "cursor-default")}
          style={{ height: ROW_HEIGHT }}>
          <span className={cn("flex h-[18px] shrink-0 items-center text-[13px] leading-[18px] font-medium transition-colors", tone, expandable && !failed && !warn && "group-hover/chip:text-ink-strong")}>
            {label}{labelSuffix && <span className="ml-1.5">{labelSuffix}</span>}
          </span>
          {file ? (
            <span className="flex h-[22px] min-w-0 shrink items-center gap-1.5 overflow-hidden rounded-[6px] bg-action pr-2 pl-px text-[13px] text-ink-strong transition-colors group-hover/chip:bg-muted">
              <span className="flex size-5 shrink-0 items-center justify-center rounded-[4px] bg-paper"><FileText className="size-3.5 text-muted-foreground" aria-hidden /></span>
              <span className="truncate">{file}</span>
            </span>
          ) : pill ? (
            <span className="inline-flex h-[22px] min-w-0 shrink items-center overflow-hidden rounded-[6px] bg-action px-2 font-mono text-[12px] text-ink-strong transition-colors group-hover/chip:bg-muted">
              <span className="truncate">{pill}</span>
            </span>
          ) : detail ? (
            <span className={cn("min-w-0 shrink truncate text-[13.5px] leading-[18px]", failed ? "text-bad" : "text-ink-strong", detailItalic && "text-muted-foreground italic")}>{detail}</span>
          ) : null}
          {extraTrail}
          {expandable && (
            <span className={cn("flex size-[18px] shrink-0 items-center justify-center text-muted-foreground transition-opacity duration-150", open ? "opacity-100" : "opacity-0 group-hover/chip:opacity-100 group-focus-visible/chip:opacity-100")}>
              {open ? <ChevronDown className="size-3.5" aria-hidden /> : <ChevronRight className="size-3.5" aria-hidden />}
            </span>
          )}
        </button>
      </div>
      {expandable && (
        <div className={cn("grid transition-[grid-template-rows,opacity]", FOLD_CLS, open ? "grid-rows-[1fr] opacity-100" : "pointer-events-none grid-rows-[0fr] opacity-0")}>
          <div className="min-h-0 overflow-hidden">
            <div style={{ paddingLeft: bodyPadLeft }}>
              <div className="flex min-w-0 flex-col pb-1">{open && body}</div>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

/* ── a thought: live, it is open with its newest lines in view; settled, it folds to one line ── */
function ThoughtRow({ node, isActive, first, last, delay }: { node: TraceNode; isActive: boolean; first: boolean; last: boolean; delay: number }) {
  const sentences = node.sentences?.length ? node.sentences : [node.detail ?? ""]
  const [manualOpen, setManualOpen] = React.useState(false)
  const [fade, setFade] = React.useState({ top: false, bottom: true })
  const viewport = React.useRef<HTMLDivElement>(null)
  const content = React.useRef<HTMLDivElement>(null)
  const [contentH, setContentH] = React.useState(0)
  React.useEffect(() => {
    const el = content.current
    if (!el) return
    const measure = () => setContentH(el.offsetHeight)
    measure()
    const ro = new ResizeObserver(measure)
    ro.observe(el)
    return () => ro.disconnect()
  }, [])
  const open = isActive || manualOpen
  const capped = contentH > THOUGHT_MAX_H
  const scrollable = !isActive && manualOpen
  React.useEffect(() => {
    const el = viewport.current
    if (!scrollable || !el) return
    el.scrollTop = el.scrollHeight
    setFade({ top: true, bottom: false })
  }, [scrollable])
  const translate = scrollable ? 0 : capped ? THOUGHT_MAX_H - THOUGHT_FADE - contentH : 0
  const mask = capped
    ? `linear-gradient(to bottom, transparent 0, #000 ${scrollable ? (fade.top ? THOUGHT_FADE : 0) : THOUGHT_FADE}px, #000 calc(100% - ${scrollable && fade.bottom ? THOUGHT_FADE : 0}px), transparent 100%)`
    : "none"
  const expandable = sentences.join("").length > 0
  return (
    <ToolChipRow first={first} last={last} warn={node.warn} failed={node.failed} label={node.label} delay={delay}
      icon={node.icon ? <node.icon className="size-4 shrink-0" aria-hidden /> : <Brain className="size-4 shrink-0" aria-hidden />}
      detail={open ? undefined : node.detail} detailItalic isActive={false} expandable={expandable} open={open}
      onToggle={() => !isActive && setManualOpen((v) => !v)} bodyPadLeft={ICON_LEFT + ICON_SIZE}
      body={
        <div className="py-0.5 pl-3">
          <div ref={viewport}
            onScroll={scrollable ? () => { const el = viewport.current; if (el) setFade({ top: el.scrollTop > 1, bottom: el.scrollTop + el.clientHeight < el.scrollHeight - 1 }) } : undefined}
            className={cn("overflow-hidden pr-1", scrollable && "overflow-y-auto [scrollbar-width:none] [&::-webkit-scrollbar]:hidden")}
            style={{ height: capped ? THOUGHT_MAX_H : undefined, WebkitMaskImage: mask, maskImage: mask }}>
            <div ref={content} className="flex flex-col gap-1 transition-transform duration-300 will-change-transform" style={{ transform: `translateY(${translate}px)` }}>
              {sentences.map((line, i) => (
                <p key={i} className="m-0 text-[13.5px] leading-[21px] text-pretty wrap-anywhere text-muted-foreground" style={{ animation: "agent-fade 250ms cubic-bezier(0.23,1,0.32,1) both" }}>{line}</p>
              ))}
            </div>
          </div>
        </div>
      }
    />
  )
}

function TraceRow({ node, isActive, first, last, delay }: { node: TraceNode; isActive: boolean; first: boolean; last: boolean; delay: number }) {
  const [open, setOpen] = React.useState(false)
  const Icon = node.icon ?? Wrench
  const hasBody = !!(node.body || node.lines?.length)
  return (
    <ToolChipRow first={first} last={last} failed={node.failed} warn={node.warn} label={node.label} delay={delay}
      icon={<Icon className="size-4 shrink-0" aria-hidden />} detail={node.detail} file={node.file} pill={node.pill} isActive={isActive}
      expandable={hasBody} open={open} onToggle={hasBody ? () => setOpen((v) => !v) : undefined}
      extraTrail={node.add != null || node.del != null ? (
        <span className="flex shrink-0 items-center gap-1 font-mono text-[12px] font-medium tabular-nums">
          {node.add ? <span className="text-ok">+{node.add}</span> : null}
          {node.del ? <span className="text-bad">−{node.del}</span> : null}
        </span>
      ) : undefined}
      body={<>{node.body}{node.lines?.length ? <OutputDetail lines={node.lines} /> : null}</>}
    />
  )
}

/* ── the group: header (summary, shimmer while working, chevron folds the tree) + the rail tree ── */
export interface ThinkingStateProps extends Omit<React.HTMLAttributes<HTMLDivElement>, "title"> {
  nodes: TraceNode[]
  /** the summary in the header ("Read 4 files · searched twice") */
  title: React.ReactNode
  /** true while the agent is working on this group: the header shimmers, the tree is open, the last row spins */
  working?: boolean
  /** start open even when not working (a user toggle always wins) */
  defaultExpanded?: boolean
  /** only the newest rows are drawn while working; older ones sit behind "n earlier" */
  liveWindow?: number
}

export const ThinkingState = React.forwardRef<HTMLDivElement, ThinkingStateProps>(
  ({ nodes, title, working = false, defaultExpanded, liveWindow = 12, className, ...props }, ref) => {
    const [manual, setManual] = React.useState<boolean | null>(null)
    const [all, setAll] = React.useState(false)
    const expanded = manual ?? (working || !!defaultExpanded)
    /* rows present at first draw stagger in; rows streamed in later appear at once */
    const firstCount = React.useRef(nodes.length)
    const cut = working && !all && nodes.length > liveWindow ? nodes.length - liveWindow : 0
    const shown = nodes.slice(cut)
    return (
      <div ref={ref} className={cn("flex w-full flex-col text-ink-strong", className)} {...props}>
        <button type="button" aria-expanded={expanded} onClick={() => setManual(!expanded)}
          className="group flex w-full cursor-pointer items-center gap-1.5 rounded-[4px] pr-1 text-left text-[13.5px] leading-[18px] text-muted-foreground transition-colors duration-150 hover:text-ink-strong focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
          style={{ height: GROUP_HEADER_HEIGHT }}>
          <span className="relative h-[18px] w-[22px] shrink-0">
            <ChevronDown aria-hidden className={cn("absolute size-3.5 text-muted-foreground transition-transform ease-out", FOLD_CLS)}
              style={{ left: TRUNK_X - 7, top: 2, transform: `rotate(${expanded ? 0 : -90}deg)` }} />
          </span>
          <span className="min-w-0 truncate">{working ? <span className="agent-shimmer font-medium">{title}</span> : title}</span>
        </button>
        <div className={cn("grid transition-[grid-template-rows,opacity] ease-out", FOLD_CLS, expanded ? "grid-rows-[1fr] opacity-100" : "pointer-events-none grid-rows-[0fr] opacity-0")}>
          <div className="min-h-0 overflow-hidden">
            <div className="flex flex-col" style={{ paddingTop: CHIPS_TOP_PAD }}>
              {cut > 0 && (
                <button type="button" onClick={() => setAll(true)} className="h-7 text-left text-[13px] text-muted-foreground hover:text-ink-strong" style={{ paddingLeft: GUTTER_WIDTH + TEXT_GAP }}>
                  Show {cut} earlier
                </button>
              )}
              {shown.map((node, i) => {
                const idx = cut + i
                const first = i === 0 && cut === 0, last = idx === nodes.length - 1
                const isActive = working && last
                const delay = idx < firstCount.current ? FIRST_ROW_DELAY_MS + Math.min(i, 10) * ROW_STAGGER_MS : 0
                return node.kind === "thought"
                  ? <ThoughtRow key={node.id ?? idx} node={node} isActive={isActive} first={first} last={last} delay={delay} />
                  : <TraceRow key={node.id ?? idx} node={node} isActive={isActive} first={first} last={last} delay={delay} />
              })}
            </div>
          </div>
        </div>
      </div>
    )
  },
)
ThinkingState.displayName = "ThinkingState"
