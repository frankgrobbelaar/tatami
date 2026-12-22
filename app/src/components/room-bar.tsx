import { cn } from "@/lib/utils";

/** A layer the width of the bar, slid so its right edge sits `at` along it (a CSS length). */
function edge(at: string) {
  return { transform: `translateX(calc(${at} - 100%))` };
}

const LAYER = "absolute inset-0 transition-transform duration-800 ease-tatami";

/**
 * The room on one drive, as Shrink draws it: what's used and stays, what shrinking gives back (the
 * theme's fill, half strength), and what the job needs while it works, hatched just past what's
 * used (6 px at the least, so a little always shows), or back over what's used from the bar's
 * end when it needs more than is free; the rest is free. Each part is a layer that
 * slides to its edge, so the bar glides as the ticks and choices change, and its round ends keep
 * their shape. The bar is a picture with its words for screen readers (`label`).
 */
export function RoomBar(props: {
  size: number;
  free: number;
  comesBack: number;
  needs: number;
  label: string;
  className?: string;
}) {
  const share = (bytes: number) =>
    props.size > 0 ? Math.min(100, Math.max(0, (bytes / props.size) * 100)) : 0;
  const used = share(props.size - props.free);
  const stays = Math.max(0, used - share(props.comesBack));
  const needs = Math.min(100, used + share(props.needs));
  return (
    <div
      role="img"
      aria-label={props.label}
      className={cn("bar-track relative h-3 overflow-hidden rounded-full", props.className)}
    >
      <span
        aria-hidden="true"
        className={cn(LAYER, "hatched")}
        style={edge(props.needs > 0 ? `max(${needs}%, ${used}% + 6px)` : `${used}%`)}
      />
      {/* What comes back, on a track of its own so the hatching doesn't show through it. */}
      <span aria-hidden="true" className={cn(LAYER, "bar-track")} style={edge(`${used}%`)}>
        <span className="absolute inset-0 bar-fill opacity-50" />
      </span>
      <span aria-hidden="true" className={cn(LAYER, "bg-used")} style={edge(`${stays}%`)} />
      {/* Needing more than is free: the need runs back over what's used, from the bar's end. */}
      {props.needs > props.free && (
        <span
          aria-hidden="true"
          className={cn(LAYER, "hatched")}
          style={{ transform: `translateX(min(100% - 6px, ${100 - share(props.needs)}%))` }}
        />
      )}
    </div>
  );
}

/** The key to a drive's bar: what comes back, and what a job needs (`needs`, its words). */
export function RoomLegend({ needs, comesBack = true }: { needs: string; comesBack?: boolean }) {
  return (
    <span className="flex items-center gap-3.5">
      {comesBack && (
        <span className="flex items-center gap-1.5">
          <span aria-hidden="true" className="h-2 w-3.5 rounded-full bar-fill opacity-50" />
          Comes back
        </span>
      )}
      <span className="flex items-center gap-1.5">
        <span aria-hidden="true" className="hatched h-2 w-3.5 rounded-full" />
        {needs}
      </span>
    </span>
  );
}
