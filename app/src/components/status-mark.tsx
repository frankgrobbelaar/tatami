import { cn } from "@/lib/utils";

export type Status = "done" | "working" | "planned" | "problem" | "stopped";

const SHAPES: Record<Status, string> = {
  // A small solid square in the accent, stamped like a name seal on a finished page (Sumi's
  // touch; the canvas draws it so in every theme).
  done: "rounded-2 bg-accent",
  working: "animate-pulse rounded-full bg-accent",
  planned: "rounded-2 border-[1.5px] border-wait border-dotted",
  problem: "hatched rounded-2",
  // Hollow: what stopped short, as a cancelled job.
  stopped: "rounded-2 border-[1.5px] border-wait",
};

/**
 * A status by its shape, so it reads without colour: what's done is stamped (the done mark),
 * what's working pulses, what's planned is dotted, what stopped short is hollow, and a problem is
 * hatched. The words beside it say what it is, so the mark itself is hidden from screen readers.
 */
export function StatusMark({ status, className }: { status: Status; className?: string }) {
  return (
    <span
      aria-hidden="true"
      data-status={status}
      className={cn("inline-block size-2.5 shrink-0", SHAPES[status], className)}
    />
  );
}
