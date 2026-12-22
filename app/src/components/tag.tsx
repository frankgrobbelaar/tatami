import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

/**
 * A few words in a dashed pill, beside what they're about: why a video is left alone ("Already
 * small: it's HEVC"), how many a job left alone ("2 left alone"), a drive that isn't there. Dashed
 * like everything quiet that waits or stands aside; its words take the colour around them.
 */
export function Tag({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <span
      className={cn(
        "inline-flex shrink-0 items-center whitespace-nowrap rounded-full border border-wait border-dashed px-2 py-px text-12",
        className,
      )}
    >
      {children}
    </span>
  );
}
