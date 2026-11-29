import { Fragment, useEffect, useRef, useState, type ReactNode } from "react"
import { ArrowUp, Check, Copy, Eraser, MessageCircle, Server, ShieldCheck, Square } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Mark } from "@/components/dashboard"
import { cn } from "@/lib/utils"
import type { RunData } from "@/types"

/* "Ask" page: a chat about this run, answered by the local model through runs/eval_300/chat_server.py, which serves
   this page on 127.0.0.1 and re-reads the run's data for every question. From file:// there is no server, so the
   page explains how to start it. The conversation is kept in this browser only (a convenience, never required). */

interface Msg { role: "user" | "assistant"; content: string; at: number; error?: boolean }
type Health = { ok: boolean; model: string; run: string | null } | null

const KEY = "autose.ask.v1"
const LS = {
  get: (): Msg[] => { try { return JSON.parse(localStorage.getItem(KEY) || "[]") } catch { return [] } },
  set: (m: Msg[]) => { try { localStorage.setItem(KEY, JSON.stringify(m.slice(-60))) } catch { /* private mode */ } },
}
const SERVED = location.protocol.startsWith("http")
const CMD = "python runs/eval_300/chat_server.py"

function suggestions(d: RunData): { group: string; items: string[] }[] {
  const best = [...d.projects].filter((p) => p.done).sort((a, b) => b.fixed / b.n - a.fixed / a.n)[0]
  const zero = d.projects.find((p) => p.done >= 5 && p.fixed === 0)
  const fixedOne = d.bugs.find((b) => b.official === "fixed")
  const missed = d.bugs.find((b) => b.official === "no_patch")
  return [
    { group: "The big picture", items: ["Summarise this run in three lines.", "Which projects did best and worst, and why might that be?"] },
    { group: "Dig into a project", items: [best ? `How did ${best.name} do, step by step?` : "How did django do, step by step?",
      zero ? `Why might ${zero.name} have 0 fixes?` : "Where does the pipeline lose the most bugs?"] },
    { group: "The self-test", items: ["List the wrong hand-ins.", "How often was the self-test right when it said fixed?"] },
    { group: "One bug", items: [fixedOne ? `What did the fixer change in ${fixedOne.id.split("__")[1]}?` : "What happened to django-11099?",
      missed ? `Why was no fix written for ${missed.id.split("__")[1]}?` : "Which bugs got no fix at all?"] },
  ]
}

/* ---------- a small, safe Markdown renderer (no HTML injection): paragraphs, lists, tables, code ---------- */
function inline(text: string): ReactNode[] {
  const out: ReactNode[] = []
  const re = /(\*\*[^*]+\*\*|`[^`]+`)/g
  let last = 0, m: RegExpExecArray | null, k = 0
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(text.slice(last, m.index))
    const t = m[0]
    out.push(t.startsWith("**") ? <b key={k++} className="font-[520] text-ink">{t.slice(2, -2)}</b>
      : <code key={k++} className="rounded-[6px] bg-paper px-1.5 py-0.5 font-mono text-[0.88em] text-ink">{t.slice(1, -1)}</code>)
    last = m.index + t.length
  }
  if (last < text.length) out.push(text.slice(last))
  return out
}

export function Markdown({ text }: { text: string }) {
  const lines = text.replace(/\r/g, "").split("\n")
  const blocks: ReactNode[] = []
  let i = 0, k = 0
  while (i < lines.length) {
    const l = lines[i]
    if (l.startsWith("```")) {
      const body: string[] = []
      i++
      while (i < lines.length && !lines[i].startsWith("```")) body.push(lines[i++])
      i++
      blocks.push(<pre key={k++} className="overflow-x-auto rounded-[10px] bg-canvas p-3.5 font-mono text-[12.5px] leading-[1.6] text-pearl">{body.join("\n")}</pre>)
    } else if (/^\s*\|.*\|\s*$/.test(l)) {
      const rows: string[][] = []
      while (i < lines.length && /^\s*\|.*\|\s*$/.test(lines[i])) {
        if (!/^\s*\|[\s:|-]+\|\s*$/.test(lines[i])) rows.push(lines[i].trim().slice(1, -1).split("|").map((c) => c.trim()))
        i++
      }
      const [head, ...body] = rows
      blocks.push(
        <div key={k++} className="overflow-x-auto rounded-[10px] border border-border">
          <table className="w-full text-left text-[13.5px]">
            <thead className="bg-paper text-subdued"><tr>{head.map((c, j) => <th key={j} className="px-3 py-2 font-[480]">{inline(c)}</th>)}</tr></thead>
            <tbody>{body.map((r, a) => <tr key={a} className="border-t border-border">{r.map((c, j) => <td key={j} className="px-3 py-2 tabular-nums">{inline(c)}</td>)}</tr>)}</tbody>
          </table>
        </div>)
    } else if (/^\s*([-*•]|\d+[.)])\s+/.test(l)) {
      const ordered = /^\s*\d/.test(l)
      const items: string[] = []
      while (i < lines.length && /^\s*([-*•]|\d+[.)])\s+/.test(lines[i])) items.push(lines[i++].replace(/^\s*([-*•]|\d+[.)])\s+/, ""))
      const L = ordered ? "ol" : "ul"
      blocks.push(<L key={k++} className={cn("flex flex-col gap-1.5 pl-5", ordered ? "list-decimal" : "list-disc marker:text-chart-2")}>
        {items.map((t, j) => <li key={j}>{inline(t)}</li>)}</L>)
    } else if (/^#{1,4}\s/.test(l)) {
      blocks.push(<p key={k++} className="text-[15px] font-[520] text-ink">{inline(l.replace(/^#+\s/, ""))}</p>)
      i++
    } else if (l.trim()) {
      const para: string[] = []
      while (i < lines.length && lines[i].trim() && !/^(```|\s*\||\s*([-*•]|\d+[.)])\s|#{1,4}\s)/.test(lines[i])) para.push(lines[i++])
      blocks.push(<p key={k++}>{para.map((p, j) => <Fragment key={j}>{j > 0 && <br />}{inline(p)}</Fragment>)}</p>)
    } else i++
  }
  return <div className="flex flex-col gap-3">{blocks}</div>
}

/* ---------- chat ---------- */
function useHealth(): Health {
  const [h, setH] = useState<Health>(null)
  useEffect(() => {
    if (!SERVED) return
    let live = true
    const ping = () => fetch("/api/health").then((r) => r.json()).then((j) => live && setH(j)).catch(() => live && setH({ ok: false, model: "", run: null }))
    ping()
    const id = setInterval(ping, 15000)
    return () => { live = false; clearInterval(id) }
  }, [])
  return h
}

function CopyButton({ text }: { text: string }) {
  const [done, setDone] = useState(false)
  return (
    <button type="button" aria-label="Copy answer" onClick={() => { navigator.clipboard?.writeText(text).then(() => { setDone(true); setTimeout(() => setDone(false), 1400) }) }}
      className="inline-flex items-center gap-1.5 rounded-full px-2 py-1 text-[12px] text-subdued transition-colors hover:bg-paper hover:text-ink">
      {done ? <><Check className="size-3.5" />Copied</> : <><Copy className="size-3.5" />Copy</>}
    </button>
  )
}

function Bubble({ m, streaming }: { m: Msg; streaming: boolean }) {
  const time = new Date(m.at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })
  if (m.role === "user") {
    return (
      <div className="flex flex-col items-end gap-1">
        <div className="max-w-[min(560px,85%)] rounded-[20px] rounded-br-[6px] bg-blue px-4 py-2.5 text-[15px] leading-[1.55] whitespace-pre-wrap text-white">{m.content}</div>
        <span className="pr-1 text-[11.5px] text-subdued">{time}</span>
      </div>
    )
  }
  return (
    <div className="flex gap-3">
      <div className="dark mt-0.5 flex size-8 shrink-0 items-center justify-center rounded-full bg-canvas"><Mark className="size-[18px]" /></div>
      <div className="min-w-0 flex-1">
        <div className={cn("rounded-[16px] rounded-tl-[6px] border px-4 py-3 text-[15px] leading-[1.6] text-ink shadow-[0_0_3px_rgba(28,28,35,0.06)]",
          m.error ? "border-transparent bg-bad-bg text-bad" : "border-border bg-white")}>
          {m.content ? <Markdown text={m.content} /> : <Thinking />}
          {streaming && m.content && <span className="m-breathe ml-0.5 inline-block h-4 w-[3px] translate-y-[3px] rounded-full bg-blue" />}
        </div>
        {!streaming && m.content && !m.error && (
          <div className="mt-1 flex items-center gap-1 pl-1"><span className="text-[11.5px] text-subdued">{time}</span><CopyButton text={m.content} /></div>
        )}
      </div>
    </div>
  )
}

function Thinking() {
  return (
    <span className="inline-flex items-center gap-2 text-[14px] text-subdued" aria-live="polite">
      <span className="flex gap-1">{[0, 1, 2].map((j) => <i key={j} className="m-breathe size-1.5 rounded-full bg-chart-2" style={{ animationDelay: `${j * 180}ms` }} />)}</span>
      Reading the run…
    </span>
  )
}

function Offline() {
  const [done, setDone] = useState(false)
  return (
    <Card className="dark overflow-hidden bg-canvas text-pearl">
      <CardContent className="flex flex-col gap-5 p-8">
        <div className="flex size-11 items-center justify-center rounded-full bg-[rgba(156,180,232,0.2)]"><Server className="size-5" /></div>
        <div>
          <h2 className="text-[26px] font-[480] leading-tight">Start the chat server to ask questions</h2>
          <p className="mt-2 max-w-[620px] text-[15px] leading-[1.6] text-silver">
            This page was opened as a file, so there is nothing to answer it. The chat runs on this computer: a small server shows this
            same page and passes your questions to the local model with the run's data. Nothing leaves the machine.
          </p>
        </div>
        <div className="glass grid h-12 max-w-[620px] grid-cols-[1fr_auto] items-center gap-3 rounded-[32px] pr-[3px] pl-5">
          <code className="truncate font-mono text-[13.5px] text-pearl">{CMD}</code>
          <Button onClick={() => navigator.clipboard?.writeText(CMD).then(() => { setDone(true); setTimeout(() => setDone(false), 1400) })}>
            {done ? <><Check />Copied</> : <><Copy />Copy</>}
          </Button>
        </div>
        <p className="text-[14px] text-silver">Run it from the project folder, then open <b className="font-[480] text-pearl">http://127.0.0.1:8765/#ask</b>.</p>
      </CardContent>
    </Card>
  )
}

export function AskPage({ d }: { d: RunData }) {
  const [msgs, setMsgs] = useState<Msg[]>(LS.get)
  const [text, setText] = useState("")
  const [busy, setBusy] = useState(false)
  const health = useHealth()
  const stop = useRef<AbortController | null>(null)
  const end = useRef<HTMLDivElement>(null)
  const box = useRef<HTMLTextAreaElement>(null)
  useEffect(() => { if (!busy) LS.set(msgs) }, [msgs, busy])
  useEffect(() => { end.current?.scrollIntoView({ block: "end", behavior: busy ? "auto" : "smooth" }) }, [msgs, busy])
  useEffect(() => {
    const t = box.current
    if (t) { t.style.height = "0px"; t.style.height = `${Math.min(t.scrollHeight, 180)}px` }
  }, [text])

  async function ask(q: string) {
    q = q.trim()
    if (!q || busy) return
    const history = [...msgs.filter((m) => !m.error), { role: "user" as const, content: q, at: Date.now() }]
    setMsgs([...history, { role: "assistant", content: "", at: Date.now() }])
    setText("")
    setBusy(true)
    const ctl = new AbortController()
    stop.current = ctl
    const put = (content: string, error = false) =>
      setMsgs((ms) => [...ms.slice(0, -1), { ...ms[ms.length - 1], content, error }])
    let acc = ""
    try {
      const r = await fetch("/api/chat", { method: "POST", headers: { "Content-Type": "application/json" }, signal: ctl.signal,
        body: JSON.stringify({ messages: history.map(({ role, content }) => ({ role, content })) }) })
      if (!r.ok || !r.body) throw new Error((await r.json().catch(() => ({}))).error || `server said ${r.status}`)
      const reader = r.body.getReader()
      const dec = new TextDecoder()
      let buf = ""
      for (;;) {
        const { value, done } = await reader.read()
        if (done) break
        buf += dec.decode(value, { stream: true })
        const parts = buf.split("\n")
        buf = parts.pop() ?? ""
        for (const p of parts) {
          if (!p.trim()) continue
          const j = JSON.parse(p)
          if (j.error) throw new Error(j.error)
          acc += j.message?.content ?? ""
          put(acc)
        }
      }
      if (!acc) put("The model returned an empty answer. Try asking again.", true)
    } catch (e) {
      if ((e as Error).name === "AbortError") put(acc ? `${acc}\n\n*(stopped)*` : "Stopped.")
      else put(`Couldn't get an answer: ${(e as Error).message}`, true)
    } finally {
      setBusy(false)
      stop.current = null
      setTimeout(() => box.current?.focus(), 30)
    }
  }

  if (!SERVED) return <Offline />
  const ready = health?.ok
  return (
    <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,1fr)_320px]">
      <Card className="flex h-[calc(100vh-128px)] min-h-[520px] flex-col overflow-hidden p-0 lg:h-[calc(100vh-112px)]">
        <div className="flex items-center gap-3 border-b border-border px-5 py-3.5">
          <MessageCircle className="size-[18px] text-blue" />
          <div className="min-w-0">
            <div className="text-[15px] font-[480] text-ink">Ask about this run</div>
            <div className="truncate text-[12.5px] text-subdued">{d.label} · answers from the run's data, as of now</div>
          </div>
          <span className={cn("ml-auto hidden items-center gap-2 rounded-full px-3 py-1.5 text-[12.5px] sm:inline-flex",
            health == null ? "bg-paper text-subdued" : ready ? "bg-ok-bg text-ok" : "bg-bad-bg text-bad")}>
            <span className={cn("size-1.5 rounded-full", health == null ? "bg-subdued" : ready ? "m-breathe bg-ok" : "bg-bad")} />
            {health == null ? "Connecting…" : ready ? health.model : "Model offline"}
          </span>
          {msgs.length > 0 && (
            <Button variant="pale" size="sm" disabled={busy} onClick={() => setMsgs([])} aria-label="Start a new chat"><Eraser />New chat</Button>
          )}
        </div>

        <div className="flex-1 overflow-y-auto px-4 py-6 sm:px-6" aria-live="polite">
          {msgs.length === 0 ? (
            <div className="mx-auto flex max-w-[720px] flex-col gap-7 pt-4">
              <div className="flex flex-col items-center text-center">
                <div className="dark flex size-14 items-center justify-center rounded-full bg-canvas"><Mark className="size-8" /></div>
                <h2 className="mt-4 text-[26px] font-[480] leading-tight tracking-[0.005em] text-ink">What would you like to know?</h2>
                <p className="mt-2 max-w-[460px] text-[15px] leading-[1.55] text-subdued">
                  Ask about the {d.total} bugs, any project or step, or a single bug by its id. Pick a question to start.
                </p>
              </div>
              <div className="grid gap-3 sm:grid-cols-2">
                {suggestions(d).map((g) => (
                  <div key={g.group} className="flex flex-col gap-2">
                    <span className="pl-1 text-[12px] font-[480] tracking-[0.02em] text-subdued uppercase">{g.group}</span>
                    {g.items.map((q) => (
                      <button key={q} type="button" disabled={!ready} onClick={() => ask(q)}
                        className="rounded-[14px] border border-border bg-white px-4 py-3 text-left text-[14.5px] leading-[1.45] text-ink transition-colors duration-300 hover:border-[rgba(82,102,235,0.4)] hover:bg-[rgba(82,102,235,0.05)] disabled:opacity-50">
                        {q}
                      </button>
                    ))}
                  </div>
                ))}
              </div>
            </div>
          ) : (
            <div className="mx-auto flex max-w-[760px] flex-col gap-5">
              {msgs.map((m, j) => <Bubble key={j} m={m} streaming={busy && j === msgs.length - 1} />)}
            </div>
          )}
          <div ref={end} />
        </div>

        <form className="border-t border-border bg-lavender px-4 py-3.5 sm:px-6" onSubmit={(e) => { e.preventDefault(); ask(text) }}>
          <div className="mx-auto flex max-w-[760px] items-end gap-2 rounded-[26px] border border-border bg-white py-1.5 pr-1.5 pl-5 shadow-[0_0_3px_rgba(28,28,35,0.06)] focus-within:border-[rgba(82,102,235,0.5)]">
            <label htmlFor="ask-box" className="sr-only">Your question</label>
            <textarea id="ask-box" ref={box} rows={1} value={text} onChange={(e) => setText(e.target.value)} autoFocus
              placeholder={ready === false ? "The local model is offline. Start Ollama, then ask." : "Ask about the run, a project, or a bug id…"}
              onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); ask(text) } }}
              className="max-h-[180px] min-h-[40px] flex-1 resize-none bg-transparent py-2.5 text-[15px] leading-[1.45] text-ink outline-none placeholder:text-subdued" />
            {busy
              ? <Button type="button" size="icon" variant="pale" onClick={() => stop.current?.abort()} aria-label="Stop the answer"><Square className="fill-current" /></Button>
              : <Button type="submit" size="icon" disabled={!text.trim() || !ready} aria-label="Send"><ArrowUp /></Button>}
          </div>
          <p className="mx-auto mt-2 max-w-[760px] text-center text-[12px] text-subdued">Enter to send · Shift+Enter for a new line · answers can be wrong, check them against the other pages</p>
        </form>
      </Card>

      <div className="hidden flex-col gap-4 xl:flex">
        <Card>
          <CardHeader><CardTitle>What it can see</CardTitle><CardDescription>Read fresh for every question.</CardDescription></CardHeader>
          <CardContent className="flex flex-col gap-3 text-[14px] leading-[1.5] text-ink">
            {[["Totals and every project", `${d.done} of ${d.total} bugs, ${d.fixed} fixed`],
              ["Every pipeline step", "how many bugs got through each one"],
              ["One row per bug", "self-test verdict, official result, time"],
              ["A bug's fixer report", "when you name the bug: its plan, checks and the change it made"]].map(([a, b]) => (
              <div key={a} className="flex gap-3"><Check className="mt-0.5 size-4 shrink-0 text-blue" /><div><b className="font-[480]">{a}</b><div className="text-[13px] text-subdued">{b}</div></div></div>
            ))}
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle>Tips</CardTitle></CardHeader>
          <CardContent className="flex flex-col gap-2.5 text-[13.5px] leading-[1.5] text-subdued">
            <p>Name a bug as <code className="rounded-[6px] bg-paper px-1.5 py-0.5 font-mono text-[12.5px] text-ink">django-11099</code> or its full id to get its details.</p>
            <p>Ask follow-ups: the chat remembers the conversation.</p>
            <p>It never sees the official fixes or hidden tests, only what the run recorded.</p>
          </CardContent>
        </Card>
        <div className="dark flex gap-3 rounded-[12px] bg-canvas p-4 text-[13px] leading-[1.5] text-silver">
          <ShieldCheck className="mt-0.5 size-4 shrink-0 text-pearl" />
          <span>Private: the page, the questions and the model all stay on this computer.</span>
        </div>
      </div>
    </div>
  )
}
