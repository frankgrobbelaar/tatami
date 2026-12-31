import { GripVertical, Play } from "lucide-react";
import {
  type DragEvent,
  Fragment,
  type KeyboardEvent,
  type MouseEvent,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
} from "react";
import { Arrow } from "@/components/arrow";
import { Panel } from "@/components/panel";
import { Problem } from "@/components/problem";
import { StatusMark } from "@/components/status-mark";
import { Tag } from "@/components/tag";
import { Button } from "@/components/ui/button";
import { MenuItem, MenuSeparator, RowMenu } from "@/components/ui/menu";
import { type JobSummary, type Jobs, useJobAction, useNightHours } from "@/lib/engine";
import { about, bytes, dayAt, dayHeading, finishAbout, nightAfter } from "@/lib/figures";
import { cn } from "@/lib/utils";
import { JobTitle, videos } from "./words";

/** Opens a job's card, from what was clicked (the focus goes back there). */
export type OpenJob = (id: number, from: HTMLElement) => void;

const ROW =
  "press flex w-full cursor-pointer gap-2.5 rounded-field px-2 py-1.5 text-left outline-offset-[-2px] focus-visible:z-2";
const GLIDE = { duration: 200, easing: "cubic-bezier(.2,.8,.2,1)" };
const QUIET =
  "opacity-55 transition-opacity duration-120 ease-tatami group-focus-within:opacity-100 group-hover:opacity-100 motion-reduce:transition-none";

/**
 * Next and Done in one panel across the page (the owner, 2026-12-25): what waits, in the order it
 * runs, and under a rule what's done. A job waiting moves by its handle (dragged, or the arrow
 * keys) or its menu, and Run now puts it in place of the job now.
 */
export function QueuePanel(props: {
  jobs: Jobs;
  open: OpenJob;
  onRunNow: (job: JobSummary) => void;
  onCancel: (job: JobSummary) => void;
}) {
  return (
    <Panel className="flex animate-fade-up flex-col px-3 pt-3.5 pb-3">
      <NextList {...props} />
      <div aria-hidden="true" className="mx-2 mt-3 mb-2.5 h-px shrink-0 bg-rule" />
      <DoneList jobs={props.jobs} open={props.open} />
    </Panel>
  );
}

/** The jobs waiting, as they're shown: the owner's new order till the engine has it. */
function useOrder(next: JobSummary[]) {
  const act = useJobAction();
  const [draft, setDraft] = useState<number[] | null>(null);
  const kept = next.map((job) => job.id);
  // The draft stands only while a move is on its way: once it has settled (the engine asked
  // again too), the engine's order is the order, whatever was asked for. The line may have
  // changed as the move was sent, and a draft that never matched would overrule it for good.
  const settled = !act.isPending;
  useEffect(() => {
    if (settled) setDraft(null);
  }, [settled]);
  const order = (draft ?? kept).filter((id) => kept.includes(id));
  for (const id of kept) if (!order.includes(id)) order.push(id);
  function move(id: number, to: number) {
    const rest = order.filter((each) => each !== id);
    const place = Math.max(0, Math.min(to, rest.length));
    if (order.indexOf(id) === place) return;
    rest.splice(place, 0, id);
    setDraft(rest);
    act.mutate(
      { path: `/jobs/${id}/move`, body: { to: place } },
      { onError: () => setDraft((now) => (now === rest ? null : now)) },
    );
  }
  const byId = new Map(next.map((job) => [job.id, job]));
  return {
    jobs: order.flatMap((id) => byId.get(id) ?? []),
    move,
    problem: act.error?.message ?? null,
  };
}

/** Rows that glide to their new places when the order changes, from where they were (only
 * transform moves, and nothing at all when Windows' animation effects are off). */
function useGlide(order: number[]) {
  const rows = useRef(new Map<number, HTMLElement>());
  const tops = useRef(new Map<number, number>());
  const last = useRef("");
  const key = order.join();
  useLayoutEffect(() => {
    const reorder = last.current !== "" && last.current !== key;
    last.current = key;
    const still = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
    const found = new Map<number, number>();
    for (const [id, row] of rows.current) {
      const top = row.offsetTop;
      found.set(id, top);
      const before = tops.current.get(id);
      if (reorder && !still && before !== undefined && before !== top && row.animate) {
        row.animate(
          [{ transform: `translateY(${before - top}px)` }, { transform: "translateY(0)" }],
          GLIDE,
        );
      }
    }
    tops.current = found;
  }, [key]);
  return (id: number) => (row: HTMLElement | null) => {
    if (row) rows.current.set(id, row);
    else rows.current.delete(id);
  };
}

/** What waits, in the order it runs: when each will be done, how much there is, and its handle,
 * Run now and menu. */
function NextList(props: {
  jobs: Jobs;
  open: OpenJob;
  onRunNow: (job: JobSummary) => void;
  onCancel: (job: JobSummary) => void;
}) {
  const hours = useNightHours();
  const now = new Date();
  const { jobs, move, problem } = useOrder(props.jobs.next);
  const glide = useGlide(jobs.map((job) => job.id));
  const handles = useRef(new Map<number, HTMLButtonElement>());
  const [dragging, setDragging] = useState<number | null>(null);
  const [over, setOver] = useState<number | null>(null);
  const [focusing, setFocusing] = useState<number | null>(null);
  useEffect(() => {
    if (focusing === null) return;
    handles.current.get(focusing)?.focus();
    setFocusing(null);
  }, [focusing]);
  const running = props.jobs.now !== null;
  const from = dragging === null ? -1 : jobs.findIndex((job) => job.id === dragging);

  /** When a job waiting starts: as what's ahead of it ends, said as near as that finish is
   * (the same figure as the row above shows); or, for one that runs nights only behind a job
   * done by day, as the night starts. */
  function starts(job: JobSummary, at: number): string {
    const ahead = at > 0 ? jobs[at - 1] : props.jobs.now;
    if (!ahead) {
      return job.when === "tonight"
        ? `starts tonight at ${hours.nightStart}`
        : "starts in a moment";
    }
    const night =
      job.when === "tonight" && ahead.finish
        ? nightAfter(new Date(ahead.finish), hours.nightStart, hours.nightEnd)
        : null;
    if (night) return `starts ${dayAt(night.toISOString(), now, "short")}`;
    if (at === 0) return "starts as this one ends";
    return ahead.finish
      ? `starts ${finishAbout(ahead.finish, ahead.giveOrTake, now, "short")}`
      : "starts as the one before ends";
  }

  function keyed(event: KeyboardEvent<HTMLButtonElement>, job: JobSummary, at: number) {
    const to = event.key === "ArrowUp" ? at - 1 : event.key === "ArrowDown" ? at + 1 : null;
    if (to === null || to < 0 || to >= jobs.length) return;
    event.preventDefault();
    move(job.id, to);
    setFocusing(job.id);
  }

  function dropped(event: DragEvent<HTMLLIElement>, at: number) {
    event.preventDefault();
    if (dragging !== null) move(dragging, at);
    setDragging(null);
    setOver(null);
  }

  const hint = !running
    ? "Run now starts a job at once."
    : jobs.length > 1
      ? "Drag a job by its handle to change the order. Run now swaps it with the job running."
      : "Run now swaps it with the job running.";
  return (
    <section aria-labelledby="next-heading" className="flex flex-col">
      <div className="flex items-baseline justify-between gap-4 px-2">
        <h2 className="font-semibold text-15">
          <span id="next-heading">Next</span>
          {jobs.length > 0 && (
            <span className="font-medium text-muted">
              {" "}
              · {jobs.length} {jobs.length === 1 ? "job" : "jobs"}
            </span>
          )}
        </h2>
        {jobs.length > 0 && <p className="text-right text-12.5 text-faint">{hint}</p>}
      </div>
      {jobs.length === 0 ? (
        <p className="px-2 pt-2 text-13 text-muted">
          Nothing waiting. A job started on Shrink waits here for its turn.
        </p>
      ) : (
        <ol className="mt-1.5 flex flex-col gap-0.5">
          {jobs.map((job, at) => {
            const target = over === job.id && dragging !== null && dragging !== job.id;
            return (
              <li
                key={job.id}
                ref={glide(job.id)}
                onDragOver={(event) => {
                  if (dragging === null) return;
                  event.preventDefault();
                  if (over !== job.id) setOver(job.id);
                }}
                onDrop={(event) => dropped(event, at)}
                className={cn(
                  "group relative flex items-center gap-2.5 rounded-card py-2 pr-2 pl-1 transition-[background-color,opacity] duration-120 ease-tatami focus-within:bg-raised hover:bg-raised motion-reduce:transition-none",
                  dragging === job.id && "opacity-45",
                )}
              >
                {target && (
                  <span
                    aria-hidden="true"
                    className={cn(
                      "absolute inset-x-1.5 h-0.5 rounded-full bg-accent",
                      from > at ? "-top-0.5" : "-bottom-0.5",
                    )}
                  />
                )}
                <button
                  type="button"
                  draggable
                  ref={(button) => {
                    if (button) handles.current.set(job.id, button);
                    else handles.current.delete(job.id);
                  }}
                  aria-label={`Move ${job.title}, number ${at + 1} of ${jobs.length}`}
                  title="Drag it to move it, or press the up and down arrows"
                  onKeyDown={(event) => keyed(event, job, at)}
                  onDragStart={(event) => {
                    event.dataTransfer.effectAllowed = "move";
                    event.dataTransfer.setData("text/plain", String(job.id));
                    const row = event.currentTarget.closest("li");
                    if (row) event.dataTransfer.setDragImage?.(row, 24, 24);
                    setDragging(job.id);
                  }}
                  onDragEnd={() => {
                    setDragging(null);
                    setOver(null);
                  }}
                  className="grid h-9 w-6.5 shrink-0 cursor-grab place-items-center rounded-field text-faint group-hover:text-soft active:cursor-grabbing"
                >
                  <GripVertical size={16} aria-hidden="true" />
                </button>
                <span className="w-3.5 shrink-0 text-center font-mono text-12.5 text-faint">
                  {at + 1}
                </span>
                <WaitingMark job={job} />
                <span className="flex min-w-0 flex-1 flex-col gap-px">
                  <button
                    type="button"
                    className="relative min-w-0 cursor-pointer truncate rounded-field text-left font-semibold outline-offset-[-2px]"
                    onClick={(event: MouseEvent<HTMLButtonElement>) =>
                      props.open(job.id, event.currentTarget)
                    }
                  >
                    <JobTitle job={job} short />
                  </button>
                  <span className="truncate text-13 text-muted">
                    <WaitingWords job={job} />
                    {starts(job, at)}
                  </span>
                </span>
                {job.finish && (
                  <span className="shrink-0 text-13 text-soft">
                    done{" "}
                    <span className="font-mono">
                      {finishAbout(job.finish, job.giveOrTake, now, "short")}
                    </span>
                  </span>
                )}
                <Button size="sm" className={QUIET} onClick={() => props.onRunNow(job)}>
                  <Play size={11} fill="currentColor" strokeWidth={0} aria-hidden="true" />
                  Run now
                </Button>
                <RowMenu label={`More for ${job.title}`} className={QUIET}>
                  <MenuItem onSelect={() => props.onRunNow(job)}>
                    {running ? "Run now, in place of the job running" : "Run now"}
                  </MenuItem>
                  {at > 0 && <MenuItem onSelect={() => move(job.id, 0)}>Move to the top</MenuItem>}
                  {at > 0 && <MenuItem onSelect={() => move(job.id, at - 1)}>Move up</MenuItem>}
                  {at < jobs.length - 1 && (
                    <MenuItem onSelect={() => move(job.id, at + 1)}>Move down</MenuItem>
                  )}
                  <MenuSeparator />
                  <MenuItem onSelect={() => props.onCancel(job)}>Cancel this job…</MenuItem>
                </RowMenu>
              </li>
            );
          })}
        </ol>
      )}
      {problem && (
        <Problem role="alert" className="px-2 pt-2 text-13">
          {problem}
        </Problem>
      )}
    </section>
  );
}

/** A job waiting's mark: dotted while none of it is done, its share done filled in once it
 * has begun (carrying on where it stopped), and two bars while it's paused. */
function WaitingMark({ job }: { job: JobSummary }) {
  if (job.state === "paused") {
    return (
      <svg
        width="12"
        height="12"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="3.2"
        strokeLinecap="round"
        aria-hidden="true"
        className="shrink-0 text-accent-fg"
      >
        <path d="M8 5v14M16 5v14" />
      </svg>
    );
  }
  if (job.startedAt === null || job.videos === 0) return <StatusMark status="planned" />;
  const share = Math.max(job.done / job.videos, 0.15);
  return (
    <span
      aria-hidden="true"
      data-status="begun"
      className="relative inline-block size-2.5 shrink-0 overflow-hidden rounded-2 border-[1.5px] border-wait border-dotted"
    >
      <span
        className="absolute inset-x-0 bottom-0 bg-accent"
        style={{ height: `${share * 100}%` }}
      />
    </span>
  );
}

/** What a job waiting comes to, up to when it starts: how many videos and how long, or, once
 * begun, how far it got and what's left (one video, when it was asked to end after it before
 * another was run in its place); and whether it runs nights only. While Tatami is still reading
 * some of its videos it says how many, in place of a time it doesn't know yet; and a job whose
 * videos all left it (moved, deleted, or shrunk already) says there's nothing left. */
function WaitingWords({ job }: { job: JobSummary }) {
  const mode = job.when === "tonight" ? "nights only" : "straight through";
  const reading = job.reading > 0 && (
    <>
      reading <span className="font-mono">{job.reading}</span> of them
    </>
  );
  if (job.videos === 0) return <>Nothing left to shrink · {mode} · </>;
  if (job.startedAt === null) {
    return (
      <>
        <span className="font-mono">{job.videos}</span> {job.videos === 1 ? "video" : "videos"} ·{" "}
        {reading || (
          <>
            about <span className="font-mono">{about(job.work)}</span> of work
          </>
        )}{" "}
        · {mode} ·{" "}
      </>
    );
  }
  return (
    <>
      {job.state === "paused" && "Paused · "}
      <span className="font-mono">{job.done}</span> of{" "}
      <span className="font-mono">{job.videos}</span> done ·{" "}
      {job.endsAfter !== null && "ends after one more video · "}
      {reading || (
        <>
          about <span className="font-mono">{about(job.workLeft)}</span> left
        </>
      )}{" "}
      · {mode} ·{" "}
    </>
  );
}

/** What a finished job's tag says: what failed, that it was cancelled (or ended early, after the
 * video it was on, as asked), or what it left alone; or that nothing was left for it (every
 * video it took in had gone, or was shrunk already). */
function endWords(job: JobSummary): string {
  if (job.failed > 0) return `${job.failed} didn't shrink`;
  if (job.state === "cancelled") {
    return `${job.endedEarly ? "ended early" : "cancelled"} · ${job.done} of ${job.videos} done`;
  }
  if (job.videos === 0) return "nothing left to shrink";
  return job.leftAlone > 0 ? `${job.leftAlone} left alone` : "none left alone";
}

/** What a finished job came to: its size before and after, or, cancelled before any video was
 * done, that nothing was shrunk. */
function Sizes({ job }: { job: JobSummary }) {
  if (job.videos === 0) return null;
  if (job.state === "cancelled" && job.done === 0) {
    return <>{bytes(job.bytesBefore)}, none shrunk</>;
  }
  return (
    <>
      {bytes(job.bytesBefore)}
      {job.bytesAfter !== null && (
        <>
          {" "}
          <Arrow /> {bytes(job.bytesAfter)}
        </>
      )}
    </>
  );
}

/** What's done, by day, newest first: what each job came to. It scrolls in its place when long. */
function DoneList(props: { jobs: Jobs; open: OpenJob }) {
  const now = new Date();
  return (
    <section aria-labelledby="done-heading" className="flex min-h-0 flex-col">
      <h2 id="done-heading" className="px-2 font-semibold text-15">
        Done
      </h2>
      {props.jobs.done.length === 0 ? (
        <p className="px-2 pt-2 text-13 text-muted">
          Nothing done yet. Each job shows here once it ends, with what it saved.
        </p>
      ) : (
        <ul className="mt-1 flex max-h-72 flex-col overflow-y-auto py-0.5">
          {props.jobs.done.map((day) => (
            <Fragment key={day.day}>
              {day.jobs.map((job, at) => (
                <li key={job.id}>
                  <button
                    type="button"
                    className={cn(ROW, "items-center")}
                    onClick={(event: MouseEvent<HTMLButtonElement>) =>
                      props.open(job.id, event.currentTarget)
                    }
                  >
                    <StatusMark
                      status={
                        job.failed > 0 ? "problem" : job.state === "cancelled" ? "stopped" : "done"
                      }
                    />
                    <span className="w-20 shrink-0 text-13 text-muted">
                      {at === 0 ? dayHeading(day.day, now) : ""}
                    </span>
                    <JobTitle job={job} short className="flex-1 truncate text-13.5" />
                    <span className="w-24 shrink-0 text-right text-13 text-muted">
                      {videos(job.videos)}
                    </span>
                    <span className="w-44 shrink-0 whitespace-nowrap text-right font-mono text-13">
                      <Sizes job={job} />
                    </span>
                    <span className="flex w-48 shrink-0 justify-end">
                      <Tag className="text-muted">{endWords(job)}</Tag>
                    </span>
                  </button>
                </li>
              ))}
            </Fragment>
          ))}
        </ul>
      )}
    </section>
  );
}
