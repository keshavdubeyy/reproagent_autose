import { useEffect, useRef } from "react"
import { ArrowUpIcon, FileTextIcon, PaperclipIcon, XIcon, ZapIcon } from "lucide-react"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Mark, RunGlyph } from "@/components/Sidebar"
import { cn } from "@/lib/utils"
import { LOST, type Bug, type Mode, type Recent } from "@/lib/demo"

const greeting = () => {
  const h = new Date().getHours()
  return h < 5 ? "Late night" : h < 12 ? "Morning" : h < 17 ? "Afternoon" : "Evening"
}

/* The examples: one bug for each way a run can end. */
export function examples(bugs: Bug[] | null): [Bug, string][] {
  if (!bugs) return []
  const by = (f: (b: Bug) => boolean) => bugs.find(f)
  const list: [Bug | undefined, string][] = [
    [by((b) => b.id === "sympy__sympy-13480"), "A bug it fixes"],
    [by((b) => b.lost === "locate-file"), "Looks in the wrong file"],
    [by((b) => b.lost === "locate-function"), "Right file, wrong function"],
    [by((b) => b.lost === "wrong-change"), "Writes the wrong change"],
    [by((b) => b.lost === "no-patch"), "Writes no change"],
  ]
  return list.filter((x): x is [Bug, string] => !!x[0])
}

export type Cat = { bugs: Bug[] | null; live: boolean; err: string | null; model: string; graded: string; whyNot: string }

/* Replay | Live, with what each will do. */
export function ModeSwitch({ cat, mode, setMode, disabled }: { cat: Cat; mode: Mode; setMode: (m: Mode) => void; disabled?: boolean }) {
  return (
    <span role="radiogroup" aria-label="How to run" className="inline-flex rounded-[12px] bg-action p-1 text-[14px]">
      <button type="button" role="radio" aria-checked={mode === "replay"} disabled={disabled} onClick={() => setMode("replay")}
        title="Play back the saved run of this bug from the 300-bug evaluation"
        className={cn("rounded-[9px] px-3 py-1", mode === "replay" ? "bg-paper text-ink-strong shadow-[0_0_3px_var(--shadow)]" : "text-muted-foreground hover:text-ink-strong")}>Replay</button>
      <button type="button" role="radio" aria-checked={mode === "live"} disabled={disabled || !cat.live} onClick={() => setMode("live")}
        title={cat.live ? `Run the whole pipeline now, on this computer, with ${cat.model}` : `Live runs are off here: ${cat.whyNot}`}
        className={cn("inline-flex items-center gap-1.5 rounded-[9px] px-3 py-1", mode === "live" ? "bg-paper text-ink-strong shadow-[0_0_3px_var(--shadow)]" : "text-muted-foreground hover:text-ink-strong", !cat.live && "cursor-not-allowed opacity-45")}>
        <span className={cn("size-1.5 rounded-full", cat.live ? "bg-ok" : "bg-muted-foreground")} />Live
      </button>
    </span>
  )
}

/* The message box: an attached bug report (as a file card), the message, and Attach / Replay-Live / Send. */
export function Composer({ cat, picked, setPicked, mode, setMode, onAttach, onRun, running }: {
  cat: Cat; picked: Bug | null; setPicked: (b: Bug | null) => void; mode: Mode; setMode: (m: Mode) => void
  onAttach: () => void; onRun: () => void; running?: boolean
}) {
  const send = useRef<HTMLButtonElement | null>(null)
  useEffect(() => { if (picked) send.current?.focus() }, [picked?.id]) // eslint-disable-line react-hooks/exhaustive-deps
  const [lt, tone] = picked ? LOST[picked.lost ?? ""] ?? ["", ""] : ["", ""]
  return (
    <div className="rounded-[20px] border bg-paper shadow-[0_2px_24px_var(--shadow)] transition-colors focus-within:border-muted-foreground/60">
      {picked && !running && (
        <div className="px-4 pt-4">
          <div className="relative inline-flex max-w-full items-center gap-3 rounded-[14px] border bg-canvas py-2.5 pr-10 pl-2.5">
            <span className="grid size-10 shrink-0 place-items-center rounded-[10px] bg-primary text-primary-foreground"><FileTextIcon className="size-[18px]" /></span>
            <span className="min-w-0">
              <span className="block truncate text-[15px] text-ink-strong">{picked.title}</span>
              <span className="block truncate text-[12.5px] text-muted-foreground">
                bug report · {picked.id}{lt && <> · <span className={tone === "ok" ? "text-ok" : tone === "warn" ? "text-warn" : "text-bad"}>saved run: {lt.toLowerCase()}</span></>}
              </span>
            </span>
            <button type="button" onClick={() => setPicked(null)} aria-label="Remove the bug report"
              className="absolute top-2 right-2 rounded-full p-1 text-muted-foreground hover:bg-action hover:text-ink-strong"><XIcon className="size-4" /></button>
          </div>
        </div>
      )}
      <div className={cn("px-5 pt-4 pb-3 text-[17px]", picked && !running ? "text-ink-strong" : "text-muted-foreground")}>
        {running ? "Working… press Esc to stop" : picked ? "Fix this bug." : "Attach a bug report, and the agent will try to fix it."}
      </div>
      <div className="flex flex-wrap items-center gap-2 px-3 pt-1 pb-3">
        <button type="button" onClick={onAttach} disabled={running}
          className="inline-flex h-9 items-center gap-2 rounded-full border px-3.5 text-[14px] text-ink-strong hover:bg-action disabled:opacity-40">
          <PaperclipIcon className="size-4" />{picked ? "Change bug" : "Attach bug report"}
        </button>
        <ModeSwitch cat={cat} mode={mode} setMode={setMode} disabled={running} />
        <div className="flex-1" />
        <span className="hidden text-[14px] text-muted-foreground sm:inline">
          {mode === "live" ? <><ZapIcon className="mr-1 inline size-3.5 text-peach" />{cat.model} · this computer</> : `${cat.graded} · saved run`}
        </span>
        <button ref={send} type="button" onClick={onRun} disabled={!picked || running} aria-label="Fix this bug" title="Fix this bug (Enter)"
          className="grid size-9 shrink-0 place-items-center rounded-full bg-primary text-primary-foreground transition-colors hover:bg-[#4354c8] active:bg-[#3442a6] disabled:cursor-not-allowed disabled:opacity-35">
          <ArrowUpIcon className="size-[18px]" strokeWidth={2.4} />
        </button>
      </div>
    </div>
  )
}

export function NewRun({ cat, picked, setPicked, mode, setMode, onAttach, onRun, recents, onOpen }: {
  cat: Cat; picked: Bug | null; setPicked: (b: Bug | null) => void; mode: Mode; setMode: (m: Mode) => void
  onAttach: () => void; onRun: () => void; recents: Recent[]; onOpen: (r: Recent) => void
}) {
  const recent = recents.slice(0, 3)
  return (
    <section className="flex min-h-[calc(100dvh-72px)] flex-col justify-center gap-6 py-10 max-[860px]:min-h-[calc(100dvh-120px)]">
      <h1 className="flex items-center justify-center gap-3 text-center text-[clamp(28px,4.4vw,42px)] leading-[1.15] font-[480] tracking-[0.01em] text-ink-strong">
        <Mark className="size-[1.05em] text-ink-strong" />
        {greeting()}, which bug should we fix?
      </h1>

      <div>
        <Composer cat={cat} picked={picked} setPicked={setPicked} mode={mode} setMode={setMode} onAttach={onAttach} onRun={onRun} />
        <p className="mt-2 px-4 text-[13px] text-muted-foreground">
          {mode === "live"
            ? `Live: runs every step now on this computer with ${cat.model}${cat.model !== cat.graded ? ` (the graded run used ${cat.graded}, so results can differ)` : ""}. Takes several minutes.`
            : cat.live ? "Replay: plays back the saved run of the bug, at your speed." : `Replay: plays back the saved run of the bug. Live is off here: ${cat.whyNot}.`}
        </p>
        {cat.err && (
          <Alert className="mt-3 rounded-lg border-0 bg-bad-soft px-3.5 py-3">
            <AlertDescription className="text-[15px] text-ink-strong">{cat.err}</AlertDescription>
          </Alert>
        )}
      </div>

      {recent.length > 0 && (
        <div className="mt-6">
          <div className="mb-3 px-2 text-[15px] text-muted-foreground">Recent chats</div>
          <div className="grid grid-cols-3 gap-3 max-[700px]:grid-cols-1">
            {recent.map((r) => (
              <button key={r.id} type="button" onClick={() => onOpen(r)} className="group overflow-hidden rounded-xl border bg-paper text-left transition-colors hover:border-muted-foreground/50">
                <div className={cn("flex h-[84px] items-end px-4 pb-3", r.ok === true ? "bg-ok-soft" : r.ok === false ? (/Not graded/.test(r.headline) ? "bg-warn-soft" : "bg-bad-soft") : "bg-action")}>
                  <span className="flex items-center gap-1.5 rounded-full bg-canvas/80 px-2.5 py-1 text-xs font-medium text-ink-strong">
                    <RunGlyph r={r} className="size-3.5" /> {r.ok === true ? "Fixed" : r.ok === false ? (/Not graded/.test(r.headline) ? "Not graded" : "Not fixed") : "Stopped"}
                  </span>
                </div>
                <div className="grid gap-0.5 px-4 py-3">
                  <div className="truncate text-[15px] font-medium text-ink-strong">{r.title}</div>
                  <div className="truncate text-xs text-muted-foreground">{r.id} · {r.mode === "live" ? "live" : "replay"}</div>
                </div>
              </button>
            ))}
          </div>
        </div>
      )}
    </section>
  )
}
