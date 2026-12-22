import { Check } from "lucide-react";
import { useId, useState } from "react";
import { Problem } from "@/components/problem";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogBody,
  DialogContent,
  DialogFooter,
  DialogHeader,
} from "@/components/ui/dialog";
import { NativeSelect } from "@/components/ui/native-select";
import { Segmented } from "@/components/ui/segmented";
import { type Settings, useChangeSettings, useClearJobs, useSettings } from "@/lib/engine";
import { Row } from "./panel";

const KEEP_FOR = [
  { value: "forever", label: "Keep forever" },
  { value: "90", label: "Keep 90 days" },
  { value: "30", label: "Keep 30 days" },
  { value: "7", label: "Keep 7 days" },
] as const;

const STAYS =
  "Your videos never change, and a job whose originals are still kept stays, so they can be put back.";

/**
 * Settings › Your data's finished jobs: how long their records are kept (forgotten each day once
 * older, or kept till cleared), and clearing them now, after asking. Forgetting a job leaves its
 * videos as they are, and what it saved still counts in Jobs' "Saved so far".
 */
export function JobsKeptRow() {
  const settings = useSettings();
  const changes = useChangeSettings();
  const ids = useId();
  const [clearing, setClearing] = useState(false);
  const [cleared, setCleared] = useState<number | null>(null);
  const days = settings.data?.historyDays ?? null;
  return (
    <Row
      label="Finished jobs"
      labelFor={`${ids}-keep`}
      noteId={`${ids}-keep-note`}
      note={`${days === null ? "Kept till you clear them." : `Each day, jobs that ended more than ${days} days ago are forgotten.`} ${STAYS}`}
      problem={
        changes.error ? (
          <Problem role="alert" className="text-12.5">
            Tatami couldn't keep that: {changes.error.message}
          </Problem>
        ) : (
          cleared !== null && (
            <p role="status" className="flex items-center gap-2 text-12.5 text-soft">
              <Check size={15} aria-hidden="true" className="shrink-0 text-accent-fg" />
              {cleared === 0
                ? "There was nothing to clear: what's left is newer, or its originals are still kept."
                : `${cleared === 1 ? "1 job" : `${cleared} jobs`} forgotten. Your videos stay as they are.`}
            </p>
          )
        )
      }
    >
      <div className="flex shrink-0 items-center gap-2">
        <NativeSelect
          id={`${ids}-keep`}
          aria-describedby={`${ids}-keep-note`}
          value={days === null ? "forever" : String(days)}
          disabled={!settings.data}
          onChange={(event) =>
            changes.change({
              historyDays:
                event.target.value === "forever"
                  ? null
                  : (Number(event.target.value) as NonNullable<Settings["historyDays"]>),
            })
          }
          className="font-semibold text-13.5"
        >
          {KEEP_FOR.map((each) => (
            <option key={each.value} value={each.value}>
              {each.label}
            </option>
          ))}
        </NativeSelect>
        <Button
          size="sm"
          onClick={() => {
            setCleared(null);
            setClearing(true);
          }}
        >
          Clear…
        </Button>
      </div>
      {clearing && (
        <ClearCard
          onClose={() => setClearing(false)}
          onCleared={(forgotten) => {
            setCleared(forgotten);
            setClearing(false);
          }}
        />
      )}
    </Row>
  );
}

type Keep = "day" | "week" | "month" | "none";

const KEEP: { value: Keep; label: string }[] = [
  { value: "day", label: "24 hours" },
  { value: "week", label: "7 days" },
  { value: "month", label: "30 days" },
  { value: "none", label: "None" },
];

/** Asks before finished jobs are forgotten, keeping the latest if the owner likes. */
function ClearCard(props: { onClose: () => void; onCleared: (forgotten: number) => void }) {
  const clear = useClearJobs();
  const [keep, setKeep] = useState<Keep>("week");
  return (
    <Dialog open onOpenChange={(open) => !open && props.onClose()}>
      <DialogContent className="w-[min(32rem,calc(100vw-2rem))]">
        <DialogHeader
          title="Clear finished jobs?"
          description="Their records are forgotten. Your videos stay as they are."
        />
        <DialogBody>
          <div className="flex flex-wrap items-center gap-3">
            <span className="font-semibold text-14">Keep</span>
            <Segmented label="Keep" value={keep} options={KEEP} onChange={setKeep} />
          </div>
          <p className="text-14 text-soft">
            {keep === "none"
              ? "Every finished job is forgotten"
              : `Jobs that ended in the last ${KEEP.find((each) => each.value === keep)?.label} stay, and older ones are forgotten`}
            , but for a job whose originals are still kept: it stays, so they can be put back. What
            every job saved still counts in Saved so far.
          </p>
          {clear.isError && (
            <Problem role="alert" className="text-13">
              Tatami couldn't clear them. {clear.error.message}
            </Problem>
          )}
        </DialogBody>
        <DialogFooter>
          <div className="ml-auto flex items-center gap-2">
            <Button variant="ghost" size="sm" onClick={props.onClose}>
              Back
            </Button>
            <Button
              variant="primary"
              size="sm"
              disabled={clear.isPending}
              onClick={() =>
                clear.mutate(
                  { path: "/jobs/clear", body: { keep } },
                  { onSuccess: (done) => props.onCleared(done.forgotten) },
                )
              }
            >
              {keep === "none" ? "Clear them all" : "Clear the rest"}
            </Button>
          </div>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
