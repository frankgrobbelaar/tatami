import { Fragment, type MouseEvent } from "react";
import { Arrow } from "@/components/arrow";
import { Panel } from "@/components/panel";
import { StatusMark } from "@/components/status-mark";
import { Tag } from "@/components/tag";
import { type JobSummary, type Jobs, useNightHours } from "@/lib/engine";
import { about, bytes, dayHeading, finishAbout } from "@/lib/figures";
import { cn } from "@/lib/utils";
import { JobTitle, videos } from "./words";

/** Opens a job's card, from the row that was clicked (the focus goes back there). */
export type OpenJob = (id: number, from: HTMLElement) => void;

const ROW =
  "press flex w-full cursor-pointer gap-2.5 rounded-field px-2 py-1.5 text-left outline-offset-[-2px] focus-visible:z-2";

/** What waits, in the order it'll run: when each will be done and how much there is. */
export function NextPanel(props: { jobs: Jobs; open: OpenJob; className?: string }) {
  const hours = useNightHours();
  const now = new Date();
  const starts = (job: JobSummary, at: number) => {
    if (at > 0) return "starts as the one before ends";
    if (props.jobs.now) return "starts as this one ends";
    return job.when === "tonight" ? `starts tonight at ${hours.nightStart}` : "starts in a moment";
  };
  return (
    <Panel
      aria-labelledby="next-heading"
      className={cn(
        "flex min-w-0 animate-fade-up flex-col gap-2 px-3 pt-3.5 pb-3",
        props.className,
      )}
    >
      <h2 id="next-heading" className="px-2 font-semibold text-15">
        Next
      </h2>
      {props.jobs.next.length === 0 ? (
        <p className="px-2 text-13 text-muted">
          Nothing waiting. A job started on Shrink waits here for its turn.
        </p>
      ) : (
        <ul className="flex flex-col">
          {props.jobs.next.map((job, at) => (
            <li key={job.id}>
              <button
                type="button"
                className={ROW}
                onClick={(event: MouseEvent<HTMLButtonElement>) =>
                  props.open(job.id, event.currentTarget)
                }
              >
                <StatusMark status="planned" className="mt-1.25" />
                <span className="flex min-w-0 flex-1 flex-col gap-0.5">
                  <span className="flex items-baseline justify-between gap-3">
                    <JobTitle job={job} short className="truncate font-semibold" />
                    {job.finish && (
                      <span className="shrink-0 text-13 text-soft">
                        done{" "}
                        <span className="font-mono">
                          {finishAbout(job.finish, job.giveOrTake, now, "short")}
                        </span>
                      </span>
                    )}
                  </span>
                  <span className="text-13 text-muted">
                    <span className="font-mono">{job.videos}</span>{" "}
                    {job.videos === 1 ? "video" : "videos"} · about{" "}
                    <span className="font-mono">{about(job.work)}</span> of work · {starts(job, at)}
                  </span>
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </Panel>
  );
}

/** What a finished job's tag says: what failed, that it was cancelled, or what it left alone. */
function endWords(job: JobSummary): string {
  if (job.failed > 0) return `${job.failed} didn't shrink`;
  if (job.state === "cancelled") return `cancelled · ${job.done} of ${job.videos} done`;
  return job.leftAlone > 0 ? `${job.leftAlone} left alone` : "none left alone";
}

/** What's done, by day, newest first: what each job came to. It scrolls in its place when long. */
export function DonePanel(props: { jobs: Jobs; open: OpenJob; className?: string }) {
  const now = new Date();
  return (
    <Panel
      aria-labelledby="done-heading"
      className={cn(
        "flex min-w-0 animate-fade-up flex-col gap-2 px-3 pt-3.5 pb-3",
        props.className,
      )}
    >
      <h2 id="done-heading" className="px-2 font-semibold text-15">
        Done
      </h2>
      {props.jobs.done.length === 0 ? (
        <p className="px-2 text-13 text-muted">
          Nothing done yet. Each job shows here once it ends, with what it saved.
        </p>
      ) : (
        <ul className="-my-1 flex max-h-60 flex-col overflow-y-auto py-1">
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
                    <StatusMark status={job.failed > 0 ? "problem" : "done"} />
                    <span className="w-17.5 shrink-0 text-13 text-muted">
                      {at === 0 ? dayHeading(day.day, now) : ""}
                    </span>
                    <JobTitle job={job} short className="flex-1 truncate text-13.5" />
                    <span className="shrink-0 whitespace-nowrap font-mono text-13">
                      {bytes(job.bytesBefore)}
                      {job.bytesAfter !== null && (
                        <>
                          {" "}
                          <Arrow /> {bytes(job.bytesAfter)}
                        </>
                      )}
                    </span>
                    <Tag className="text-muted">{endWords(job)}</Tag>
                    <span className="sr-only">, {videos(job.videos)}</span>
                  </button>
                </li>
              ))}
            </Fragment>
          ))}
        </ul>
      )}
    </Panel>
  );
}
