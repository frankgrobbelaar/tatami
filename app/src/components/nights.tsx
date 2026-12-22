import { Panel } from "@/components/panel";
import type { Block, Night } from "@/lib/engine";
import { cn } from "@/lib/utils";

/** Minutes after midnight of a time on the clock ("23:00"). */
function minutesOf(time: string): number {
  const [hours = "0", minutes = "0"] = time.split(":");
  return (Number(hours) * 60 + Number(minutes)) % 1440;
}

/** How long a night is, in minutes: from its start to its end, past midnight. */
export function nightLength(start: string, end: string): number {
  const length = (minutesOf(end) - minutesOf(start) + 1440) % 1440;
  return length === 0 ? 1440 : length;
}

/**
 * The hours along the top of a night: its start, each whole hour, and its end, where each sits
 * along it (0 to 100). An hour too near either end to read beside it is left out.
 */
export function hoursOf(start: string, end: string): { label: string; at: number }[] {
  const length = nightLength(start, end);
  const first = minutesOf(start);
  const hours: { label: string; at: number }[] = [{ label: start, at: 0 }];
  for (let after = 60 - (first % 60); after < length; after += 60) {
    if (after < 20 || length - after < 20) continue;
    const hour = Math.floor(((first + after) % 1440) / 60);
    hours.push({ label: `${String(hour).padStart(2, "0")}:00`, at: (after / length) * 100 });
  }
  hours.push({ label: end, at: 100 });
  return hours;
}

/** A block's place along its night, 0 to 100 each, cut at the night's end. */
function placeOf(block: Block, seconds: number) {
  const start = Math.min(block.start, seconds);
  const length = Math.max(0, Math.min(block.length, seconds - start));
  return { left: (start / seconds) * 100, width: (length / seconds) * 100 };
}

/** What a night's row says to a screen reader: how many of its videos are done, now and planned. */
function told(night: Night): string {
  const count = (kind: Block["kind"]) => night.blocks.filter((block) => block.kind === kind).length;
  const parts = [
    count("done") && `${count("done")} done`,
    count("now") && "one being shrunk",
    count("planned") && `${count("planned")} planned`,
  ].filter(Boolean);
  return `${night.label}: ${parts.length ? parts.join(", ") : "nothing"}. ${night.note}`;
}

/** Where a thin line stands on the strip, gliding there: `at` 0 to 100. */
function Line({ at, className }: { at: number; className: string }) {
  return (
    <span
      aria-hidden="true"
      className="pointer-events-none absolute inset-x-0 -inset-y-1.25 transition-transform duration-800 ease-tatami"
      style={{ transform: `translateX(${at}%)` }}
    >
      <span className={cn("absolute inset-y-0 left-0 w-0.5 rounded-2", className)} />
    </span>
  );
}

/** One video along a night: done in the theme's fill, now in the accent filling as it goes (and
 * breathing while the work goes on), planned an outline. */
function BlockShape(props: { block: Block; seconds: number; working: boolean }) {
  const { block, seconds } = props;
  const place = placeOf(block, seconds);
  if (place.width <= 0) return null;
  const style = { left: `${place.left}%`, width: `max(1px, calc(${place.width}% - 2px))` };
  if (block.kind === "done") {
    return <span className="absolute inset-y-0 rounded-2 bar-fill" style={style} />;
  }
  if (block.kind === "planned") {
    return (
      <span className="absolute inset-y-0 rounded-2 inset-ring inset-ring-wait" style={style} />
    );
  }
  const done = Math.min(1, Math.max(0, block.done ?? 0));
  return (
    <span
      className={cn(
        "absolute inset-y-0 overflow-hidden rounded-2 bg-accent-soft inset-ring-[1.5px] inset-ring-accent",
        props.working && "animate-pulse",
      )}
      style={style}
    >
      <span
        className="absolute inset-0 bg-accent transition-transform duration-800 ease-tatami"
        style={{ transform: `translateX(${done * 100 - 100}%)` }}
      />
    </span>
  );
}

/**
 * A tonight job's nights, as Jobs draws them: a row for each night, past and planned, along the
 * night's hours (Settings' own), each video a block as long as it takes. The night it's working in
 * has a line where it is now, and the last night a line in the accent where the job ends. The
 * video being worked on fills and the lines glide as the job goes on, never ahead of what the
 * engine reports; its block breathes while the work goes on (`working`: not while it's paused or
 * held up).
 */
export function Nights(props: {
  nights: Night[];
  nightStart: string;
  nightEnd: string;
  working?: boolean;
}) {
  const seconds = nightLength(props.nightStart, props.nightEnd) * 60;
  const hours = hoursOf(props.nightStart, props.nightEnd);
  const last = props.nights.length - 1;
  return (
    <Panel aria-labelledby="nights-heading" className="flex flex-col gap-2 px-5.5 pt-3.5 pb-4">
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
        <div className="flex items-center gap-4.5">
          <h2 id="nights-heading" className="font-semibold text-15">
            Nights
          </h2>
          <div className="flex items-center gap-3.5 text-12.5 text-muted">
            <span className="flex items-center gap-1.5">
              <span aria-hidden="true" className="h-2.5 w-3 rounded-2 bar-fill" />
              Done
            </span>
            <span className="flex items-center gap-1.5">
              <span
                aria-hidden="true"
                className="relative h-2.5 w-3 animate-pulse overflow-hidden rounded-2 bg-accent-soft inset-ring-[1.5px] inset-ring-accent"
              >
                <span className="absolute inset-y-0 left-0 w-1/2 bg-accent" />
              </span>
              Now
            </span>
            <span className="flex items-center gap-1.5">
              <span aria-hidden="true" className="h-2.5 w-3 rounded-2 inset-ring inset-ring-wait" />
              Planned
            </span>
          </div>
        </div>
        <span className="text-12.5 text-faint">Each block is one video, as long as it takes</span>
      </div>

      <div aria-hidden="true" className="flex items-center gap-3">
        <span className="w-21 shrink-0" />
        <div className="relative h-4 flex-1 font-mono text-11.5 text-faint">
          {hours.map((hour, at) => (
            <span
              key={hour.label}
              className="absolute top-0 whitespace-nowrap"
              style={{
                left: `${hour.at}%`,
                transform:
                  at === 0
                    ? undefined
                    : at === hours.length - 1
                      ? "translateX(-100%)"
                      : "translateX(-50%)",
              }}
            >
              {hour.label}
            </span>
          ))}
        </div>
        <span className="w-29 shrink-0" />
      </div>

      <ol className="flex flex-col">
        {props.nights.map((night, at) => {
          const now = night.blocks.find((block) => block.kind === "now");
          const end = night.blocks.at(-1);
          return (
            <li key={night.date} className="flex h-8.5 items-center gap-3">
              <span
                className={cn(
                  "w-21 shrink-0 text-13",
                  night.now ? "font-bold text-fg" : "font-medium text-muted",
                )}
              >
                {night.label}
              </span>
              <div
                role="img"
                aria-label={told(night)}
                className="relative h-6 flex-1 rounded-4 bg-well"
              >
                {night.blocks.map((block, place) => (
                  <BlockShape
                    // Blocks come in time order and keep their places as the job goes on.
                    // biome-ignore lint/suspicious/noArrayIndexKey: a night's blocks have no names
                    key={place}
                    block={block}
                    seconds={seconds}
                    working={props.working ?? true}
                  />
                ))}
                {night.now && now && (
                  <Line
                    at={Math.min(100, ((now.start + now.length * (now.done ?? 0)) / seconds) * 100)}
                    className="bg-fg"
                  />
                )}
                {at === last && end && end.kind !== "done" && (
                  <Line
                    at={Math.min(100, ((end.start + end.length) / seconds) * 100)}
                    className="bg-accent"
                  />
                )}
              </div>
              <span className="w-29 shrink-0 text-12.5 text-muted">{night.note}</span>
            </li>
          );
        })}
      </ol>
    </Panel>
  );
}
