import { useRef, useState } from "react";
import { Link } from "react-router";
import { EmptyState } from "@/components/empty-state";
import { EngineProblem } from "@/components/engine-problem";
import { Nights } from "@/components/nights";
import { Problem } from "@/components/problem";
import { Loading, PanelSkeleton } from "@/components/skeleton";
import { Button } from "@/components/ui/button";
import {
  type JobDetail,
  type JobSummary,
  useEngine,
  useJobAction,
  useJobs,
  useLookAtJobs,
  useNightHours,
} from "@/lib/engine";
import { bytes } from "@/lib/figures";
import { CancelCard } from "./cancel-card";
import { FileCard } from "./file-card";
import { JobCard } from "./job-card";
import { type OpenJob, QueuePanel } from "./lists";
import { NowPanel } from "./now-panel";

/** The card open over Jobs, if any: a job's videos, a finished video, or Cancel's question (and
 * the card it goes back to). */
type Opened =
  | { kind: "job"; id: number }
  | { kind: "file"; job: JobDetail; file: number; putBack: boolean }
  | { kind: "cancel"; job: JobSummary; back: Opened }
  | null;

/**
 * Jobs: what's running (when it'll be done, how far it has got, the video it's on), a tonight
 * job's nights, what waits (moved in line, or run now in place of the job running) and what's
 * done, and what's been saved so far. Any job opens its videos, and a finished video its card.
 */
export function JobsPage() {
  const engine = useEngine();
  const jobs = useJobs();
  useLookAtJobs();
  const hours = useNightHours();
  const [opened, setOpened] = useState<Opened>(null);
  const act = useJobAction();
  const back = useRef<HTMLElement | null>(null);
  const data = jobs.data;
  // The job Run now put the job now in place of, while it waits next: Swap back's.
  const swappedFrom = data?.next.find((job) => job.id === data.swappedFrom) ?? null;

  const open: OpenJob = (id, from) => {
    back.current = from;
    setOpened({ kind: "job", id });
  };

  return (
    <>
      <header className="page-top flex animate-fade-up items-end justify-between gap-6">
        <div className="flex flex-col gap-1">
          <h1 className="type-title">Jobs</h1>
          <p className="text-14 text-muted">What's running, what's next and what's done.</p>
        </div>
        {data && (
          <p className="flex flex-col items-end">
            <span className="text-12.5 text-muted">Saved so far</span>
            <span className="font-medium font-mono text-28 text-accent-fg leading-[1.1] tracking-[-0.02em]">
              {bytes(data.savedSoFar)}
            </span>
          </p>
        )}
      </header>

      <EngineProblem queries={[jobs]} />
      {!data && (
        <Loading label="Loading Jobs" queries={[jobs]}>
          <PanelSkeleton rows={3} />
          <PanelSkeleton rows={2} />
        </Loading>
      )}
      {engine.state !== "failed" && data && (
        <div className="flex flex-col gap-3.5">
          {data.now ? (
            <NowPanel
              job={data.now}
              onVideos={() => {
                back.current = null;
                if (data.now) setOpened({ kind: "job", id: data.now.id });
              }}
              onCancel={() => data.now && setOpened({ kind: "cancel", job: data.now, back: null })}
              swappedFrom={swappedFrom}
              onSwapBack={() => act.mutate({ path: "/jobs/swap-back" })}
              swappingBack={act.isPending}
            />
          ) : (
            <EmptyState
              title="Nothing running"
              action={
                <Button asChild variant="primary">
                  <Link to="/">Go to Shrink</Link>
                </Button>
              }
            >
              {data.next.length > 0
                ? "The next job starts by itself when its turn comes."
                : "Start a job on Shrink, and it shows here: what it's doing, how far it has got, and when it'll be done."}
            </EmptyState>
          )}
          {data.now?.when === "tonight" && data.now.nights.length > 0 && (
            <Nights
              nights={data.now.nights}
              nightStart={hours.nightStart}
              nightEnd={hours.nightEnd}
              working={data.now.state === "running" && !data.now.waitingFor}
            />
          )}
          {act.error && (
            <Problem role="alert" className="text-13">
              {act.error.message}
            </Problem>
          )}
          {/* What's next across the page, what's done under it (the owner, 2026-12-25). */}
          <QueuePanel
            jobs={data}
            open={open}
            onRunNow={(job) => act.mutate({ path: `/jobs/${job.id}/run-now` })}
            onCancel={(job) => setOpened({ kind: "cancel", job, back: null })}
          />
        </div>
      )}

      {opened?.kind === "job" && (
        <JobCard
          id={opened.id}
          back={back}
          onClose={() => setOpened(null)}
          onOpenFile={(file, job) =>
            setOpened({
              kind: "file",
              job,
              file,
              putBack: job.files.find((row) => row.id === file)?.state === "putBack",
            })
          }
          onCancel={(job) => setOpened({ kind: "cancel", job, back: { kind: "job", id: job.id } })}
        />
      )}
      {opened?.kind === "file" && (
        <FileCard
          job={opened.job}
          fileId={opened.file}
          putBack={opened.putBack}
          onClose={() => setOpened({ kind: "job", id: opened.job.id })}
        />
      )}
      {opened?.kind === "cancel" && (
        <CancelCard
          job={opened.job}
          onClose={() => setOpened(opened.back)}
          onCancelled={() => setOpened(opened.back)}
        />
      )}
    </>
  );
}
