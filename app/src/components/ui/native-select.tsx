import { ChevronDown } from "lucide-react";
import type { ComponentProps } from "react";
import { cn } from "@/lib/utils";

// Adapted from shadcn/ui's native select (MIT, see LICENSE-shadcn.txt), restyled to Tatami: one
// choice from a list, a pill in the field colour with its chevron, as the boards draw "10%" and
// "Looks the same". It's Windows' own select, so the keyboard, the list it opens and screen
// readers all work as they do everywhere. The pill's look is on its holder, so a hover's wash
// (press) shows under the words: `className` is the holder's (its type, say), the rest is the
// select's, its options among them.
export function NativeSelect({ className, ...props }: ComponentProps<"select">) {
  return (
    <span
      data-slot="native-select"
      className={cn(
        "press relative inline-flex shrink-0 rounded-full border border-field-edge bg-field text-fg has-disabled:opacity-50",
        className,
      )}
    >
      <select
        className="h-8 cursor-pointer appearance-none rounded-full bg-transparent pr-8.5 pl-3.5 disabled:cursor-not-allowed"
        {...props}
      />
      <ChevronDown
        size={14}
        strokeWidth={2}
        aria-hidden="true"
        className="pointer-events-none absolute top-1/2 right-3 -translate-y-1/2 text-muted"
      />
    </span>
  );
}
