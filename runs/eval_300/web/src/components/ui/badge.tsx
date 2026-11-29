import * as React from "react"
import { cva, type VariantProps } from "class-variance-authority"

import { cn } from "@/lib/utils"

const badgeVariants = cva(
  "inline-flex items-center gap-1.5 whitespace-nowrap rounded-full border px-2.5 py-1 text-[13px] font-[420] leading-none",
  {
    variants: {
      variant: {
        default: "border-transparent bg-blue text-white",
        outline: "border-border text-muted-foreground",
        ok: "border-transparent bg-ok-bg text-ok",
        bad: "border-transparent bg-bad-bg text-bad",
        cur: "border-transparent bg-[rgba(82,102,235,0.12)] text-blue",
        warn: "border-transparent bg-warn-bg text-warn",
        quiet: "border-transparent bg-paper text-subdued",
      },
    },
    defaultVariants: { variant: "default" },
  }
)

export interface BadgeProps
  extends React.HTMLAttributes<HTMLSpanElement>,
    VariantProps<typeof badgeVariants> {}

function Badge({ className, variant, ...props }: BadgeProps) {
  return (
    <span className={cn(badgeVariants({ variant }), className)} {...props} />
  )
}

export { Badge, badgeVariants }
