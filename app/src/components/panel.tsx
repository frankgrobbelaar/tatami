import type { ComponentProps } from "react";
import { cn } from "@/lib/utils";

/**
 * A panel: what holds a part of a page, in the theme's panel colour, edge and corners, with the
 * theme's shadow, which in Heri is the band along its top. Every panel on every screen is one, so
 * each theme's touch comes with it: a screen never draws a panel's look itself.
 */
export function Panel({ className, ...props }: ComponentProps<"section">) {
  return (
    <section
      {...props}
      className={cn("rounded-panel border border-panel-edge bg-panel shadow-panel", className)}
    />
  );
}
