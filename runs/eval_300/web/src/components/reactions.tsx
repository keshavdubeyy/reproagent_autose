import { useEffect, useRef, useState } from "react"
import { Check, X } from "lucide-react"
import happyUrl from "@/assets/celebrate.gif"
import cryUrl from "@/assets/crycat.gif"
import { clock } from "@/lib/format"
import { cn } from "@/lib/utils"
import type { RunData } from "@/types"

/* Reactions to official gradings, shown in the sidebar's empty space (never over the dashboard):
   officially fixed -> the happy GIF and confetti; not fixed / no patch -> the crying cat. Each GIF plays once, start
   to finish, then the card fades out.

   "Already shown" is a time: gradings after it get a reaction. It is kept in window.name (survives a manual reload
   even for a page opened as a local file, where browsers may not keep storage), sessionStorage and localStorage; the
   newest wins. A page opened fresh reacts to gradings from the last 2 minutes only. A grading counts as shown only
   once its GIF has played to the end while the page is visible, so a reload or a hidden tab never swallows one. */

const RECENT = 120
export interface Reaction { id: string; ok: boolean; src: string; ms: number; at: number }

const key = (label: string) => `autose.seenGrade.${label}`

function readSeen(label: string): number | null {
  const vals: number[] = []
  try { const m = JSON.parse(window.name || "{}"); if (typeof m[key(label)] === "number") vals.push(m[key(label)]) } catch { /* not ours */ }
  for (const s of [() => sessionStorage, () => localStorage]) {
    try { const v = Number(s().getItem(key(label))); if (v) vals.push(v) } catch { /* storage blocked */ }
  }
  return vals.length ? Math.max(...vals) : null
}

function writeSeen(label: string, t: number) {
  try {
    let m: Record<string, unknown> = {}
    try { m = JSON.parse(window.name || "{}") } catch { m = {} }
    if (typeof m !== "object" || m === null) m = {}
    m[key(label)] = t
    window.name = JSON.stringify(m)
  } catch { /* ignore */ }
  for (const s of [() => sessionStorage, () => localStorage]) {
    try { s().setItem(key(label), String(t)) } catch { /* storage blocked */ }
  }
}

/* Total play time of one loop of a GIF, from its frame delays (browsers treat delays under 20 ms as 100 ms). */
function gifDuration(b: Uint8Array): number {
  let i = 13, ms = 0
  const skipTable = (flags: number) => { if (flags & 0x80) i += 3 * 2 ** ((flags & 7) + 1) }
  const skipBlocks = () => { for (let n = b[i++]; n; n = b[i++]) i += n }
  skipTable(b[10])
  while (i < b.length) {
    const t = b[i]
    if (t === 0x21) {
      if (b[i + 1] === 0xf9) { const cs = b[i + 4] | (b[i + 5] << 8); ms += (cs < 2 ? 10 : cs) * 10 }
      i += 2; skipBlocks()
    } else if (t === 0x2c) {
      const f = b[i + 9]; i += 10; skipTable(f); i += 1; skipBlocks()
    } else break
  }
  return ms || 3000
}

function dataBytes(url: string): Uint8Array {
  const bin = atob(url.slice(url.indexOf(",") + 1))
  const out = new Uint8Array(bin.length)
  for (let k = 0; k < bin.length; k++) out[k] = bin.charCodeAt(k)
  return out
}
const lengths = new Map<string, number>()
let plays = 0
/* A data: URL that differs per play (an extra media-type parameter), so the browser decodes it as a new image and the
   GIF always starts at frame 1. No blob: or fetch, which local-file (file://) pages can refuse. */
function play(url: string) {
  if (!lengths.has(url)) lengths.set(url, gifDuration(dataBytes(url)))
  plays += 1
  return { src: url.replace(/^data:image\/gif/, `data:image/gif;play=${Date.now()}-${plays}`), ms: lengths.get(url)! }
}

const visible = () => document.visibilityState === "visible"

/* Watches the run data and returns the reaction to show right now (or null), plus whether it is fading out. */
export function useReactions(d: RunData | null) {
  const [queue, setQueue] = useState<{ id: string; ok: boolean; at: number }[]>([])
  const [show, setShow] = useState<Reaction | null>(null)
  const [leaving, setLeaving] = useState(false)
  const [vis, setVis] = useState(visible)
  const queued = useRef<Set<string>>(new Set())
  const busy = useRef(false)
  const label = d?.label ?? ""

  useEffect(() => {
    const on = () => setVis(visible())
    document.addEventListener("visibilitychange", on)
    return () => document.removeEventListener("visibilitychange", on)
  }, [])

  useEffect(() => {
    if (!d) return
    let seen = readSeen(d.label)
    if (seen == null) { seen = Date.now() / 1000 - RECENT; writeSeen(d.label, seen) }
    const since = seen
    const fresh = d.bugs
      .filter((b) => b.official != null && b.gradedAt != null && b.gradedAt > since && !queued.current.has(b.id))
      .sort((a, b) => (a.gradedAt ?? 0) - (b.gradedAt ?? 0))
      .map((b) => ({ id: b.id, ok: b.official === "fixed", at: b.gradedAt as number }))
    if (!fresh.length) return
    fresh.forEach((f) => queued.current.add(f.id))
    setQueue((q) => [...q, ...fresh])
  }, [d])

  useEffect(() => {
    if (busy.current || !queue.length || !vis || !label) return
    busy.current = true
    const { id, ok, at } = queue[0]
    const g = play(ok ? happyUrl : cryUrl)
    setLeaving(false)
    setShow({ id, ok, at, ...g })
    const t1 = window.setTimeout(() => setLeaving(true), g.ms)
    const t2 = window.setTimeout(() => {
      writeSeen(label, Math.max(readSeen(label) ?? 0, at))     // only now does it count as shown
      setShow(null); busy.current = false
      queued.current.delete(id); setQueue((q) => q.slice(1))
    }, g.ms + 450)
    return () => { clearTimeout(t1); clearTimeout(t2) }
  }, [queue, vis, label])

  // hidden mid-play: stop; it replays from the start when the page is visible again
  useEffect(() => {
    if (vis || !show) return
    setShow(null); busy.current = false
  }, [vis, show])

  return { show, leaving }
}

const CONFETTI = ["#5266eb", "#a7b1f4", "#ededf3", "#f3d2b4", "#8fd8ad", "#cfe0ff"]

/* Confetti on a canvas that fills its (sidebar) container: a burst from the card, then a slow fall. */
export function Confetti({ origin, ms }: { origin: { x: number; y: number }; ms: number }) {
  const ref = useRef<HTMLCanvasElement>(null)
  useEffect(() => {
    const cv = ref.current
    if (!cv || window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) return
    const ctx = cv.getContext("2d")!
    const dpr = window.devicePixelRatio || 1
    const W = cv.clientWidth, H = cv.clientHeight
    cv.width = W * dpr; cv.height = H * dpr; ctx.scale(dpr, dpr)
    const ox = origin.x * W, oy = origin.y * H
    const parts = Array.from({ length: 140 }, (_, k) => {
      const a = -Math.PI / 2 + (Math.random() - 0.5) * Math.PI * 1.1
      const v = 4 + Math.random() * 7
      return { x: ox, y: oy, vx: Math.cos(a) * v, vy: Math.sin(a) * v, r: Math.random() * Math.PI, vr: (Math.random() - 0.5) * 0.3,
        w: 4 + Math.random() * 5, h: 7 + Math.random() * 6, c: CONFETTI[k % CONFETTI.length], s: Math.random() * Math.PI * 2 }
    })
    const end = performance.now() + Math.min(ms, 5200)
    let raf = 0
    const tick = (now: number) => {
      ctx.clearRect(0, 0, W, H)
      const fade = Math.max(0, Math.min(1, (end - now) / 900))
      for (const p of parts) {
        p.vy += 0.16; p.vx *= 0.985; p.vy *= 0.985
        p.x += p.vx + Math.sin((now / 300) + p.s) * 0.6; p.y += p.vy; p.r += p.vr
        ctx.save(); ctx.globalAlpha = fade; ctx.translate(p.x, p.y); ctx.rotate(p.r)
        ctx.fillStyle = p.c; ctx.fillRect(-p.w / 2, (-p.h / 2) * Math.abs(Math.cos(now / 200 + p.s)), p.w, p.h * Math.abs(Math.cos(now / 200 + p.s)) + 1)
        ctx.restore()
      }
      if (now < end) raf = requestAnimationFrame(tick)
      else ctx.clearRect(0, 0, W, H)
    }
    tick(performance.now())
    return () => cancelAnimationFrame(raf)
  }, [origin.x, origin.y, ms])
  return <canvas ref={ref} className="pointer-events-none absolute inset-0 z-10 size-full" aria-hidden="true" />
}

/* The card for the sidebar slot. Fills the free height; the GIF scales down to fit. */
export function ReactionCard({ r, leaving, fixed, total, compact = false }: { r: Reaction; leaving: boolean; fixed: number; total: number; compact?: boolean }) {
  return (
    <div role="status" aria-live="polite"
      className={cn("flex min-h-0 w-full flex-col items-center gap-3 rounded-[12px] border p-3 text-center transition-opacity duration-[450ms]", !compact && "max-h-[560px] flex-1",
        r.ok ? "border-[rgba(143,216,173,0.35)] bg-[rgba(143,216,173,0.08)]" : "border-[rgba(242,162,155,0.3)] bg-[rgba(242,162,155,0.07)]",
        leaving ? "opacity-0" : "animate-[m-pop_.45s_cubic-bezier(0,0,.2,1)]", compact && "flex-row text-left")}>
      <img src={r.src} alt={r.ok ? "Happy cat: officially fixed" : "Crying cat: not fixed"}
        className={cn("min-h-0 rounded-[8px] object-contain", compact ? "h-24 w-auto" : "h-0 w-full flex-1")} />
      <div className="shrink-0">
        <div className={cn("inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[12.5px] font-[480]", r.ok ? "bg-ok-bg text-ok" : "bg-bad-bg text-bad")}>
          {r.ok ? <Check className="size-3.5" /> : <X className="size-3.5" />}{r.ok ? "Officially fixed" : "Not fixed"}
        </div>
        <div className="mt-2 font-mono text-[12px] break-all text-pearl">{r.id}</div>
        <div className="mt-0.5 text-[12px] text-silver">{r.ok ? `${fixed} of ${total} fixed so far` : `graded ${clock(r.at, false, true)}`}</div>
        <div className="mt-2 h-[3px] w-full overflow-hidden rounded-full bg-[rgba(175,178,206,0.2)]">
          <i className={cn("block h-full origin-left rounded-full", r.ok ? "bg-[#8fd8ad]" : "bg-[#f2a29b]")} style={{ animation: `m-drain ${r.ms}ms linear forwards` }} />
        </div>
      </div>
    </div>
  )
}

/* Sidebar slot: the card while a reaction plays (with confetti for fixes), otherwise the latest grading, quietly. */
export function SidebarReaction({ d, show, leaving }: { d: RunData; show: Reaction | null; leaving: boolean }) {
  const latest = d.bugs.filter((b) => b.official != null && b.gradedAt != null).sort((a, b) => (b.gradedAt ?? 0) - (a.gradedAt ?? 0))[0]
  return (
    <div className="relative flex min-h-0 flex-1 flex-col justify-center py-4">
      {show ? (
        <ReactionCard r={show} leaving={leaving} fixed={d.fixed} total={d.total} />
      ) : latest ? (
        <div className="rounded-[12px] border border-dashed border-border px-3.5 py-3">
          <div className="text-[12px] text-silver">Latest grading · {clock(latest.gradedAt)}</div>
          <div className="mt-1.5 flex items-center gap-2">
            {latest.official === "fixed" ? <Check className="size-4 shrink-0 text-ok" /> : <X className="size-4 shrink-0 text-bad" />}
            <span className="truncate font-mono text-[12px] text-pearl" title={latest.id}>{latest.id}</span>
          </div>
        </div>
      ) : null}
    </div>
  )
}
