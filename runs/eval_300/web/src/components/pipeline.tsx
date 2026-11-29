import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import type { RunData } from "@/types"

export function Funnel({ d }: { d: RunData }) {
  const nd = d.done
  return (
    <Card className="h-full">
      <CardHeader>
        <CardTitle>The pipeline</CardTitle>
        <CardDescription>Each bug goes from top to bottom. Every bar counts the {nd} bugs done so far that got through that step.</CardDescription>
      </CardHeader>
      <CardContent>
        <ol className="flex flex-col">
          {d.pipeline.stages.map((s, k) => {
            const p = nd ? (100 * s.count) / nd : 0
            return (
              <li key={s.key} className="grid grid-cols-[28px_minmax(0,1fr)_76px] items-center gap-4 border-t border-border py-3.5 first:border-0">
                <span className="flex size-7 items-center justify-center rounded-full bg-paper text-[13px] font-[480] text-ink tabular-nums">{k + 1}</span>
                <div className="min-w-0">
                  <div className="text-[16px] font-[480] text-ink">{s.title}</div>
                  <div className="truncate text-[13px] text-subdued" title={s.desc}>{s.desc}</div>
                  <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-chart-3">
                    <i className="block h-full rounded-full bg-blue transition-[width] duration-500" style={{ width: `${p}%` }} />
                  </div>
                </div>
                <div className="text-right">
                  <div className="text-[22px] font-[480] leading-none tabular-nums text-ink">{s.count}</div>
                  <div className="mt-1 text-[12px] text-subdued tabular-nums">{p.toFixed(0)}% of {nd}</div>
                </div>
              </li>
            )
          })}
        </ol>
      </CardContent>
    </Card>
  )
}

export function Heatmap({ d }: { d: RunData }) {
  const stages = d.pipeline.stages
  return (
    <Card>
      <CardHeader>
        <CardTitle>Every step, per project</CardTitle>
        <CardDescription>The share of each project's finished bugs that got through each step. Darker means more.</CardDescription>
      </CardHeader>
      <CardContent className="overflow-x-auto">
        <Table className="min-w-[880px]">
          <TableHeader>
            <TableRow className="hover:bg-transparent">
              <TableHead>Project</TableHead><TableHead className="text-right">Done</TableHead>
              {stages.map((s) => <TableHead key={s.key} className="text-center whitespace-normal leading-tight" title={s.desc}>{s.title}</TableHead>)}
            </TableRow>
          </TableHeader>
          <TableBody>
            {d.pipeline.per_project.map((p) => (
              <TableRow key={p.name} className="hover:bg-transparent">
                <TableCell className="font-[480] text-ink">{p.name}</TableCell>
                <TableCell className="text-right tabular-nums text-subdued">{p.done}/{p.n}</TableCell>
                {stages.map((s) => {
                  if (!p.done) return <TableCell key={s.key} className="p-1 text-center text-muted-foreground">—</TableCell>
                  const r = p.counts[s.key] / p.done
                  const a = 0.08 + 0.82 * r
                  return (
                    <TableCell key={s.key} className="p-1">
                      <Tooltip>
                        <TooltipTrigger asChild>
                          <div className="rounded-[6px] py-2 text-center text-[13px] tabular-nums"
                            style={{ background: `color-mix(in srgb, var(--m-blue) ${(a * 100).toFixed(0)}%, transparent)`, color: a > 0.55 ? "#fff" : "var(--m-ink)" }}>
                            {(100 * r).toFixed(0)}%
                          </div>
                        </TooltipTrigger>
                        <TooltipContent><b className="font-[480]">{p.name}</b> · {s.title}: {p.counts[s.key]} of {p.done} done</TooltipContent>
                      </Tooltip>
                    </TableCell>
                  )
                })}
              </TableRow>
            ))}
          </TableBody>
        </Table>
        <p className="mt-5 max-w-[760px] text-[13px] text-subdued">
          "Right file / function found" compares the located code with what the official fix changes. It is used for grading only and never shown
          to the pipeline. The steps are not a strict funnel: a bug can be fixed without the located function matching the official one.
        </p>
      </CardContent>
    </Card>
  )
}

