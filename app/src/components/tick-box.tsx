import { Check, Minus } from "lucide-react";
import { cn } from "@/lib/utils";

/**
 * A tick box as it's drawn (16 px, its corners 5): ticked in the accent with a tick, part ticked
 * with a dash (a folder with some of its videos), or empty inside a quiet edge. Only the drawing:
 * the button it sits in is the checkbox, and says so.
 */
export function TickBox({
  tick,
  className,
}: {
  tick: "all" | "some" | "none";
  className?: string;
}) {
  return (
    <span
      aria-hidden="true"
      className={cn(
        "inline-flex size-4 shrink-0 items-center justify-center rounded-5",
        tick === "none" ? "border-[1.5px] border-wait" : "bg-accent text-on-accent",
        className,
      )}
    >
      {tick === "all" && <Check size={12} strokeWidth={3.2} />}
      {tick === "some" && <Minus size={12} strokeWidth={3.2} />}
    </span>
  );
}
