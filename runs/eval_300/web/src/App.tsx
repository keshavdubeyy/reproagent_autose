import { useEffect, useRef, useState } from "react"
import { TooltipProvider } from "@/components/ui/tooltip"
import { ReactionCard, useReactions } from "@/components/reactions"
import { BugsPage, LogPage, Overview, PipelinePage, Sidebar, Topbar, type Page } from "@/components/dashboard"
import { ArchitecturePage } from "@/components/architecture"
import type { RunData } from "@/types"

const pageFromHash = (): Page => {
  const h = location.hash.slice(1)
  return h === "how" || h === "bugs" || h === "pipeline" || h === "log" ? h : "overview"     // old #live links land on the overview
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

export default function App() {
  const { d, left } = useRunData()
  const { show, leaving } = useReactions(d)
  const [page, setPage] = useState<Page>(pageFromHash)
  useWakeLock()
  useEffect(() => {
    const on = () => { setPage(pageFromHash()); window.scrollTo({ top: 0 }) }
    window.addEventListener("hashchange", on)
    return () => window.removeEventListener("hashchange", on)
  }, [])
  if (!d) {
    return <div className="dark flex min-h-screen items-center justify-center bg-canvas p-8 text-center text-silver">
      No run data in this page. Run <code className="mx-1 text-pearl">monitor.py</code> to write it.
    </div>
  }
  return (
    <TooltipProvider delayDuration={120}>
      <div className="flex min-h-screen bg-canvas">
        <Sidebar d={d} page={page} show={show} leaving={leaving} />
        <div className="min-w-0 flex-1 bg-lavender lg:my-2 lg:mr-2 lg:rounded-[16px]">
          <Topbar d={d} page={page} left={left} />
          <main className="p-4 sm:p-6">
            {show && <div className="dark mb-4 rounded-[12px] bg-canvas p-2 lg:hidden"><ReactionCard r={show} leaving={leaving} fixed={d.fixed} total={d.total} compact /></div>}
            {page === "overview" && <Overview d={d} />}
            {page === "how" && <ArchitecturePage d={d} />}
            {page === "bugs" && <BugsPage d={d} />}
            {page === "pipeline" && <PipelinePage d={d} />}
            {page === "log" && <LogPage d={d} />}
          </main>
        </div>
      </div>
    </TooltipProvider>
  )
}
