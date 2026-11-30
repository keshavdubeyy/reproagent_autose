import { useState, type ReactNode } from "react"
import { ArrowDown, ArrowRight, Ban, Check, Container, Crosshair, Gavel, Map, Play, Repeat, Search, Wrench, FileText } from "lucide-react"
import { Landscape } from "@/components/scenes"
import { cn } from "@/lib/utils"
import type { RunData } from "@/types"

/* "How it works", built on the Mercury guide: an atmospheric opening, pale ruled chapters, one luminous
   line-and-glow study per loop, a dark proof strip and a dark closing. Who does the work is told by surface, not
   by hue: the harness gets the pale blue wash, the AI model the raised charcoal card, running code lavender
   paper and the grader a white panel with a dashed edge. Blue stays for selection and small emphasis. */

type Actor = "harness" | "ai" | "run" | "grader" | "input"
const SURFACE: Record<Actor, { label: string; cls: string; sub: string }> = {
  harness: { label: "Harness", cls: "bg-[rgba(82,102,235,0.1)] text-ink", sub: "text-subdued" },
  ai: { label: "AI model", cls: "bg-panel text-pearl", sub: "text-silver" },
  run: { label: "Running code", cls: "bg-paper text-ink", sub: "text-subdued" },
  grader: { label: "Grader", cls: "border border-dashed border-[rgba(112,115,147,0.5)] bg-card text-ink", sub: "text-subdued" },
  input: { label: "Input", cls: "bg-card text-ink", sub: "text-subdued" },
}
const EASE = "transition-[background-color,box-shadow,transform] duration-300 ease-[cubic-bezier(0,0,.2,1)]"

function Swatch({ a, children }: { a: Actor; children?: ReactNode }) {
  return (
    <span className="inline-flex items-center gap-2 text-[14px] text-subdued">
      <span className={cn("size-4 rounded-[4px]", SURFACE[a].cls)} />{children ?? SURFACE[a].label}
    </span>
  )
}

/* A ruled chapter: thin top rule, Chapter type 24px below it, an optional lead, then 40px to the content. */
function Chapter({ title, lead, children }: { title: string; lead?: ReactNode; children: ReactNode }) {
  return (
    <section className="border-t border-[#c3c3cc] pt-6">
      <h2 className="t-chapter text-ink">{title}</h2>
      {lead && <p className="t-body mt-2 max-w-[672px] text-subdued">{lead}</p>}
      <div className="mt-10">{children}</div>
    </section>
  )
}

/* ---------- Luminous studies ---------- */

function Glow({ id }: { id: string }) {
  return (
    <defs>
      <radialGradient id={`${id}-g`} cx="0.5" cy="0.5" r="0.5">
        <stop offset="0" stopColor="#d8f1ff" stopOpacity="0.14" />
        <stop offset="0.6" stopColor="#b8d6ff" stopOpacity="0.05" />
        <stop offset="1" stopColor="#b8d6ff" stopOpacity="0" />
      </radialGradient>
      <filter id={`${id}-b8`} x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="8" /></filter>
      <filter id={`${id}-b16`} x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="16" /></filter>
      <marker id={`${id}-arr`} viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
        <path d="M1 1 L9 5 L1 9" fill="none" stroke="#ededf3" strokeOpacity="0.7" strokeWidth="1.4" />
      </marker>
    </defs>
  )
}

function Node({ x, y, label, sub, id, anchor = "middle", dx = 0, dy = 0 }: { x: number; y: number; label: string; sub?: string; id: string; anchor?: "start" | "middle" | "end"; dx?: number; dy?: number }) {
  return (
    <g>
      <circle cx={x} cy={y} r="12" fill="#ededf3" opacity="0.45" filter={`url(#${id}-b8)`} />
      <circle cx={x} cy={y} r="5.5" fill="#ededf3" />
      <text x={x + dx} y={y + dy} textAnchor={anchor} fill="#ededf3" fontSize="17" fontWeight="480" fontFamily="Inter Variable, Inter, sans-serif">{label}</text>
      {sub && <text x={x + dx} y={y + dy + 20} textAnchor={anchor} fill="#c3c3cc" fontSize="13.5" fontFamily="Inter Variable, Inter, sans-serif">{sub}</text>}
    </g>
  )
}

/* The basic tool loop: four points on one bright orbit. */
function ToolLoopStudy() {
  const id = "tl", cx = 248, cy = 166, rx = 104, ry = 82
  return (
    <svg viewBox="0 0 496 331" className="h-auto w-full" role="img" aria-label="A loop of four steps: the AI asks for a tool, the harness checks the request, the tool runs, the result goes back to the AI.">
      <Glow id={id} />
      <circle cx={cx} cy={cy} r="190" fill={`url(#${id}-g)`} />
      <g fill="none" stroke="#ededf3">
        <ellipse cx={cx} cy={cy} rx="236" ry="58" opacity="0.1" transform={`rotate(-10 ${cx} ${cy})`} />
        <ellipse cx={cx} cy={cy} rx="140" ry="140" opacity="0.08" strokeDasharray="1 5" />
      </g>
      <ellipse cx={cx} cy={cy} rx={rx} ry={ry} fill="none" stroke="#cfe0ff" strokeOpacity="0.55" strokeWidth="9" filter={`url(#${id}-b16)`} />
      <ellipse cx={cx} cy={cy} rx={rx} ry={ry} fill="none" stroke="#ededf3" strokeOpacity="0.75" strokeWidth="1.6" />
      {/* clockwise direction marks */}
      <path d={`M ${cx + 58} ${cy - 69} l 10 6`} stroke="#ededf3" strokeOpacity="0.8" markerEnd={`url(#${id}-arr)`} />
      <path d={`M ${cx - 58} ${cy + 69} l -10 -6`} stroke="#ededf3" strokeOpacity="0.8" markerEnd={`url(#${id}-arr)`} />
      <Node id={id} x={cx - rx} y={cy} label="AI asks" sub="for one tool" anchor="end" dx={-18} dy={-2} />
      <Node id={id} x={cx} y={cy - ry} label="Harness checks" sub="allowed? turns left?" dy={-44} />
      <Node id={id} x={cx + rx} y={cy} label="Tool runs" sub="read, edit or run" anchor="start" dx={18} dy={-2} />
      <Node id={id} x={cx} y={cy + ry} label="Result goes back" sub="trimmed to fit" dy={34} />
    </svg>
  )
}

/* The fix loop: an entry (state the cause), a bright ring of edit → run → verdict, and an exit (submit). */
function FixLoopStudy() {
  const id = "fl", cx = 248, cy = 318, r = 116
  const at = (deg: number) => [cx + r * Math.cos((deg * Math.PI) / 180), cy + r * Math.sin((deg * Math.PI) / 180)]
  const [ex, ey] = at(-90), [rx, ry] = at(30), [vx, vy] = at(150)
  const label = { fill: "#ededf3", fontSize: 17, fontWeight: 480, fontFamily: "Inter Variable, Inter, sans-serif" } as const
  const small = { fill: "#c3c3cc", fontSize: 13.5, fontFamily: "Inter Variable, Inter, sans-serif" } as const
  return (
    <svg viewBox="0 0 496 620" className="h-auto w-full" role="img" aria-label="The fix loop: state the cause, then read and edit, run the check and read the verdict, repeating up to 18 turns; submit only when the verdict is fixed.">
      <Glow id={id} />
      <circle cx={cx} cy={cy} r="240" fill={`url(#${id}-g)`} />
      <g fill="none" stroke="#ededf3">
        <ellipse cx={cx} cy={cy} rx="226" ry="74" opacity="0.1" transform={`rotate(-20 ${cx} ${cy})`} />
        <ellipse cx={cx} cy={cy} rx="204" ry="100" opacity="0.08" transform={`rotate(26 ${cx} ${cy})`} />
        <circle cx={cx} cy={cy} r="186" opacity="0.08" strokeDasharray="1 5" />
      </g>
      <circle cx={cx} cy={cy} r={r} fill="none" stroke="#cfe0ff" strokeOpacity="0.55" strokeWidth="10" filter={`url(#${id}-b16)`} />
      <circle cx={cx} cy={cy} r={r} fill="none" stroke="#ededf3" strokeOpacity="0.8" strokeWidth="1.8" />
      {[-30, 90, 210].map((deg) => {
        const [x, y] = at(deg), t = ((deg + 90) * Math.PI) / 180
        return <path key={deg} d={`M ${x - 9 * Math.cos(t)} ${y - 9 * Math.sin(t)} L ${x + 2 * Math.cos(t)} ${y + 2 * Math.sin(t)}`}
          stroke="#ededf3" strokeOpacity="0.8" markerEnd={`url(#${id}-arr)`} />
      })}
      <text x={cx} y={cy - 4} textAnchor="middle" {...small}>repeats, up to</text>
      <text x={cx} y={cy + 16} textAnchor="middle" {...small}>18 turns</text>
      {/* entry */}
      <text x={cx} y="44" textAnchor="middle" {...label}>Explain the cause</text>
      <text x={cx} y="64" textAnchor="middle" {...small}>required before any edit</text>
      <path d={`M ${cx} 80 L ${cx} ${ey - 18}`} stroke="#ededf3" strokeOpacity="0.55" strokeDasharray="3 5" markerEnd={`url(#${id}-arr)`} />
      <Node id={id} x={ex} y={ey} label="Read and edit" sub="given functions only" anchor="start" dx={18} dy={-32} />
      <Node id={id} x={rx} y={ry} label="Run the check" sub="example + tests" anchor="start" dx={-4} dy={50} />
      <Node id={id} x={vx} y={vy} label="Verdict" sub="4 possible answers" anchor="end" dx={4} dy={50} />
      {/* exit */}
      <path d={`M ${cx} ${cy + r + 18} L ${cx} 548`} stroke="#9fb0ff" strokeOpacity="0.7" strokeDasharray="3 5" markerEnd={`url(#${id}-arr)`} />
      <text x={cx + 10} y={cy + r + 52} textAnchor="start" {...small}>only on "fixed"</text>
      <circle cx={cx} cy="562" r="12" fill="#9fb0ff" opacity="0.5" filter={`url(#${id}-b8)`} />
      <circle cx={cx} cy="562" r="5.5" fill="#9fb0ff" />
      <text x={cx} y="600" textAnchor="middle" {...label}>Submit</text>
    </svg>
  )
}

/* ---------- 1. Opening ---------- */

function Opening({ d }: { d: RunData }) {
  return (
    <div className="dark relative overflow-hidden rounded-[16px] bg-canvas">
      <Landscape progress={d.total ? d.done / d.total : 0} />
      <div className="relative mx-auto flex min-h-[560px] max-w-[672px] flex-col items-center px-4 pt-14 pb-40 text-center sm:min-h-[640px] sm:pt-16">
        <h1 className="t-display text-pearl">A bug report goes in. A tested fix comes out.</h1>
        <p className="t-lead mt-3 text-[#dcdce6]">
          A small AI model on our own GPU reads the code and writes the change. Plain Python, the harness, decides every step,
          runs real code to check the work and refuses anything that breaks the rules.
        </p>
        <div className="mt-10 flex flex-wrap justify-center gap-2">
          {["Find it · steps 1–4", "Fix it · step 5", "Grade it · separately"].map((t) => (
            <span key={t} className="glass t-action inline-flex h-10 items-center rounded-[40px] px-5 text-pearl">{t}</span>
          ))}
        </div>
      </div>
    </div>
  )
}

/* ---------- 2. The assembly line ---------- */

type Stage = { key: string; n: string; title: string; who: Actor; also?: Actor[]; icon: typeof Map; short: string; analogy: string; does: string[]; gets: string; gives: string; tech: string }
const STAGES: Stage[] = [
  {
    key: "report", n: "In", title: "Bug report", who: "input", icon: FileText, short: "A GitHub issue in plain words",
    analogy: "A customer's complaint: when I do this, that goes wrong.",
    does: ["The issue as a user wrote it, usually with a small code example and what went wrong.",
      "The answer, meaning the real fix and the hidden tests, is removed before anything else sees it."],
    gets: "One of 300 SWE-bench Lite issues from 12 real Python projects such as Django, sympy and matplotlib.",
    gives: "The public bug report and a copy of the code with no git history.", tech: "scripts/build_benchmark.py",
  },
  {
    key: "index", n: "Step 1", title: "Map the code", who: "harness", icon: Map, short: "Every function, and who calls whom",
    analogy: "Drawing the floor plan of a large building before searching it.",
    does: ["Reads every Python file and lists each class, function and method with its exact lines.",
      "Records how they connect: what calls what, what inherits from what.", "No AI here, only parsing."],
    gets: "The code snapshot.", gives: "A searchable map of the project.", tech: "autose/repo_index · layer 1",
  },
  {
    key: "trace", n: "Step 2", title: "Replay the bug", who: "run", icon: Play, short: "Run the report's example, record what ran",
    analogy: "Security-camera footage: which rooms did the bug actually walk through?",
    does: ["Takes the code example from the report and runs it in a sandbox, or in the bug's own Docker image.",
      "Records every function that ran and where the error was raised.",
      "Evidence from running code can't be argued with, unlike a model's guess."],
    gets: "The report's example and the code.", gives: "The functions that ran, and the error.", tech: "autose/trace",
  },
  {
    key: "retrieve", n: "Step 3", title: "Shortlist suspects", who: "harness", icon: Search, short: "Four search methods vote",
    analogy: "Asking four different witnesses, then combining their answers.",
    does: ["Names mentioned in the report: functions, classes, file paths, error messages.",
      "Keyword match, like a classic search engine (BM25).",
      "Neighbours on the code map.",
      "Meaning match from a small embedding model (nomic-embed-text).",
      "The four rankings merge into one list; functions that ran in step 2 move up."],
    gets: "Report, map and trace.", gives: "A ranked shortlist of suspect functions.", tech: "autose/retrieval · layer 2",
  },
  {
    key: "locate", n: "Step 4", title: "Find the faulty function", who: "ai", also: ["harness"], icon: Crosshair, short: "A detective with a fixed checklist",
    analogy: "A detective who must fill in a fixed checklist, with a supervisor reviewing the case file.",
    does: ["The harness walks the AI through five short checkpoints in a fixed order.",
      "At each one the AI may use four reading tools; the harness runs them and hands back the result.",
      "The AI writes a diagnosis, then a reviewer pass checks it against the code.",
      "If the AI names nothing usable, the harness falls back to the top search result."],
    gets: "Report, shortlist and trace.", gives: "The functions to edit and a root cause.", tech: "autose/agents · layer 3",
  },
  {
    key: "fix", n: "Step 5", title: "Fix and self-test", who: "ai", also: ["harness", "run"], icon: Wrench, short: "Edit, run, read the verdict, repeat",
    analogy: "A mechanic who must say what's broken before touching anything, and test-drive before handing back the keys.",
    does: ["The AI edits only the located functions, through six tools.",
      "Every check runs the report's example and nearby tests on the changed code.",
      "The harness turns the result into a verdict: fixed, partly fixed, can't tell or not fixed.",
      "The rules are enforced by the harness, not just asked for."],
    gets: "Located functions and the diagnosis.", gives: "One patch: the best checked attempt.", tech: "autose/patch · layer 4",
  },
  {
    key: "grade", n: "Out", title: "Official grade", who: "grader", icon: Gavel, short: "Hidden tests decide",
    analogy: "An independent examiner with the answer sheet, in a different room.",
    does: ["The patch is applied in the bug's official SWE-bench Docker image.",
      "The tests the project's developers wrote for the real fix run against it.",
      "Only the grader can read the answer key, so no earlier step can peek."],
    gets: "The patch.", gives: "Resolved or not, per bug.", tech: "autose/evaluation",
  },
]

function Flow({ className }: { className?: string }) {
  return (
    <span className={cn("flex shrink-0 items-center justify-center text-subdued", className)} aria-hidden="true">
      <ArrowDown className="size-4 xl:hidden" /><ArrowRight className="hidden size-4 xl:block" />
    </span>
  )
}

function AssemblyLine() {
  const [sel, setSel] = useState("locate")
  const s = STAGES.find((x) => x.key === sel)!
  return (
    <Chapter title="Seven stations, one bug at a time"
      lead="Every bug moves through the same stations, left to right. The surface shows who does the work. Select a station to see inside it.">
      <div className="mb-6 flex flex-wrap gap-x-6 gap-y-2">
        {(["harness", "ai", "run", "grader"] as Actor[]).map((a) => <Swatch key={a} a={a} />)}
      </div>
      <ol className="flex flex-col xl:flex-row xl:items-stretch">
        {STAGES.map((st, i) => {
          const on = st.key === sel
          const S = SURFACE[st.who]
          return (
            <li key={st.key} className="flex flex-col xl:min-w-0 xl:flex-1 xl:flex-row">
              <button type="button" onClick={() => setSel(st.key)} aria-pressed={on}
                className={cn("flex w-full flex-1 items-center gap-3 rounded-[12px] p-4 text-left xl:flex-col xl:items-start", EASE, S.cls,
                  on ? "ring-2 ring-blue ring-offset-2 ring-offset-lavender" : "hover:-translate-y-0.5")}>
                <st.icon className="size-[18px] shrink-0 opacity-80" />
                <span className="min-w-0">
                  <span className={cn("block text-[13px]", S.sub)}>{st.n}</span>
                  <span className="block text-[16px] leading-tight font-[480]">{st.title}</span>
                  <span className={cn("mt-1 block text-[13px] leading-snug", S.sub)}>{st.short}</span>
                </span>
              </button>
              {i < STAGES.length - 1 && <Flow className="h-6 xl:h-auto xl:w-5" />}
            </li>
          )
        })}
      </ol>

      <div className="mt-8 rounded-[12px] bg-card p-6 sm:p-8" aria-live="polite">
        <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1">
          <h3 className="t-heading text-ink">{s.title}</h3>
          <span className="flex flex-wrap gap-x-4 gap-y-1">{[s.who, ...(s.also ?? [])].map((a) => <Swatch key={a} a={a} />)}</span>
          <code className="ml-auto text-[13px] text-subdued">{s.tech}</code>
        </div>
        <p className="t-body mt-2 text-subdued">Think of it as {s.analogy.charAt(0).toLowerCase() + s.analogy.slice(1)}</p>
        <div className="mt-8 grid gap-8 lg:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
          <ul className="flex flex-col">
            {s.does.map((t) => (
              <li key={t} className="t-small flex gap-3 border-t border-border py-3 text-ink first:border-0 first:pt-0">
                <ArrowRight className="mt-1 size-4 shrink-0 text-blue" />{t}
              </li>
            ))}
          </ul>
          <dl className="flex flex-col gap-3">
            <div className="rounded-[12px] bg-lavender p-5"><dt className="text-[14px] text-subdued">Takes in</dt><dd className="t-small mt-1 text-ink">{s.gets}</dd></div>
            <div className="rounded-[12px] bg-lavender p-5"><dt className="text-[14px] text-subdued">Hands on</dt><dd className="t-small mt-1 text-ink">{s.gives}</dd></div>
          </dl>
        </div>
      </div>
    </Chapter>
  )
}

/* ---------- 3. Who does what ---------- */

const ROLES: { a: Actor; title: string; tag: string; items: string[] }[] = [
  {
    a: "harness", title: "The harness", tag: "Decides every step",
    items: ["Runs the steps in a fixed order.", "Hands the AI a short list of tools and runs each call itself.",
      "Sets a turn limit for every loop.", "Keeps the AI's memory small: short notes between checkpoints, old output trimmed.",
      "Refuses edits and hand-ins that break the rules.", "Keeps the best checked attempt, not the last."],
  },
  {
    a: "ai", title: "The AI model", tag: "Reads, reasons, writes",
    items: ["Reads code through the tools and decides where to look next.", "Explains the bug: what happens, what should, and why.",
      "Picks the function to blame and writes the change.", "Reacts to the check's feedback and tries again.",
      "qwen3:14b in Ollama on one GPU, 16K tokens of memory. Nothing leaves the machine."],
  },
  {
    a: "run", title: "Running code", tag: "Shows what actually happens",
    items: ["Runs the report's example before any AI step, to see which functions ran.", "Runs the example and nearby tests again on every attempted fix.",
      "Lines that fail for environment reasons can't judge a fix, so they're set aside.", "The AI can claim anything; the run shows what's true."],
  },
]
const NEVER = ["See the real fix or the hidden tests", "Change code outside the functions it was given", "Run shell commands or touch files directly",
  "Hand in a fix the check hasn't confirmed, while turns remain", "Skip a step or choose the order of steps", "Leave a file that no longer parses"]

function WhoDoesWhat() {
  return (
    <Chapter title="The AI does the work. The harness runs the job."
      lead="Small models lose track, repeat themselves and say a fix works without checking. So the AI gets narrow jobs, and the control lives in plain Python.">
      <div className="grid gap-8 lg:grid-cols-3">
        {ROLES.map((r) => {
          const S = SURFACE[r.a]
          return (
            <div key={r.a} className={cn("flex flex-col rounded-[12px] p-8", S.cls)}>
              <h3 className="t-heading">{r.title}</h3>
              <p className={cn("mt-2 text-[16px]", S.sub)}>{r.tag}</p>
              <ul className="mt-6 flex flex-col gap-3">
                {r.items.map((t) => <li key={t} className="t-small flex gap-3"><Check className={cn("mt-1 size-4 shrink-0", r.a === "ai" ? "text-[#9fb0ff]" : "text-blue")} />{t}</li>)}
              </ul>
            </div>
          )
        })}
      </div>
      <div className="mt-8 rounded-[12px] bg-card p-8">
        <h3 className="t-body-heading flex items-center gap-2 text-ink"><Ban className="size-[18px] text-bad" />What the AI can never do</h3>
        <ul className="mt-4 grid gap-x-8 sm:grid-cols-2">
          {NEVER.map((t) => <li key={t} className="t-small border-t border-border py-3 text-ink">{t}</li>)}
        </ul>
      </div>
    </Chapter>
  )
}

/* ---------- 4. Proof strip ---------- */

function Proof({ d }: { d: RunData }) {
  const cells = [
    [`${d.fixed}`, `bugs fixed of ${d.done}, by the official hidden tests`],
    ["60.5%", "right function found, vs. 21.0% from search alone (84 bugs)"],
    ["75%", "of the self-test's \"fixed\" verdicts are right, up from 45%"],
    ["0", "calls to a hosted model: every model runs locally"],
  ]
  return (
    <section className="dark rounded-[16px] bg-canvas px-6 py-16 text-pearl sm:px-8">
      <h2 className="t-heading-lg mx-auto max-w-[672px] text-center">A small model, kept honest by real code.</h2>
      <div className="mx-auto mt-[72px] grid max-w-[1024px] gap-y-10 sm:grid-cols-2 xl:grid-cols-4">
        {cells.map(([n, l], i) => (
          <div key={l} className={cn("flex flex-col items-center px-8 text-center", i > 0 && "xl:border-l xl:border-[rgba(175,178,206,0.36)]", i % 2 === 1 && "sm:border-l sm:border-[rgba(175,178,206,0.36)]")}>
            <div className="t-stat">{n}</div>
            <div className="mt-2 text-[16px] leading-snug text-silver">{l}</div>
          </div>
        ))}
      </div>
    </section>
  )
}

/* ---------- 5. The basic loop ---------- */

const LOOP_POINTS = [
  ["The AI asks", "For one tool at a time, for example \"show me the code of Foo.bar\"."],
  ["The harness checks", "Is that tool allowed here? Is the edit inside the given functions? Are turns left?"],
  ["The tool runs", "It reads code, searches, applies an edit to a scratch copy, or runs the example."],
  ["The result goes back", "Shortened to fit the AI's memory; old results are trimmed. Three replies in a row without a tool call end the loop."],
]

function BasicLoop() {
  return (
    <Chapter title="One small loop, used everywhere." lead="Both AI steps, finding and fixing, are built from this loop. The AI never runs anything itself: it asks, and the harness decides.">
      <div className="grid items-center gap-8 lg:grid-cols-[minmax(0,496px)_minmax(0,408px)] lg:justify-between">
        <div className="dark overflow-hidden rounded-[12px] bg-canvas"><ToolLoopStudy /></div>
        <ol className="flex flex-col">
          {LOOP_POINTS.map(([t, d], i) => (
            <li key={t} className="border-t border-[#c3c3cc] py-4 first:border-0 first:pt-0">
              <div className="t-body-heading text-ink"><span className="mr-2 text-subdued tabular-nums">{i + 1}</span>{t}</div>
              <p className="t-small mt-1 text-subdued">{d}</p>
            </li>
          ))}
        </ol>
      </div>
    </Chapter>
  )
}

/* ---------- 6. Finding ---------- */

const CHECKPOINTS: { n: string; title: string; text: string; turns?: number }[] = [
  { n: "1", title: "Pick a suspect", text: "From the shortlist, the trace and clues in the report, name the most likely function.", turns: 4 },
  { n: "2–3", title: "Study its file", text: "The harness hands over the file's outline and who calls the suspect; the AI checks the neighbours.", turns: 3 },
  { n: "4", title: "Compare with rivals", text: "The harness shows the closest look-alike functions side by side; the AI picks which ones to edit.", turns: 3 },
  { n: "5", title: "Write the diagnosis", text: "From each checkpoint's short note: what goes wrong, where and why. Answered in a fixed format." },
  { n: "R", title: "Reviewer double-checks", text: "A second pass reads the code again and corrects the diagnosis if the evidence disagrees.", turns: 3 },
  { n: "✓", title: "Harness tidies up", text: "Matches names to real functions on the code map, or falls back to the top search hit." },
]
const READ_TOOLS = [
  ["get_code", "The code of one function or class"],
  ["get_file_context", "Up to 120 lines of a file"],
  ["search_codebase", "Search every file for a pattern, first 30 hits"],
  ["get_subgraph", "What a function calls, what calls it, what it inherits"],
]

function ToolList({ title, rows, note, dark }: { title: string; rows: string[][]; note?: string; dark?: boolean }) {
  return (
    <div className={cn("rounded-[12px] p-8", dark ? "dark bg-panel text-pearl" : "bg-card text-ink")}>
      <h3 className="t-body-heading">{title}</h3>
      <dl className="mt-4 flex flex-col">
        {rows.map(([n, d]) => (
          <div key={n} className="grid gap-1 border-t border-border py-3 first:border-0 sm:grid-cols-[156px_minmax(0,1fr)] sm:gap-4">
            <dt><code className="text-[14px]">{n}</code></dt>
            <dd className={cn("text-[15px]", dark ? "text-silver" : "text-subdued")}>{d}</dd>
          </div>
        ))}
      </dl>
      {note && <p className={cn("mt-3 text-[14px]", dark ? "text-silver" : "text-subdued")}>{note}</p>}
    </div>
  )
}

function Finding() {
  return (
    <Chapter title="Finding the bug is a checklist, not a wander."
      lead="Instead of one long free-roaming agent, the harness runs short checkpoints in a fixed order, each with its own turn limit. Only a short note moves on to the next, so the small model never runs out of memory.">
      <div className="grid gap-8 lg:grid-cols-[minmax(0,1fr)_minmax(0,408px)]">
        <ol className="flex flex-col rounded-[12px] bg-card p-8">
          {CHECKPOINTS.map((c) => (
            <li key={c.n} className="grid grid-cols-[40px_minmax(0,1fr)_auto] gap-4 border-t border-border py-4 first:border-0 first:pt-0 last:pb-0">
              <span className="flex size-10 items-center justify-center rounded-full bg-panel text-[14px] font-[480] text-pearl tabular-nums">{c.n}</span>
              <div>
                <div className="t-body-heading text-ink">{c.title}</div>
                <p className="t-small mt-1 text-subdued">{c.text}</p>
              </div>
              <span className="pt-1 text-[14px] whitespace-nowrap text-subdued tabular-nums">{c.turns ? `≤ ${c.turns} turns` : ""}</span>
            </li>
          ))}
        </ol>
        <div className="flex flex-col gap-8">
          <ToolList dark title="Four reading tools" rows={READ_TOOLS} note="Read-only. In this step the AI can look, not touch." />
          <div className="rounded-[12px] bg-paper p-8">
            <h3 className="t-body-heading text-ink">What comes out</h3>
            <p className="t-small mt-2 text-subdued">The function to blame, any look-alikes that need the same change, and a short report: root cause, steps, expected and observed behaviour.</p>
          </div>
        </div>
      </div>
    </Chapter>
  )
}

/* ---------- 7. Fixing ---------- */

const VERDICTS = [
  ["Fixed", "Every line that showed the bug now behaves. Submit is allowed.", "bg-ok"],
  ["Partly fixed", "Some bug lines fixed, some not. Keep going.", "bg-warn"],
  ["Can't tell", "Nothing in the report can judge this fix. Submit is allowed, but it's a guess.", "bg-subdued"],
  ["Not fixed", "Still wrong, or something new broke. The feedback says what and where.", "bg-bad"],
]
const RULES: [string, string][] = [
  ["Explain before you edit", "An edit before a stated root cause is refused."],
  ["Keep the change small", "Rewriting most of a function needs a written reason, or it's refused."],
  ["Stay in your lane", "Edits outside the given functions, that don't match the code exactly, or that break the file, are refused."],
  ["Test before you hand in", "Submit is refused until the check says fixed, while turns remain."],
  ["Best, not last", "When the 18 turns run out, the best checked attempt is kept."],
  ["Follow the evidence", "If a check shows the error coming from another function, the harness adds it: two per check, six in all."],
]
const FIX_TOOLS = [
  ["state_cause", "What's wrong, what should happen, and why"],
  ["view_code", "The current code of a function it may edit"],
  ["replace", "Swap a few exact lines inside that function"],
  ["write_function", "A whole new version, or a small new helper"],
  ["run_check", "Run the example and nearby tests on the change"],
  ["submit", "Hand in the current code as the fix"],
]

function Fixing() {
  return (
    <Chapter title="Fixing is the one real loop. The rules are enforced."
      lead="Edit, run, read the verdict, repeat. Writing these rules into the prompt alone didn't help: a 4B model given them as advice fixed 0 of 19 bugs, against 2 of 19 without them. So the harness enforces them instead.">
      <div className="grid items-center gap-8 lg:grid-cols-[minmax(0,408px)_minmax(0,496px)] lg:justify-between">
        <ol className="flex flex-col">
          {RULES.map(([t, d], i) => (
            <li key={t} className="border-t border-[#c3c3cc] py-4 first:border-0 first:pt-0">
              <div className="t-body-heading text-ink"><span className="mr-2 text-subdued tabular-nums">{i + 1}</span>{t}</div>
              <p className="t-small mt-1 text-subdued">{d}</p>
            </li>
          ))}
        </ol>
        <div className="dark overflow-hidden rounded-[12px] bg-canvas"><FixLoopStudy /></div>
      </div>
      <div className="mt-10 grid overflow-hidden rounded-[12px] bg-card sm:grid-cols-2 xl:grid-cols-4">
        {VERDICTS.map(([t, d, dot], i) => (
          <div key={t} className={cn("p-6", i > 0 && "border-t border-border sm:border-t-0", i % 2 === 1 && "sm:border-l", i === 2 && "sm:border-t xl:border-t-0 xl:border-l", i === 3 && "sm:border-t xl:border-t-0")}>
            <div className="t-body-heading flex items-center gap-2 text-ink"><span className={cn("size-2 rounded-full", dot)} />{t}</div>
            <p className="mt-1 text-[15px] leading-snug text-subdued">{d}</p>
          </div>
        ))}
      </div>
      <div className="mt-8"><ToolList title="Six fixing tools" rows={FIX_TOOLS} note="No shell and no file system: every edit goes through the harness, which applies it to a scratch copy." /></div>
    </Chapter>
  )
}

/* ---------- 8. Closing ---------- */

const BELT: { t: string; icon: typeof Map }[] = [
  { t: "Get the bug's image", icon: Container }, { t: "Map", icon: Map }, { t: "Replay", icon: Play }, { t: "Shortlist", icon: Search },
  { t: "Find", icon: Crosshair }, { t: "Fix", icon: Wrench }, { t: "Grade", icon: Gavel }, { t: "Clean up", icon: Repeat },
]

function Closing() {
  return (
    <section className="dark rounded-[16px] bg-canvas px-6 py-16 text-pearl sm:px-8">
      <div className="mx-auto max-w-[1024px]">
        <h2 className="t-heading-lg mx-auto max-w-[672px] text-center">Same stations, every bug. The answers stay locked away.</h2>
        <ol className="mt-10 flex flex-wrap items-center justify-center gap-x-1 gap-y-2">
          {BELT.map((b, i) => (
            <li key={b.t} className="flex items-center gap-1">
              <span className="t-action inline-flex h-10 items-center gap-2 rounded-[40px] bg-[rgba(156,180,232,0.2)] px-5 text-pearl"><b.icon className="size-4" />{b.t}</span>
              {i < BELT.length - 1 && <ArrowRight className="size-4 text-silver" aria-hidden="true" />}
            </li>
          ))}
        </ol>
        <div className="mt-[72px] grid gap-8 lg:grid-cols-2">
          <div className="rounded-[12px] bg-panel p-8">
            <h3 className="t-heading">One script, one bug at a time</h3>
            <p className="t-body mt-2 text-silver">run.sh walks the bugs through the stations, then frees the disk. Each station saves its output, so a stopped run picks up where it left off.</p>
          </div>
          <div className="rounded-[12px] bg-panel p-8">
            <h3 className="t-heading">The answer-key wall</h3>
            <p className="t-body mt-2 text-silver">Steps 1 to 5 see only the bug report and the code. Only the grader reads the real fix and the hidden tests, and every step has its own scorecard, so a lost bug can be traced to the step that lost it.</p>
          </div>
        </div>
      </div>
    </section>
  )
}

/* ---------- Page ---------- */

export function ArchitecturePage({ d }: { d: RunData }) {
  return (
    <div className="flex flex-col gap-[72px]">
      <Opening d={d} />
      <div className="mx-auto flex w-full max-w-[1024px] flex-col gap-[72px]">
        <AssemblyLine />
        <WhoDoesWhat />
      </div>
      <Proof d={d} />
      <div className="mx-auto flex w-full max-w-[1024px] flex-col gap-[72px]">
        <BasicLoop />
        <Finding />
        <Fixing />
      </div>
      <Closing />
    </div>
  )
}
