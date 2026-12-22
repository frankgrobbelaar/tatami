import type { ComponentProps } from "react";
import { StatusMark } from "@/components/status-mark";
import { cn } from "@/lib/utils";

/**
 * What went wrong, after a problem's hatched mark, the mark beside the first line. The shape says
 * it's a problem in every theme (no theme's accent means danger: Igusa's is green), so the words
 * stay in the text's own colour. Give it role="alert" where it appears after something was asked.
 */
export function Problem({ className, children, ...props }: ComponentProps<"p">) {
  return (
    <p {...props} className={cn("flex items-start gap-2.5", className)}>
      <span className="flex h-[1lh] shrink-0 items-center">
        <StatusMark status="problem" />
      </span>
      <span className="min-w-0">{children}</span>
    </p>
  );
}
