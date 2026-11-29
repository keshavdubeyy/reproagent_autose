export type StepState = "done" | "fail" | "cur" | "todo"
export interface TrackStep { key: string; name: string; state: StepState; secs: number | null }
export interface Current { id: string; project: string; index: number; step: number | null; stepName: string | null; track: TrackStep[] }
export interface Bug {
  id: string; project: string; status: "cur" | "done" | "problem" | "waiting"; curStep: string | null
  verdict: "confirmed" | "partial" | "inconclusive" | "not_fixed" | null; checks: number | null
  official: "fixed" | "not_fixed" | "no_patch" | null
  adjusted: "pending" | "fixed" | "not_fixed" | "no_patch" | "ungradable" | null; gradedAt: number | null; secs: number | null; stepTimes: { name: string; secs: number }[]
}
export interface ProjectRow { name: string; n: number; done: number; fixed: number; judged: number; avg: number | null }
export interface LogBlock { t: number; day: string; bug: string; what: string; state: "" | "cur" | "fail"; secs: number | null; more: number; lines: string[] }
export interface Stage { key: string; title: string; desc: string; count: number }
export interface PipelineProject { name: string; n: number; done: number; counts: Record<string, number> }
export interface RunData {
  label: string; updated: number; refresh: boolean; running: boolean; ended: boolean; t0: number | null
  total: number; done: number; gradable: number; gradableDone: number; avg: number | null; left: number | null; eta: number | null; current: Current | null
  fixed: number; graded: number; judged: number; wrong: number; freeGb: number
  projects: ProjectRow[]; bugs: Bug[]; problems: { bug: string; step: string; rc: number }[]; log: LogBlock[]
  doneTimes: number[]; pipeline: { stages: Stage[]; per_project: PipelineProject[] }
}
