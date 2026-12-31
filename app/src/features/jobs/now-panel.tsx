import { ArrowLeftRight, ListEnd, Play, Video } from "lucide-react";
import { Arrow } from "@/components/arrow";
import { Panel } from "@/components/panel";
import { Problem } from "@/components/problem";
import { ProgressBar } from "@/components/progress-bar";
import { StatusMark } from "@/components/status-mark";
import { Button } from "@/components/ui/button";
import { MenuItem, MenuSeparator, RowMenu } from "@/components/ui/menu";
import {
  type FileNow,
  type JobNow,
  type JobSummary,
  useJobAction,
  useNightHours,
} from "@/lib/engine";
import { dayAt, finishParts, giveOrTake, hoursAndMinutes, span, videoBytes } from "@/lib/figures";
import { cn } from "@/lib/utils";
import { afterColon, JobTitle, Roots, stepName } from "./words";

/** How far a video has got, out of 100, by its steps' work: done ones as they took, the one now
 * as far as ffmpeg has got, the rest as they're expected to take. The step's own share when the
 * times aren't known yet. */
export function fileProgress(file: FileNow): number {
  const known = file.steps.every((step) => step.seconds !== null);
  const total = file.steps.reduce((sum, step) => sum + (step.seconds ?? 0), 0);
  if (!known || total <= 0) return file.progress * 100;
  const done = file.steps.reduce(
    (sum, step) =>
      sum +
      (step.state === "done"
        ? (step.seconds ?? 0)
        : step.state === "now"
          ? (step.seconds ?? 0) * file.progress
          : 0),
    0,
  );
  return (done / total) * 100;
}

/**
 * The job running now (or paused, or waiting for its night): when it'll be done, how sure that
 * is and why it moved, how far it has got by work, and the video it's on, step by step. Pause and
 * Resume are always there; Cancel… asks first. While a video is being worked on, its menu ends
 * the job after that video: it then says so, and when, with Keep going. Waiting for its night,
 * it starts now when asked. Just after Run now put it in place of another job, it says so, with
 * Swap back.
 */
export function NowPanel(props: {
  job: JobNow;
  onVideos: () => void;
  onCancel: () => void;
  /** The job it was run in place of, just now. */
  swappedFrom?: JobSummary | null;
  onSwapBack?: () => void;
  /** Swap back is on its way: it isn't asked twice. */
  swappingBack?: boolean;
}) {
  const { job } = props;
  const act = useJobAction();
  const ending = useJobAction(); // End after this video, and Keep going
  const starting = useJobAction(); // Start now
  const hours = useNightHours();
  const now = new Date();
  const paused = job.state === "paused";
  const working = job.state === "running" && !job.waitingFor;
  const percent = Math.floor(job.progress * 100);
  const finish = job.finish ? finishParts(job.finish, job.giveOrTake, now) : null;
  const label = paused ? "Paused" : job.startedAt || job.when === "now" ? "Now" : "Tonight";
  const file = job.file;
  const startNow = () => starting.mutate({ path: `/jobs/${job.id}/run-now` });
  return (
    <Panel
      aria-labelledby="now-heading"
      className="flex animate-fade-up flex-col gap-3 px-5.5 py-4"
    >
      <div className="flex items-center justify-between gap-4">
        <div className="flex min-w-0 items-center gap-2.5">
          <StatusMark
            status={working ? "working" : "planned"}
            className={cn(working && "rounded-full")}
          />
          <h2 id="now-heading" className="shrink-0 font-semibold text-13 text-accent-fg">
            {label}
          </h2>
          <JobTitle job={job} className="truncate font-semibold text-15" />
        </div>
        <div className="flex shrink-0 items-center gap-1.5">
          <Button
            size="sm"
            disabled={act.isPending}
            onClick={() => act.mutate({ path: `/jobs/${job.id}/${paused ? "resume" : "pause"}` })}
          >
            {paused ? (
              <Play size={13} fill="currentColor" strokeWidth={0} aria-hidden="true" />
            ) : (
              <svg
                width="13"
                height="13"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2.6"
                strokeLinecap="round"
                aria-hidden="true"
              >
                <path d="M8 5v14M16 5v14" />
              </svg>
            )}
            {paused ? "Resume" : "Pause"}
          </Button>
          <RowMenu label="More for this job">
            <MenuItem onSelect={props.onVideos}>See its videos</MenuItem>
            <MenuSeparator />
            {file && !paused && job.endsAfter === null && (
              <MenuItem
                onSelect={() =>
                  ending.mutate({ path: `/jobs/${job.id}/end-after`, body: { file: file.id } })
                }
              >
                End after this video
              </MenuItem>
            )}
            <MenuItem onSelect={props.onCancel}>Cancel…</MenuItem>
          </RowMenu>
        </div>
      </div>

      {props.swappedFrom && (
        <Swapped from={props.swappedFrom} onSwapBack={props.onSwapBack} busy={props.swappingBack} />
      )}
      {job.endsAfter !== null && (
        <Ending
          video={job.endsAfter}
          busy={ending.isPending}
          onKeepGoing={() => ending.mutate({ path: `/jobs/${job.id}/keep-going` })}
        />
      )}

      <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-2">
        <div className="flex min-w-0 flex-col gap-0.5">
          <p className="type-hero">
            {paused || !finish ? (
              paused ? (
                "Paused"
              ) : job.reading > 0 ? (
                <>
                  Reading <span className="font-medium font-mono">{job.reading}</span> of its videos
                </>
              ) : (
                "Working out when it'll be done"
              )
            ) : (
              <>
                {job.endsAfter !== null ? "Ends" : "Done"} {finish.day} about{" "}
                <span className="font-medium font-mono">{finish.time}</span>
              </>
            )}
          </p>
          <p className="text-13.5 text-muted">
            {job.when === "tonight" ? (
              <>
                Nights only, <span className="font-mono">{hours.nightStart}</span> to{" "}
                <span className="font-mono">{hours.nightEnd}</span>
              </>
            ) : (
              "Straight through"
            )}{" "}
            ·{" "}
            {job.reading > 0 && !paused ? (
              "when it'll be done shows once they're read"
            ) : (
              <>
                <span className="font-mono text-fg">{span(job.workLeft)}</span> of work left
              </>
            )}
            {!paused &&
              job.reading === 0 &&
              (job.guess ? (
                " · a guess till the first video is done"
              ) : job.giveOrTake !== null ? (
                <>
                  {" "}
                  · give or take <span className="font-mono">{giveOrTake(job.giveOrTake)}</span>
                </>
              ) : null)}
          </p>
          {job.why && <p className="text-13 text-soft">The finish moved: {afterColon(job.why)}</p>}
        </div>
        <div className="flex flex-col items-end gap-0.5">
          <p className="text-14 text-soft">
            <span className="font-mono text-fg">{job.done}</span> of{" "}
            <span className="font-mono">{job.videos}</span> videos
          </p>
          <p className="text-13 text-muted">
            <span className="font-medium font-mono text-22 text-accent-fg">{percent}%</span> of the
            work
          </p>
        </div>
      </div>

      <div className="flex flex-col gap-1.5">
        <ProgressBar value={percent} label="The job" className="h-2.5" working={working} />
        <div className="flex flex-wrap justify-between gap-x-4 text-12.5 text-faint">
          <span>
            {job.startedAt ? (
              <>Started {startedWords(dayAt(job.startedAt, now))}</>
            ) : job.when === "tonight" ? (
              <>
                Starts tonight at <span className="font-mono">{hours.nightStart}</span>
              </>
            ) : (
              "Starting"
            )}{" "}
            · the bar counts work, not videos
          </span>
          {job.lastNight && (
            <span>
              Last night: said{" "}
              <span className="font-mono">{hoursAndMinutes(job.lastNight.said)}</span>, took{" "}
              <span className="font-mono">{hoursAndMinutes(job.lastNight.took)}</span>
            </span>
          )}
        </div>
      </div>

      {job.waitingFor && (
        <Waiting
          what={job.waitingFor}
          onStartNow={paused ? undefined : startNow}
          busy={starting.isPending}
        />
      )}
      {act.isError && (
        <Problem role="alert" className="text-13">
          Tatami couldn't {paused ? "resume" : "pause"} the job. {act.error.message}
        </Problem>
      )}
      {ending.isError && (
        <Problem role="alert" className="text-13">
          Tatami couldn't{" "}
          {job.endsAfter !== null ? "keep the job going" : "set the job to end after this video"}.{" "}
          {ending.error.message}
        </Problem>
      )}
      {starting.isError && (
        <Problem role="alert" className="text-13">
          Tatami couldn't start the job now. {starting.error.message}
        </Problem>
      )}
      {file && <FileBox file={file} folder={job.to === "folder"} working={working} />}
    </Panel>
  );
}

/** "Monday at 23:00", its time in the mono. */
function startedWords(words: string) {
  const [day, time] = words.split(" at ");
  return (
    <>
      {day} at <span className="font-mono">{time}</span>
    </>
  );
}

/** What the job waits for, said plainly: the night is the plan, and Start now doesn't wait for
 * it; anything else needs the owner. */
function Waiting(props: { what: string; onStartNow?: () => void; busy?: boolean }) {
  const { what } = props;
  if (what.startsWith("the night")) {
    return (
      <div className="flex items-center justify-between gap-4 rounded-card bg-raised px-3.5 py-3 text-13.5">
        <p role="status" className="flex min-w-0 items-center gap-2.5">
          <StatusMark status="planned" />
          Waiting for {what}. It starts by itself, Tatami open or in the tray.
        </p>
        {props.onStartNow && (
          <Button size="sm" className="shrink-0" disabled={props.busy} onClick={props.onStartNow}>
            Start now
          </Button>
        )}
      </div>
    );
  }
  return (
    <Problem role="status" className="rounded-card bg-raised px-3.5 py-3 text-13.5">
      Waiting for {what}. It carries on by itself once that's sorted.
    </Problem>
  );
}

/** The video being worked on: its sizes, its time left, its four steps and its bar. */
function FileBox({ file, folder, working }: { file: FileNow; folder: boolean; working: boolean }) {
  return (
    <section
      aria-label={`Working on ${file.name}`}
      className="flex flex-col gap-2.25 rounded-card bg-raised px-3.5 py-3"
    >
      <div className="flex items-center justify-between gap-4">
        <div className="flex min-w-0 items-center gap-2.25">
          <Video size={16} strokeWidth={1.8} aria-hidden="true" className="shrink-0 text-muted" />
          <span className="truncate font-semibold">{file.name}</span>
          <span className="shrink-0 whitespace-nowrap font-mono text-12.5 text-muted">
            {videoBytes(file.bytes)}
            {file.after !== null && (
              <>
                {" "}
                <Arrow /> about {videoBytes(file.after)}
              </>
            )}
          </span>
        </div>
        {file.left !== null && (
          <span className="shrink-0 font-medium font-mono text-13.5">{span(file.left)} left</span>
        )}
      </div>
      <ol
        aria-label="Its steps"
        className="flex flex-wrap items-center gap-x-2.5 gap-y-1 text-13 text-soft"
      >
        {file.steps.map((step, at) => (
          <li
            key={step.step}
            className={cn("flex items-center gap-1.75", step.state === "next" && "text-muted")}
          >
            {at > 0 && <span aria-hidden="true" className="mr-0.75 h-px w-5.5 bg-panel-edge" />}
            <StatusMark
              status={
                step.state === "done"
                  ? "done"
                  : step.state === "now"
                    ? working
                      ? "working"
                      : "planned"
                    : "planned"
              }
              className={cn(step.state === "now" && working && "rounded-full")}
            />
            {step.state === "now" ? (
              <>
                <span className="font-semibold text-fg">
                  {stepName(step.step, false, folder)}{" "}
                  <span className="font-medium font-mono">{Math.floor(file.progress * 100)}%</span>
                </span>
                {step.step === "shrinking" && (file.speed !== null || file.pieces > 0) && (
                  <span className="text-muted">
                    {file.speed !== null && (
                      <>
                        {" "}
                        · <span className="font-mono">{file.speed.toFixed(1)}×</span> real time
                      </>
                    )}
                    {file.pieces > 0 && (
                      <>
                        {" "}
                        · piece{" "}
                        <span className="font-mono">
                          {file.piece} of {file.pieces}
                        </span>
                      </>
                    )}
                  </span>
                )}
              </>
            ) : (
              <>
                {stepName(step.step, step.state === "done", folder)}
                {step.state === "done" && step.seconds !== null && (
                  <span className="font-mono text-muted">{span(step.seconds)}</span>
                )}
              </>
            )}
          </li>
        ))}
      </ol>
      <ProgressBar value={fileProgress(file)} label={file.name} />
    </section>
  );
}

/** The job is to end once `video` is done, as asked from its menu: Keep going takes that back. */
function Ending(props: { video: string; onKeepGoing: () => void; busy: boolean }) {
  return (
    <div className="flex animate-fade-in items-center justify-between gap-4 rounded-card bg-accent-soft px-3 py-2 text-13 text-soft">
      <p role="status" className="flex min-w-0 items-center gap-2">
        <ListEnd size={15} aria-hidden="true" className="shrink-0 text-accent-fg" />
        <span>
          Ending after <span className="font-medium text-fg">{props.video}</span>. The rest stay as
          they are, and Run again takes them later.
        </span>
      </p>
      <Button size="sm" className="shrink-0" disabled={props.busy} onClick={props.onKeepGoing}>
        Keep going
      </Button>
    </div>
  );
}

/** What Run now just did: the job running now stands in for `from`, which waits first in Next. */
function Swapped(props: { from: JobSummary; onSwapBack?: () => void; busy?: boolean }) {
  const { from, onSwapBack } = props;
  const begun = from.startedAt !== null;
  return (
    <div
      role="status"
      className="flex animate-fade-in items-center justify-between gap-4 rounded-card bg-accent-soft px-3 py-2 text-13 text-soft"
    >
      <p className="flex min-w-0 items-center gap-2">
        <ArrowLeftRight size={15} aria-hidden="true" className="shrink-0 text-accent-fg" />
        <span>
          {begun ? "Swapped in for " : "Running now, ahead of "}
          <Roots title={from.title} />
          {begun
            ? ", which waits first in Next. What it has done is kept, and it carries on where it stopped."
            : ", which waits first in Next."}
        </span>
      </p>
      {onSwapBack && (
        <Button size="sm" className="shrink-0" disabled={props.busy} onClick={onSwapBack}>
          Swap back
        </Button>
      )}
    </div>
  );
}
