import { useEffect, useRef, useState } from "react"
import { Lock } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { TooltipProvider } from "@/components/ui/tooltip"
import { ReactionCard, useReactions } from "@/components/reactions"
import { BugsPage, LogPage, Overview, PipelinePage, Sidebar, Topbar, type Page } from "@/components/dashboard"
import { DemoPage } from "@/components/demo"
import { cn } from "@/lib/utils"
import type { RunData } from "@/types"

const SS = {
  get: (k: string) => { try { return sessionStorage.getItem(k) } catch { return null } },
  set: (k: string, v: string) => { try { sessionStorage.setItem(k, v) } catch { /* private mode */ } },
}
const pageFromHash = (): Page => {
  const h = location.hash.slice(1)
  return h === "bugs" || h === "pipeline" || h === "log" || h === "demo" ? h : "overview"     // old #live links land on the overview
}

function readInitial(): RunData | null {
  try { return JSON.parse(document.getElementById("run-data")?.textContent || "null") } catch { return null }
}

/* Every 10 s, load data.js (written by monitor.py next to this page) with a <script> tag: it calls
   window.__autoseData with the newest state and the page updates in place. Script tags work from file:// too, so
   the page never reloads and never blanks. */
function useRunData() {
  const [d, setD] = useState<RunData | null>(readInitial)
  const [left, setLeft] = useState(10)
  const busy = useRef(false)
  const pull = useRef(() => {})
  pull.current = () => {
    if (busy.current) return
    busy.current = true
    const s = document.createElement("script")
    let done = false
    const finish = () => { if (done) return; done = true; s.remove(); busy.current = false; setLeft(10) }
    s.src = `data.js?t=${Date.now()}`
    s.onload = finish
    s.onerror = finish                        // keep the last state; try again next round
    setTimeout(finish, 8000)                  // never wait forever
    document.head.appendChild(s)
  }
  useEffect(() => {
    ;(window as unknown as { __autoseData?: (nd: RunData) => void }).__autoseData = (nd) => setD(nd)
    pull.current()                            // freshest state right away, even if this copy of the page is old
  }, [])
  useEffect(() => {
    if (!d?.refresh) return
    const id = setInterval(() => setLeft((n) => Math.max(0, n - 1)), 1000)
    return () => clearInterval(id)
  }, [d?.refresh])
  useEffect(() => { if (left === 0 && d?.refresh) pull.current() }, [left, d?.refresh])
  return { d, left }
}

function useWakeLock() {
  useEffect(() => {
    const nav = navigator as Navigator & { wakeLock?: { request: (t: "screen") => Promise<unknown> } }
    const ask = () => { if (nav.wakeLock && document.visibilityState === "visible") nav.wakeLock.request("screen").catch(() => {}) }
    ask()
    document.addEventListener("visibilitychange", ask)
    return () => document.removeEventListener("visibilitychange", ask)
  }, [])
}

function LockNote({ onClose }: { onClose: () => void }) {
  const [err, setErr] = useState("")
  const [shake, setShake] = useState(false)
  const ref = useRef<HTMLInputElement>(null)
  useEffect(() => { setTimeout(() => ref.current?.focus(), 50) }, [])
  return (
    <div role="dialog" aria-modal="true" aria-labelledby="lock-h" className="dark fixed inset-0 z-50 flex items-center justify-center bg-[rgba(10,10,16,0.78)] p-4 backdrop-blur-[18px]">
      <div className={cn("w-full max-w-[520px] rounded-[16px] border border-border bg-panel p-10 text-center shadow-[0_30px_80px_rgba(0,0,0,0.45)]", shake && "animate-[m-shake_.4s]")}
        onAnimationEnd={() => setShake(false)}>
        <div className="mx-auto mb-6 flex size-12 items-center justify-center rounded-full bg-[rgba(156,180,232,0.2)]"><Lock className="size-5 text-pearl" /></div>
        <h2 id="lock-h" className="t-display text-pearl">In use</h2>
        <p className="t-lead mt-3 text-pearl">Please don't interrupt this run.</p>
        <p className="t-body mt-3 text-silver">For any concerns, call or contact <b className="font-[480] text-pearl">Aasritha</b>, <b className="font-[480] text-pearl">Rishabh</b> or <b className="font-[480] text-pearl">Keshav</b>.</p>
        <form className="mt-8 text-left" autoComplete="off" onSubmit={(e) => {
          e.preventDefault()
          if (ref.current?.value === "xxx") onClose()
          else { setErr("Wrong password."); if (ref.current) ref.current.value = ""; setShake(true) }
        }}>
          <label htmlFor="lock-p" className="text-[14px] text-silver">Password to close this note</label>
          <div className="glass mt-2 grid h-12 grid-cols-[1fr_auto] items-center gap-4 rounded-[32px] pr-[3px]">
            <Input id="lock-p" ref={ref} type="password" placeholder="Password" required className="h-full border-0 text-pearl" />
            <Button type="submit">Close note</Button>
          </div>
          <p role="alert" className="mt-2 min-h-5 text-[14px] text-bad">{err}</p>
        </form>
      </div>
    </div>
  )
}

export default function App() {
  const { d, left } = useRunData()
  const { show, leaving } = useReactions(d)
  const [page, setPage] = useState<Page>(pageFromHash)
  const [locked, setLocked] = useState(() => SS.get("autose.unlocked") !== "1")
  useWakeLock()
  useEffect(() => {
    const on = () => { setPage(pageFromHash()); window.scrollTo({ top: 0 }) }
    window.addEventListener("hashchange", on)
    return () => window.removeEventListener("hashchange", on)
  }, [])
  const shell = useRef<HTMLDivElement>(null)
  useEffect(() => {
    SS.set("autose.unlocked", locked ? "0" : "1")
    if (locked) shell.current?.setAttribute("inert", "")
    else shell.current?.removeAttribute("inert")
  }, [locked, d])

  if (!d) {
    return <div className="dark flex min-h-screen items-center justify-center bg-canvas p-8 text-center text-silver">
      No run data in this page. Run <code className="mx-1 text-pearl">monitor.py</code> to write it.
    </div>
  }
  return (
    <TooltipProvider delayDuration={120}>
      <div ref={shell} className="flex min-h-screen bg-canvas">
        <Sidebar d={d} page={page} onLock={() => setLocked(true)} show={show} leaving={leaving} />
        <div className="min-w-0 flex-1 bg-lavender lg:my-2 lg:mr-2 lg:rounded-[16px]">
          <Topbar d={d} page={page} left={left} onLock={() => setLocked(true)} />
          <main className="p-4 sm:p-6">
            {show && <div className="dark mb-4 rounded-[12px] bg-canvas p-2 lg:hidden"><ReactionCard r={show} leaving={leaving} fixed={d.fixed} total={d.total} compact /></div>}
            {page === "overview" && <Overview d={d} />}
            {page === "bugs" && <BugsPage d={d} />}
            {page === "pipeline" && <PipelinePage d={d} />}
            {page === "log" && <LogPage d={d} />}
            {page === "demo" && <DemoPage />}
          </main>
        </div>
      </div>
      {locked && <LockNote onClose={() => setLocked(false)} />}
    </TooltipProvider>
  )
}
