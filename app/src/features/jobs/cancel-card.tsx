import { Problem } from "@/components/problem";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogBody,
  DialogContent,
  DialogFooter,
  DialogHeader,
} from "@/components/ui/dialog";
import { type JobSummary, useJobAction } from "@/lib/engine";
import { JobTitle } from "./words";

/** What happens to what a job has done, once it's cancelled. */
function doneWords(job: JobSummary): string {
  if (job.done === 0) return "Nothing was shrunk yet, so every video stays as it is.";
  const done =
    job.done === 1
      ? "The video already shrunk stays shrunk"
      : `The ${job.done} videos already shrunk stay shrunk`;
  const where =
    job.to === "folder"
      ? `, in ${job.folder ?? "the new folder"}`
      : job.originals === "keep"
        ? `, ${job.done === 1 ? "its original" : "their originals"} kept 7 days so ${job.done === 1 ? "it" : "they"} can be put back`
        : "";
  return `${done}${where}, and the rest stay as they are.`;
}

/** Asks before a job is cancelled, saying what stops and what stays. */
export function CancelCard(props: {
  job: JobSummary;
  onClose: () => void;
  onCancelled: () => void;
}) {
  const act = useJobAction();
  const { job } = props;
  return (
    <Dialog open onOpenChange={(open) => !open && props.onClose()}>
      <DialogContent className="w-[min(32rem,calc(100vw-2rem))]">
        <DialogHeader title="Cancel this job?" description={<JobTitle job={job} short />} />
        <DialogBody>
          <p className="text-14 text-soft">
            {job.state === "waiting"
              ? "It comes off the list before it starts, so nothing changes."
              : `The video being shrunk stops, and its unfinished copy is let go: nothing is left half moved. ${doneWords(job)}`}
          </p>
          {act.isError && (
            <Problem role="alert" className="text-13">
              Tatami couldn't cancel it. {act.error.message} It carries on as it was.
            </Problem>
          )}
        </DialogBody>
        <DialogFooter>
          <div className="ml-auto flex items-center gap-2">
            <Button variant="ghost" size="sm" onClick={props.onClose}>
              Keep it going
            </Button>
            <Button
              variant="primary"
              size="sm"
              disabled={act.isPending}
              onClick={() =>
                act.mutate({ path: `/jobs/${job.id}/cancel` }, { onSuccess: props.onCancelled })
              }
            >
              Cancel the job
            </Button>
          </div>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
