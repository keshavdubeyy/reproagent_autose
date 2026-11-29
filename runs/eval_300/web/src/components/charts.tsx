import { useRef, useState } from "react"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { clock } from "@/lib/format"
import type { PipelineProject } from "@/types"

export const SERIES = [
  { key: "fixed", label: "Officially fixed", cls: "bg-chart-1" },
  { key: "done", label: "Done, not fixed", cls: "bg-chart-2" },
  { key: "todo", label: "Not run yet", cls: "bg-chart-3" },
] as const

export function Legend() {
  return (
    <div className="flex flex-wrap gap-x-5 gap-y-2 text-[14px] text-muted-foreground">
      {SERIES.map((s) => (
        <span key={s.key} className="inline-flex items-center gap-2">
          <i className={`inline-block size-3 rounded-[3px] ${s.cls}`} /> {s.label}
        </span>
      ))}
    </div>
  )
}

/* One stacked bar per project: fixed / done but not fixed / not run yet, scaled to the largest project. */
export function ProjectBars({ rows }: { rows: PipelineProject[] }) {
  const max = Math.max(1, ...rows.map((r) => r.n))
  return (
    <div className="flex flex-col gap-2.5">
      {rows.map((r) => {
        const fixed = r.counts.resolved ?? 0
        const segs = [
          { n: fixed, cls: "bg-chart-1", name: "officially fixed" },
          { n: r.done - fixed, cls: "bg-chart-2", name: "done, not fixed" },
          { n: r.n - r.done, cls: "bg-chart-3", name: "not run yet" },
        ].filter((s) => s.n > 0)
        return (
          <div key={r.name} className="grid grid-cols-[104px_minmax(0,1fr)_72px] items-center gap-3 text-[14px]">
            <span className="truncate text-right text-ink">{r.name}</span>
            <div className="flex h-5 gap-[2px]" style={{ width: `${(100 * r.n) / max}%` }}>
              {segs.map((s) => (
                <Tooltip key={s.name}>
                  <TooltipTrigger asChild>
                    <span className={`h-full min-w-[3px] rounded-[4px] ${s.cls} transition-opacity hover:opacity-80`}
                      style={{ flex: s.n }} aria-label={`${r.name}: ${s.n} ${s.name}`} />
                  </TooltipTrigger>
                  <TooltipContent><b className="font-[480]">{r.name}</b> · {s.n} {s.name} <span className="text-silver">of {r.n}</span></TooltipContent>
                </Tooltip>
              ))}
            </div>
            <span className="tabular-nums text-muted-foreground">{r.done ? `${fixed}/${r.done} fixed` : "—"}</span>
          </div>
        )
      })}
    </div>
  )
}

/* Bugs done over time, with a dashed projection to the last bug at the current pace, and a hover crosshair. */
export function ProgressChart({ times, total, t0, eta }: { times: number[]; total: number; t0: number | null; eta: number | null }) {
  const ref = useRef<SVGSVGElement>(null)
  const [hover, setHover] = useState<number | null>(null)
  if (!t0 || !times.length) return <p className="t-small text-muted-foreground">The chart appears once the first bug is done.</p>
  const W = 640, H = 240, L = 44, R = 16, T = 14, B = 30
  const tEnd = Math.max(eta ?? times[times.length - 1], times[times.length - 1]) + 1
  const x = (t: number) => L + ((W - L - R) * (t - t0)) / (tEnd - t0)
  const y = (n: number) => T + (H - T - B) * (1 - n / total)
  const pts: [number, number][] = [[x(t0), y(0)], ...times.map((t, k) => [x(t), y(k + 1)] as [number, number])]
  const line = "M" + pts.map(([a, b]) => `${a.toFixed(1)},${b.toFixed(1)}`).join(" L")
  const area = `${line} L${pts[pts.length - 1][0].toFixed(1)},${y(0)} Z`
  const step = total >= 200 ? 50 : total >= 50 ? 10 : 5
  const grid = Array.from({ length: Math.floor(total / step) + 1 }, (_, k) => k * step)
  const ticks = Array.from({ length: 5 }, (_, k) => t0 + ((tEnd - t0) * k) / 4)
  const last = pts[pts.length - 1]

  function move(e: React.PointerEvent) {
    const r = ref.current!.getBoundingClientRect()
    const px = ((e.clientX - r.left) / r.width) * W
    let best = 0, bd = Infinity
    times.forEach((t, k) => { const d = Math.abs(x(t) - px); if (d < bd) { bd = d; best = k } })
    setHover(best)
  }
  const hx = hover != null ? x(times[hover]) : 0, hy = hover != null ? y(hover + 1) : 0

  return (
    <div className="relative">
      <svg ref={ref} viewBox={`0 0 ${W} ${H}`} className="block w-full touch-none" role="img"
        aria-label={`Bugs done over time: ${times.length} of ${total}`} onPointerMove={move} onPointerLeave={() => setHover(null)}>
        {grid.map((n) => (
          <g key={n}>
            <line x1={L} x2={W - R} y1={y(n)} y2={y(n)} stroke="var(--border)" />
            <text x={L - 8} y={y(n) + 4} textAnchor="end" fontSize="11" fill="var(--muted-foreground)">{n}</text>
          </g>
        ))}
        {ticks.map((t, k) => (
          <text key={k} x={x(t)} y={H - 8} textAnchor={k === 0 ? "start" : k === 4 ? "end" : "middle"} fontSize="11" fill="var(--muted-foreground)">{clock(t)}</text>
        ))}
        <path d={area} fill="var(--m-chart-1)" opacity="0.1" />
        <path d={line} fill="none" stroke="var(--m-chart-1)" strokeWidth="2" strokeLinejoin="round" />
        {eta && times.length < total && (
          <>
            <line x1={last[0]} y1={last[1]} x2={x(eta)} y2={y(total)} stroke="var(--m-chart-1)" strokeWidth="2" strokeDasharray="5 5" opacity="0.7" />
            <circle cx={x(eta)} cy={y(total)} r="5" fill="var(--m-chart-1)" stroke="var(--card)" strokeWidth="2" />
            <text x={x(eta) - 10} y={y(total) + 4} textAnchor="end" fontSize="12" fill="var(--foreground)">finish ≈ {clock(eta, true)}</text>
          </>
        )}
        <circle cx={last[0]} cy={last[1]} r="4.5" fill="var(--m-chart-1)" stroke="var(--card)" strokeWidth="2" />
        {hover != null && (
          <>
            <line x1={hx} x2={hx} y1={T} y2={H - B} stroke="var(--foreground)" strokeOpacity="0.25" />
            <circle cx={hx} cy={hy} r="5" fill="var(--m-chart-1)" stroke="var(--card)" strokeWidth="2" />
          </>
        )}
      </svg>
      {hover != null && (
        <div className="pointer-events-none absolute top-0 rounded-[10px] border border-[rgba(175,178,206,0.36)] bg-canvas px-3 py-2 text-[13px] text-pearl shadow-[0_10px_24px_rgba(0,0,0,0.25)]"
          style={{ left: `${(100 * hx) / W}%`, transform: hx > W * 0.6 ? "translateX(calc(-100% - 12px))" : "translateX(12px)" }}>
          <b className="font-[480]">{hover + 1} done</b> <span className="text-silver">at {clock(times[hover], true)}</span>
        </div>
      )}
    </div>
  )
}
