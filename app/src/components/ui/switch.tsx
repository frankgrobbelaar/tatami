import { Switch as Primitive } from "radix-ui";
import type { ComponentProps } from "react";
import { cn } from "@/lib/utils";

/**
 * An on/off switch, built on Radix's Switch so it works with the keyboard and screen readers. A
 * 40 by 22 pill: off, a well with a quiet thumb; on, the accent with the thumb grown and slid
 * across. Only opacity and transform move: the accent fades in over the well, and the thumb's
 * own colour over its quiet one.
 */
export function Switch({ className, ...props }: ComponentProps<typeof Primitive.Root>) {
  return (
    <Primitive.Root
      className={cn(
        "relative inline-flex h-5.5 w-10 shrink-0 cursor-pointer rounded-full bg-well shadow-[inset_0_0_0_1px_var(--color-field-edge)] before:absolute before:inset-0 before:rounded-full before:bg-accent before:opacity-0 before:transition-opacity before:duration-200 data-[state=checked]:before:opacity-100 disabled:cursor-not-allowed disabled:opacity-50",
        className,
      )}
      {...props}
    >
      <Primitive.Thumb className="absolute top-0.5 left-0.5 size-4.5 scale-[calc(16/18)] rounded-full bg-wait transition-transform duration-200 after:absolute after:inset-0 after:rounded-full after:bg-on-accent after:opacity-0 after:transition-opacity after:duration-200 data-[state=checked]:translate-x-4.5 data-[state=checked]:scale-100 data-[state=checked]:after:opacity-100" />
    </Primitive.Root>
  );
}
