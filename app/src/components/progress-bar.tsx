import { cn } from "@/lib/utils";

/**
 * How far something long has got, out of 100: its fill slides in from the left inside its track,
 * which clips it, gliding to each figure as it comes and never ahead of it (it's told in whole
 * percents, rounded down); with Windows'
 * animation effects off, it jumps. The track and the fill are the theme's (in Igusa they're woven
 * rush). A file's bar is 6 px tall; a job's is 10 (`className="h-2.5"`). `working` marks the
 * fill's leading edge with a sliver that breathes while the work goes on there, as the boards
 * draw a running job's bar.
 */
export function ProgressBar(props: {
  value: number;
  label: string;
  className?: string;
  working?: boolean;
}) {
  const value = Math.min(100, Math.max(0, props.value));
  return (
    <div
      role="progressbar"
      aria-label={props.label}
      aria-valuenow={Math.floor(value)}
      aria-valuemin={0}
      aria-valuemax={100}
      className={cn("bar-track h-1.5 overflow-hidden rounded-full", props.className)}
    >
      <div
        className="bar-fill relative h-full w-full transition-transform duration-800 ease-tatami"
        style={{ transform: `translateX(${value - 100}%)` }}
      >
        {props.working && value < 100 && (
          <span aria-hidden="true" className="absolute inset-y-0 left-full w-1 opacity-55">
            <span className="block size-full animate-pulse bg-accent" />
          </span>
        )}
      </div>
    </div>
  );
}
