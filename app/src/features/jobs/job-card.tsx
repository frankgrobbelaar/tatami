import { ChevronRight } from "lucide-react";
import type { RefObject } from "react";
import { Arrow } from "@/components/arrow";
import { Problem } from "@/components/problem";
import { Skeleton } from "@/components/skeleton";
import { StatusMark } from "@/components/status-mark";
import { Tag } from "@/components/tag";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogBody,
  DialogContent,
  DialogFooter,
  DialogHeader,
} from "@/components/ui/dialog";
import { type FileRow, type JobDetail, useJob, useJobAction } from "@/lib/engine";
import { span, videoBytes } from "@/lib/figures";
import { cn } from "@/lib/utils";
import { JobTitle, videos } from "./words";

/** A video's mark in a job's list: done stamped, working pulsing, waiting dotted, failed hatched;
 * one left alone or put back has none, its words say what it is. */
function mark(row: FileRow) {
  switch (row.state) {
    case "done":
      return <StatusMark status="done" />;
    case "failed":
      return <StatusMark status="problem" />;
    case "waiting":
      return <StatusMark status="planned" />;
    case "left":
    case "putBack":
      return <span aria-hidden="true" className="size-2.5 shrink-0" />;
    default:
      return <StatusMark status="working" className="rounded-full" />;
  }
}

/** What a video's state is, in words, for the list and screen readers. */
const STATE: Record<FileRow["state"], string> = {
  waiting: "waiting",
  measuring: "measuring now",
  shrinking: "shrinking now",
  checking: "checking now",
  swapping: "putting in place now",
  done: "done",
  left: "left alone",
  failed: "didn't shrink",
  putBack: "original put back",
};

/** "312 videos · 128 done · 2 left alone · 1 didn't shrink", and "reading 40" while Tatami has
 * yet to read some of those waiting. */
function counts(job: JobDetail): string {
  return [
    videos(job.videos),
    job.reading > 0 && `reading ${job.reading}`,
    `${job.done} done`,
    job.leftAlone > 0 && `${job.leftAlone} left alone`,
    job.failed > 0 && `${job.failed} didn't shrink`,
    job.state === "cancelled" && (job.endedEarly ? "ended early" : "cancelled"),
  ]
    .filter(Boolean)
    .join(" · ");
}

/** One video: its mark, name and sizes, and why when it was left alone or didn't shrink. A done
 * one opens its card. */
function VideoLine({ row, onOpen }: { row: FileRow; onOpen: (id: number) => void }) {
  const aside = row.state === "left" || row.state === "putBack";
  const sizes = (
    <span className="shrink-0 whitespace-nowrap font-mono text-12.5 text-muted">
      {videoBytes(row.bytesBefore)}
      {row.bytesAfter !== null && (
        <>
          {" "}
          <Arrow /> {row.state === "done" ? "" : "about "}
          {videoBytes(row.bytesAfter)}
        </>
      )}
    </span>
  );
  const body = (
    <>
      <span className="flex h-[1lh] items-center">{mark(row)}</span>
      <span className="flex min-w-0 flex-1 flex-col gap-0.5">
        <span className="flex items-center gap-3">
          <span className={cn("min-w-0 flex-1 truncate", aside && "text-faint")}>{row.name}</span>
          {row.state === "putBack" && <Tag className="text-muted">Original put back</Tag>}
          {sizes}
        </span>
        {row.reason && (
          <span className={cn("text-12.5", row.state === "failed" ? "text-soft" : "text-muted")}>
            {row.reason}
          </span>
        )}
        {row.state === "done" && row.quality !== null && (
          <span className="text-12.5 text-muted">
            Quality <span className="font-mono">{Math.round(row.quality)}</span> of 100
            {row.took !== null && (
              <>
                {" "}
                · took <span className="font-mono">{span(row.took)}</span>
              </>
            )}
          </span>
        )}
      </span>
      <span className="sr-only">, {STATE[row.state]}</span>
    </>
  );
  if (row.state !== "done") {
    return <li className="flex gap-3 px-2 py-2">{body}</li>;
  }
  return (
    <li>
      <button
        type="button"
        onClick={() => onOpen(row.id)}
        className="press flex w-full cursor-pointer gap-3 rounded-field px-2 py-2 text-left outline-offset-[-2px] focus-visible:z-2"
      >
        {body}
        <ChevronRight size={16} aria-hidden="true" className="mt-0.5 shrink-0 text-muted" />
      </button>
    </li>
  );
}

/**
 * A job's videos, as a card over Jobs: each with its mark, its sizes, and why when it was left
 * alone or didn't shrink. A done one opens its own card. A job that's over can run again for
 * the videos not yet shrunk; one that waits can be cancelled.
 */
export function JobCard(props: {
  id: number;
  onClose: () => void;
  onOpenFile: (file: number, job: JobDetail) => void;
  onCancel: (job: JobDetail) => void;
  /** Where the focus goes back to as it closes, when it was opened from a row. */
  back: RefObject<HTMLElement | null>;
}) {
  const job = useJob(props.id);
  const act = useJobAction();
  const over = job.data?.state === "done" || job.data?.state === "cancelled";
  return (
    <Dialog open onOpenChange={(open) => !open && props.onClose()}>
      <DialogContent
        className="w-[min(44rem,calc(100vw-2rem))]"
        onCloseAutoFocus={(event) => {
          if (!props.back.current?.isConnected) return;
          event.preventDefault();
          props.back.current.focus();
        }}
      >
        <DialogHeader
          title={job.data ? <JobTitle job={job.data} short /> : "The job's videos"}
          description={job.data ? counts(job.data) : "Asking the engine…"}
        />
        <DialogBody className="gap-0 px-3.5">
          {job.isError && (
            <Problem role="alert" className="px-2 text-13">
              Tatami couldn't list this job's videos. {job.error.message}
            </Problem>
          )}
          {!job.data && !job.isError && (
            <div
              role="status"
              aria-label="Loading the job's videos"
              className="flex flex-col gap-3 px-2 py-2"
            >
              {["one", "two", "three", "four"].map((row) => (
                <div key={row} className="flex items-center gap-3">
                  <Skeleton className="size-2.5" />
                  <Skeleton className="h-3 flex-1" />
                  <Skeleton className="h-3 w-28" />
                </div>
              ))}
            </div>
          )}
          {job.data && (
            <ul aria-label="Its videos" className="flex flex-col">
              {job.data.files.map((row) => (
                <VideoLine
                  key={row.id}
                  row={row}
                  onOpen={(file) => job.data && props.onOpenFile(file, job.data)}
                />
              ))}
            </ul>
          )}
        </DialogBody>
        {job.data && (over || job.data.state === "waiting") && (
          <DialogFooter>
            <span className="text-13 text-muted">
              {over
                ? "Running it again makes a new job with the same choices, for the videos not yet shrunk."
                : "It starts when its turn comes."}
            </span>
            {over ? (
              <Button
                size="sm"
                disabled={act.isPending}
                onClick={() =>
                  act.mutate({ path: `/jobs/${props.id}/again` }, { onSuccess: props.onClose })
                }
              >
                Run it again
              </Button>
            ) : (
              <Button
                size="sm"
                variant="ghost"
                onClick={() => job.data && props.onCancel(job.data)}
              >
                Cancel…
              </Button>
            )}
          </DialogFooter>
        )}
        {act.isError && (
          <Problem role="alert" className="px-5.5 pb-3.5 text-13">
            Tatami couldn't start it again. {act.error.message}
          </Problem>
        )}
      </DialogContent>
    </Dialog>
  );
}
