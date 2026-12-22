import type { ComponentProps } from "react";
import { cn } from "@/lib/utils";

// Adapted from shadcn/ui's input (MIT, see LICENSE-shadcn.txt), restyled to Tatami: a field in
// the theme's field colour and corners, as the boards draw one.
export function Input({ className, type = "text", ...props }: ComponentProps<"input">) {
  return (
    <input
      type={type}
      data-slot="input"
      className={cn(
        "h-8.5 w-full min-w-0 rounded-field border border-field-edge bg-field px-3 text-14 text-fg placeholder:text-faint disabled:opacity-50",
        className,
      )}
      {...props}
    />
  );
}
