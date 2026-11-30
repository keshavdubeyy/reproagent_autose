import { useCallback, useEffect, useState } from "react"
import { MonitorIcon, MoonIcon, PanelLeftIcon, PlusIcon, SunIcon } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Sheet, SheetContent, SheetDescription, SheetTitle } from "@/components/ui/sheet"
import { TooltipProvider } from "@/components/ui/tooltip"
import { AttachModal } from "@/components/AttachModal"
import { Composer, examples, NewRun } from "@/components/NewRun"
import { RunHeader, RunView } from "@/components/RunView"
import { RunStatus } from "@/components/Transcript"
import { Brand, SideContent } from "@/components/Sidebar"
import { useTheme } from "@/theme"
import { loadRecents, saveRecents, store, useCatalogue, useSession, type Bug, type Mode, type Recent } from "@/lib/demo"

/* ReproAgent chat: pick one of the 300 SWE-bench Lite bugs, send its report, and watch the agent work step by step.
   It ends with the hidden tests' verdict, and when the bug is not fixed, where and why it was lost.
   Served by runs/demo/demo_server.py (replays anywhere; live runs on the GPU machine). */

export default function App() {
  const theme = useTheme()
  const cat = useCatalogue()
  const s = useSession()
  const [picked, setPicked] = useState<Bug | null>(null)
  const [mode, setMode] = useState<Mode>("replay")
  const [recents, setRecents] = useState<Recent[]>(loadRecents)
  const [side, setSide] = useState(false)
  const [attachOpen, setAttachOpen] = useState(false)
  const [collapsed, setCollapsedState] = useState(() => store.get("autose-chat-side") === "0")
  const setCollapsed = (c: boolean) => { setCollapsedState(c); store.set("autose-chat-side", c ? "0" : "1") }

  const bugOf = (id: string | null) => cat.bugs?.find((b) => b.id === id)
  const remember = useCallback((r: Partial<Recent> & { id: string }) => {
    setRecents((all) => {
      const old = all.find((x) => x.id === r.id)
      const row: Recent = { title: r.id, mode: "replay", at: Date.now(), ok: null, headline: "", ...old, ...r }
      const next = [row, ...all.filter((x) => x.id !== r.id)]
      saveRecents(next)
      return next
    })
  }, [])

  const start = (b: Bug, m: Mode = mode) => {
    if (s.running) return
    if (m === "live") s.startLive(b.id); else s.startReplay(b.id)
    remember({ id: b.id, title: b.title, mode: m, at: Date.now(), ok: null, headline: "" })
    setPicked(null)
    setSide(false)
    window.scrollTo(0, 0)
  }
  const newChat = () => { if (s.running) return; s.reset(); setPicked(null); setSide(false); window.scrollTo(0, 0) }
  /* attaching from a finished chat starts a new one, like "New chat" with the report already attached */
  const attach = (b: Bug) => { if (s.running) return; if (s.bug) s.reset(); setPicked(b); setAttachOpen(false); window.scrollTo(0, 0) }

  /* remember how each chat ended, for the sidebar */
  const diag = s.events.find((e) => e.type === "diagnosis")
  useEffect(() => { if (s.bug && diag) remember({ id: s.bug, ok: !!diag.ok, headline: diag.headline }) }, [s.bug, diag, remember])

  /* Enter sends the picked bug from the home screen */
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const typing = e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement || e.target instanceof HTMLButtonElement
      if (attachOpen) return
      if (e.key === "Enter" && !typing && !s.bug && picked) { e.preventDefault(); start(picked) }
      if (e.key === "Escape" && s.running) s.stop()
    }
    document.addEventListener("keydown", onKey)
    return () => document.removeEventListener("keydown", onKey)
  })

  const current = s.bug
  const sideProps = {
    recents, current, running: s.running, live: cat.live, model: cat.model, onNew: newChat, themeLabel: theme.label, onTheme: theme.cycle, themeMode: theme.mode, onSetTheme: theme.set,
    onPick: (r: Recent) => { const b = bugOf(r.id); if (b && !s.running) start(b, "replay") },
    onDelete: (id: string) => setRecents((all) => { const n = all.filter((x) => x.id !== id); saveRecents(n); return n }),
  }

  return (
    <TooltipProvider delayDuration={300}>
      <div className={"grid min-h-screen max-[860px]:grid-cols-[minmax(0,1fr)] " + (collapsed ? "grid-cols-[56px_minmax(0,1fr)]" : "grid-cols-[288px_minmax(0,1fr)]")}>
        <aside className="sticky top-0 z-30 h-dvh self-start overflow-hidden border-r bg-paper max-[860px]:hidden" aria-label="Chats">
          {collapsed ? (
            <div className="flex flex-col items-center gap-1 pt-4">
              <button type="button" onClick={() => setCollapsed(false)} className="rounded-md p-2 text-muted-foreground hover:bg-action hover:text-ink-strong" aria-label="Show sidebar"><PanelLeftIcon className="size-[18px]" /></button>
              <button type="button" onClick={newChat} className="rounded-md p-2 text-ink-strong hover:bg-action" aria-label="New chat"><PlusIcon className="size-[18px]" /></button>
              <button type="button" onClick={theme.cycle} className="rounded-md p-2 text-muted-foreground hover:bg-action hover:text-ink-strong" aria-label={`Theme: ${theme.label}`} title={`Theme: ${theme.label} (click to change)`}>
                {theme.mode === "light" ? <SunIcon className="size-[18px]" /> : theme.mode === "dark" ? <MoonIcon className="size-[18px]" /> : <MonitorIcon className="size-[18px]" />}
              </button>
            </div>
          ) : <SideContent {...sideProps} onCollapse={() => setCollapsed(true)} />}
        </aside>
        <Sheet open={side} onOpenChange={setSide}>
          <SheetContent side="left" className="w-[min(300px,86vw)] gap-0 border-0 bg-paper p-0 shadow-[0_4px_80px_var(--shadow)] sm:max-w-none [&>button]:hidden" aria-label="Chats">
            <SheetTitle className="sr-only">Chats</SheetTitle>
            <SheetDescription className="sr-only">Start a new chat or open a past one.</SheetDescription>
            <SideContent {...sideProps} onCollapse={() => setSide(false)} />
          </SheetContent>
        </Sheet>
        <main className={"flex min-h-dvh min-w-0 flex-col px-8 pt-9 max-[860px]:pt-0 max-sm:px-4 " + (current ? "pb-0" : "pb-10")}>
          <div className="sticky top-0 z-10 -mx-8 mb-6 hidden items-center justify-between gap-2 border-b bg-background px-4 py-3 max-[860px]:flex max-sm:-mx-4">
            <Button variant="ghost" size="sm" onClick={() => setSide(true)} aria-label="Show chats"><PanelLeftIcon /></Button>
            <Brand className="text-[18px]" />
            <Button variant="ghost" size="sm" onClick={newChat} aria-label="New chat"><PlusIcon /></Button>
          </div>
          {current && <RunHeader s={s} bug={bugOf(current)} className="-mx-8 -mt-9 mb-8 max-[860px]:-mt-6 max-sm:-mx-4" />}
          <div className={"mx-auto grid w-full min-w-0 gap-[22px] max-sm:gap-[18px] " + (current ? "max-w-[880px] flex-1 grid-rows-[1fr_auto]" : "max-w-[820px]")}>
            {current ? (
              <>
                <div className="min-w-0 self-start"><RunView s={s} bug={bugOf(current)} onAgain={() => { const b = bugOf(current); if (b) start(b, s.mode) }} onAnother={() => setAttachOpen(true)} /></div>
                <div className="sticky bottom-0 z-10 -mx-2 bg-gradient-to-t from-background from-70% to-transparent px-2 pt-6 pb-4">
                  <RunStatus s={s} />
                  <Composer cat={{ ...cat, err: cat.err || s.err }} picked={picked} setPicked={setPicked} mode={mode} setMode={setMode}
                    onAttach={() => setAttachOpen(true)} onRun={() => picked && start(picked)} running={s.running} />
                </div>
              </>
            ) : (
              <NewRun cat={{ ...cat, err: cat.err || s.err }} picked={picked} setPicked={setPicked} mode={mode} setMode={setMode} onAttach={() => setAttachOpen(true)}
                onRun={() => picked && start(picked)} recents={recents} onOpen={(r) => { const b = bugOf(r.id); if (b) start(b, "replay") }} />
            )}
          </div>
        </main>
      </div>
      {attachOpen && cat.bugs && <AttachModal bugs={cat.bugs} examples={examples(cat.bugs)} mode={mode} attached={picked?.id ?? null} onPick={attach} onClose={() => setAttachOpen(false)} />}
    </TooltipProvider>
  )
}
