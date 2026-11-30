import { useLayoutEffect, useRef, useState } from "react"
import { ChevronRightIcon } from "lucide-react"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Bubble, BubbleContent } from "@/components/ui/bubble"
import { Message, MessageContent } from "@/components/ui/message"
import { Transcript } from "@/components/Transcript"
import { cn } from "@/lib/utils"
import type { Bug, Session } from "@/lib/demo"

/* Slim header pinned to the top of a chat: the bug, and how it runs. */
export function RunHeader({ s, bug, className }: { s: Session; bug?: Bug; className?: string }) {
  return (
    <header className={cn("sticky top-0 z-20 flex min-h-[60px] items-center gap-4 border-b bg-background/90 px-8 py-2.5 backdrop-blur max-[860px]:top-[57px] max-sm:px-4", className)}>
      <div className="min-w-0 flex-1">
        <div className="flex min-w-0 items-center gap-2">
          {s.running && <span className="pulse m-0 shrink-0" aria-label="Running" />}
          <h1 className="m-0 truncate text-base leading-tight font-semibold text-ink-strong" title={bug?.title}>{bug?.title ?? s.bug}</h1>
        </div>
        <div className="mt-0.5 truncate text-xs text-muted-foreground">
          SWE-bench Lite · {s.bug} · {s.events.find((e) => e.type === "start")?.model ?? "qwen3:14b"} · {s.mode === "live" ? "live run on this machine" : "replay of the saved run"}
        </div>
      </div>
      {s.mode === "replay" && (
        <span role="group" aria-label="Replay speed" className="flex shrink-0 rounded-lg bg-action p-[3px] text-[13px]">
          {[0.5, 1, 2, 4].map((v) => (
            <button key={v} type="button" onClick={() => s.setSpeed(v)} aria-pressed={s.speed === v}
              className={cn("rounded-md px-2 py-0.5 tabular-nums", s.speed === v ? "bg-paper text-ink-strong shadow-sm" : "text-muted-foreground hover:text-ink-strong")}>{v}×</button>
          ))}
        </span>
      )}
    </header>
  )
}

export function RunView({ s, bug, onAgain, onAnother }: { s: Session; bug?: Bug; onAgain: () => void; onAnother: () => void }) {
  const notes = s.events.filter((e) => e.type === "note")
  return (
    <section className="grid min-w-0 gap-[22px] max-sm:gap-[18px]">
      <Message align="end">
        <MessageContent>
          <Bubble variant="secondary" align="end" className="max-w-[min(100%,640px)]">
            <BubbleContent className="rounded-2xl rounded-br-md bg-action px-4 py-3 text-[15px] leading-relaxed text-ink-strong">
              <ClampedReport title={bug?.title} body={bug?.report} />
            </BubbleContent>
          </Bubble>
        </MessageContent>
      </Message>
      {notes.map((n) => <p key={n.seq} className="m-0 text-[13px] leading-relaxed text-muted-foreground">{n.text}</p>)}
      {s.err && <Alert className="rounded-sm border-0 bg-bad-soft px-3.5 py-3"><AlertDescription className="text-[15px] text-ink-strong">{s.err}</AlertDescription></Alert>}
      <Transcript s={s} bug={bug} onAgain={onAgain} onAnother={onAnother} />
    </section>
  )
}

/* The bug report in its bubble: capped at ~8 lines with a fade, and a Show more / Show less toggle when it is longer. */
function ClampedReport({ title, body }: { title?: string; body?: string }) {
  const ref = useRef<HTMLDivElement | null>(null)
  const [long, setLong] = useState(false)
  const [open, setOpen] = useState(false)
  useLayoutEffect(() => {
    const el = ref.current
    if (!el) return
    const check = () => setLong(el.scrollHeight > 232)
    check()
    const ro = new ResizeObserver(check)
    ro.observe(el)
    return () => ro.disconnect()
  }, [title, body])
  return (
    <div>
      <div ref={ref} className={cn("relative whitespace-pre-wrap", long && !open && "max-h-[220px] overflow-hidden [mask-image:linear-gradient(to_bottom,black_60%,transparent)]")}>
        {title && <div className="mb-1 font-semibold">{title}</div>}
        {body}
      </div>
      {long && (
        <button type="button" onClick={() => setOpen(!open)} className="mt-1.5 inline-flex items-center gap-1 text-[13px] font-medium text-muted-foreground hover:text-ink-strong" aria-expanded={open}>
          {open ? "Show less" : "Show more"}
          <ChevronRightIcon className={cn("size-3.5 transition-transform", open ? "-rotate-90" : "rotate-90")} />
        </button>
      )}
    </div>
  )
}
