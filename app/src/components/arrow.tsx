import { ArrowRight } from "lucide-react";
import { cn } from "@/lib/utils";

/**
 * The "→" between two things ("2.4 TB → 0.9 TB", "H:\Old tapes → E:\Smaller"), drawn: none of the
 * themes' fonts has it (docs/design.md). It's sized to the words around it, and read as "to".
 */
export function Arrow({ className }: { className?: string }) {
  return (
    <>
      <ArrowRight
        aria-hidden="true"
        strokeWidth={2}
        className={cn("inline-block size-[0.95em] shrink-0 align-[-0.12em]", className)}
      />
      <span className="sr-only"> to </span>
    </>
  );
}
