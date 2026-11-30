import type { ReactNode } from "react"
import { cn } from "@/lib/utils"
import { Badge } from "@/components/ui/badge"
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible"
import { CodeBlock, CodeBlockContent, CodeBlockHeader, CodeBlockLine, CodeBlockTitle } from "@/components/ui/code-block"
import { parseDiff, type Tone } from "@/lib/demo"

/* Tone colours shared by badges, ticks and timeline dots */
export const toneSoft: Record<string, string> = {
  ok: "bg-ok-soft text-ok",
  bad: "bg-bad-soft text-bad",
  warn: "bg-warn-soft text-warn",
  run: "bg-peach-soft text-ink-strong",
  skip: "bg-canvas text-muted-foreground border border-border",
  info: "bg-paper text-muted-foreground",
  "": "bg-canvas text-muted-foreground",
}
export const toneText: Record<string, string> = { ok: "text-ok", bad: "text-bad", warn: "text-warn", "": "text-ink-strong" }

export function ToneBadge({ tone, children, className }: { tone: Tone | "run"; children: ReactNode; className?: string }) {
  return <Badge className={cn("h-auto rounded-full px-2.5 py-0.5 text-xs leading-snug font-medium", toneSoft[tone] ?? toneSoft[""], className)}>{children}</Badge>
}

/* A folded section with the page's "+ / −" marker (was <details>). Uncontrolled, so a re-render never closes it. */
export function Fold({ label, children, defaultOpen, className }: { label: ReactNode; children: ReactNode; defaultOpen?: boolean; className?: string }) {
  return (
    <Collapsible defaultOpen={defaultOpen} className={className}>
      <CollapsibleTrigger className="group/fold inline-flex cursor-pointer items-center gap-1.5 rounded-sm text-[13px] font-medium tracking-[0.02em] text-muted-foreground outline-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring">
        <span className="inline-block w-3.5 text-center group-aria-expanded/fold:hidden" aria-hidden>
          +
        </span>
        <span className="hidden w-3.5 text-center group-aria-expanded/fold:inline-block" aria-hidden>
          −
        </span>
        {label}
      </CollapsibleTrigger>
      <CollapsibleContent>{children}</CollapsibleContent>
    </Collapsible>
  )
}

/* A readable per-file diff: file name on top, added lines green, removed lines red. */
export function DiffView({ diff }: { diff: unknown }) {
  return (
    <div className="grid gap-2">
      {parseDiff(diff).map((f, k) => (
        <CodeBlock key={k} className="gap-0 rounded-sm border-0 bg-code dark:bg-code">
          <CodeBlockHeader className="bg-action px-3.5 py-2">
            <CodeBlockTitle className="font-mono text-[13px] text-ink-strong">{f.name || "Change"}</CodeBlockTitle>
          </CodeBlockHeader>
          <CodeBlockContent className="max-h-[420px] px-0 py-2 text-[13px] leading-[1.6]">
            {f.lines.map((l, i) => {
              const c = l.startsWith("@@") ? "text-muted-foreground" : l.startsWith("+") ? "bg-ok-soft text-ok" : l.startsWith("-") ? "bg-bad-soft text-bad" : "text-ink-strong"
              return (
                <CodeBlockLine key={i} className={cn("mx-0 px-3.5", c)}>
                  {l || " "}
                </CodeBlockLine>
              )
            })}
          </CodeBlockContent>
        </CodeBlock>
      ))}
    </div>
  )
}

/* Monospace technical line (raw log line, categories, JSON) */
export function TechLine({ children, className }: { children: ReactNode; className?: string }) {
  return <div className={cn("mt-2 font-mono text-xs leading-normal wrap-anywhere whitespace-pre-wrap text-muted-foreground", className)}>{children}</div>
}
