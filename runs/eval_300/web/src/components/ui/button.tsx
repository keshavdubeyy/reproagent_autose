import * as React from "react"
import { Slot } from "@radix-ui/react-slot"
import { cva, type VariantProps } from "class-variance-authority"

import { cn } from "@/lib/utils"

const buttonVariants = cva(
  "inline-flex items-center justify-center gap-2 whitespace-nowrap font-sans text-[16px] font-[420] leading-none transition-colors duration-300 ease-out-m focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring disabled:pointer-events-none disabled:opacity-50 [&_svg]:pointer-events-none [&_svg]:size-4 [&_svg]:shrink-0 cursor-pointer",
  {
    variants: {
      variant: {
        default: "rounded-[32px] bg-blue text-white hover:bg-blue-hover focus-visible:bg-blue-hover active:bg-blue-active",
        secondary: "rounded-[40px] bg-secondary text-secondary-foreground hover:bg-[rgba(156,180,232,0.278)] active:bg-[rgba(156,180,232,0.361)]",
        pale: "rounded-[40px] bg-[rgba(82,102,235,0.1)] text-[#272637] hover:bg-[rgba(82,102,235,0.161)] active:bg-[rgba(82,102,235,0.22)]",
        glass: "glass rounded-[40px] text-pearl hover:bg-[rgba(175,178,206,0.278)] active:bg-[rgba(175,178,206,0.361)]",
        ghost: "rounded-[40px] hover:bg-accent hover:text-accent-foreground",
        link: "text-primary underline-offset-4 hover:underline",
      },
      size: {
        default: "h-10 px-5",
        sm: "h-8 px-4 text-[14px]",
        icon: "size-10 rounded-full",
      },
    },
    defaultVariants: { variant: "default", size: "default" },
  }
)

export interface ButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement>,
    VariantProps<typeof buttonVariants> {
  asChild?: boolean
}

const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant, size, asChild = false, ...props }, ref) => {
    const Comp = asChild ? Slot : "button"
    return (
      <Comp
        className={cn(buttonVariants({ variant, size, className }))}
        ref={ref}
        {...props}
      />
    )
  }
)
Button.displayName = "Button"

export { Button, buttonVariants }
