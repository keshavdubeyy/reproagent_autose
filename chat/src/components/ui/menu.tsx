import * as React from "react"
import { cn } from "cn"
import { DropdownMenu as DM, Popover as PP } from "radix-ui"
import { CheckIcon } from "lucide-react"

/* Small dropdown + popover wrappers on radix-ui, styled for the paper theme. */

const surface = "z-50 min-w-[220px] rounded-lg border bg-popover p-1.5 text-popover-foreground shadow-[0_8px_40px_var(--shadow)] data-[state=open]:animate-in data-[state=open]:fade-in-0 data-[state=open]:zoom-in-95"

export const Menu = DM.Root
export const MenuTrigger = DM.Trigger

export function MenuContent({ className, align = "start", sideOffset = 6, ...props }: React.ComponentProps<typeof DM.Content>) {
  return (
    <DM.Portal>
      <DM.Content align={align} sideOffset={sideOffset} className={cn(surface, className)} {...props} />
    </DM.Portal>
  )
}

export function MenuLabel({ className, ...props }: React.ComponentProps<typeof DM.Label>) {
  return <DM.Label className={cn("px-2.5 pt-1.5 pb-1 text-xs font-medium text-muted-foreground", className)} {...props} />
}

export function MenuItem({ className, ...props }: React.ComponentProps<typeof DM.Item>) {
  return <DM.Item className={cn("flex cursor-pointer items-start gap-2.5 rounded-md px-2.5 py-2 text-[15px] outline-none select-none data-highlighted:bg-action", className)} {...props} />
}

export function MenuCheck({ checked, className, children, ...props }: React.ComponentProps<typeof DM.Item> & { checked?: boolean }) {
  return (
    <MenuItem className={className} {...props}>
      <div className="min-w-0 flex-1">{children}</div>
      <CheckIcon className={cn("mt-0.5 size-4 shrink-0 text-peach", !checked && "invisible")} />
    </MenuItem>
  )
}

export function MenuSeparator({ className, ...props }: React.ComponentProps<typeof DM.Separator>) {
  return <DM.Separator className={cn("my-1 h-px bg-border", className)} {...props} />
}

export const Popover = PP.Root
export const PopoverTrigger = PP.Trigger

export function PopoverContent({ className, align = "start", sideOffset = 6, ...props }: React.ComponentProps<typeof PP.Content>) {
  return (
    <PP.Portal>
      <PP.Content align={align} sideOffset={sideOffset} className={cn(surface, className)} {...props} />
    </PP.Portal>
  )
}
