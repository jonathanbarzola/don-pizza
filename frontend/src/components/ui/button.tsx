import type { ComponentProps } from "react"
import { cva, type VariantProps } from "class-variance-authority"
import { cn } from "@/lib/utils"

const buttonVariants = cva(
  "inline-flex shrink-0 items-center justify-center gap-2 rounded-xl px-4 py-2 text-sm font-semibold transition-colors disabled:pointer-events-none disabled:opacity-50 focus-visible:ring-2 focus-visible:ring-amber-500",
  { variants: { variant: {
    default: "bg-[#174c35] text-white hover:bg-[#103823]",
    outline: "border border-[#d5ded6] bg-white text-[#174c35] hover:bg-emerald-50",
    destructive: "bg-red-50 text-[#a52d20] hover:bg-red-100",
  } }, defaultVariants: {variant:"default"} }
)

export function Button({className, variant, ...props}: ComponentProps<"button"> & VariantProps<typeof buttonVariants>) {
  return <button data-slot="button" className={cn(buttonVariants({variant,className}))} {...props}/>
}
