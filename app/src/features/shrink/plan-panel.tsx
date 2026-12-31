import { Moon, Play } from "lucide-react";
import { useNavigate } from "react-router";
import { Arrow } from "@/components/arrow";
import { Panel } from "@/components/panel";
import { Problem } from "@/components/problem";
import { RoomBar, RoomLegend } from "@/components/room-bar";
import { StatusMark } from "@/components/status-mark";
import { Button } from "@/components/ui/button";
import { type Choices, type Drive, type Plan, useNightHours, useStartJob } from "@/lib/engine";
import { about, bytes, bytesLike, finishAbout } from "@/lib/figures";

/**
 * What the ticks and choices come to, before anything starts: the size now and after, the work on
 * this PC, the room on each drive, and the two ways to start. Every number is measured, and says
 * how: while Tatami is still measuring it says so, and shows no number it hasn't measured.
 */
export function PlanPanel(props: { plan: Plan; choices: Choices }) {
  const { plan, choices } = props;
  return (
    <Panel
      aria-label="What it comes to"
      className="flex animate-fade-up flex-col gap-6 px-6 py-4.5 standard:flex-row standard:gap-8"
    >
      <Sizes plan={plan} />
      <Drives plan={plan} choices={choices} />
      <Start plan={plan} choices={choices} />
    </Panel>
  );
}

/** "Measured from short samples of 24 of the videos, at this PC's own speeds." */
function howMeasured(plan: Plan): string {
  const which =
    plan.measured >= plan.videos
      ? plan.videos === 1
        ? "the video"
        : `all ${plan.videos} videos`
      : `${plan.measured} of the videos`;
  const speeds = plan.guess
    ? ", with the PC check's speeds till a first video is done."
    : ", at this PC's own speeds.";
  return `Measured from short samples of ${which}${plan.measuring ? " so far" : ""}${speeds}`;
}

function Sizes({ plan }: { plan: Plan }) {
  return (
    <div className="flex flex-col gap-0.5 standard:w-75 standard:shrink-0">
      <span className="text-12.5 text-muted">Size now and after</span>
      {plan.videos === 0 ? (
        plan.inJobs > 0 ? (
          <>
            <p className="mt-2 font-medium text-15">Already in a job</p>
            <p className="text-12.5 text-faint">
              {plan.inJobs === 1
                ? "The ticked video is waiting in a job. Jobs shows when it'll be done."
                : `The ${plan.inJobs} ticked videos are waiting in a job. Jobs shows when they'll be done.`}
            </p>
          </>
        ) : (
          <>
            <p className="mt-2 font-medium text-15">Nothing ticked yet</p>
            <p className="text-12.5 text-faint">
              Tick folders or videos under From, and Tatami works out what they come to.
            </p>
          </>
        )
      ) : (
        <>
          <p className="flex flex-wrap items-baseline gap-x-2.5 font-mono">
            <span className="text-24 text-soft">{bytes(plan.bytes)}</span>
            {plan.after === null ? (
              <span className="flex items-center gap-2 self-center font-sans text-15 text-muted">
                <Arrow className="text-faint" />
                <StatusMark status="working" />
                Measuring
              </span>
            ) : (
              <>
                <Arrow className="text-18 text-faint" />
                <span className="font-medium text-34 leading-tight tracking-[-0.02em]">
                  {bytesLike(plan.after, plan.bytes)}
                </span>
              </>
            )}
          </p>
          {plan.saves !== null && plan.savesPercent !== null && (
            <p className="font-semibold text-15 text-accent-fg">
              Saves about {bytesLike(plan.saves, plan.bytes)} · {plan.savesPercent}%
            </p>
          )}
          {plan.work !== null && (
            <p className="mt-2 text-14">About {about(plan.work)} of work on this PC</p>
          )}
          <p role="status" className="text-12.5 text-faint">
            {plan.reading > 0
              ? `Reading ${plan.reading} of the ticked videos: the time shows once they're read.`
              : plan.measured === 0
                ? "Trying short samples of the ticked videos, to see how small each can go and still look the same."
                : howMeasured(plan)}
          </p>
          {plan.inJobs > 0 && (
            <p className="text-12.5 text-faint">
              {plan.inJobs === 1
                ? "1 more ticked video is waiting in a job already, so it isn't counted here."
                : `${plan.inJobs} more ticked videos are waiting in a job already, so they aren't counted here.`}
            </p>
          )}
        </>
      )}
    </div>
  );
}

/** A drive that isn't there has no size: nothing's known of the room on it. */
const isAway = (drive: Drive) => drive.size === 0;

/** A drive's line under its bar, and what its bar says to a screen reader. */
function driveWords(drive: Drive, choices: Choices, measured: boolean) {
  if (isAway(drive)) {
    return {
      line: drive.fits ? "Not connected · its videos wait till it is" : null,
      label: `${drive.drive} isn't connected`,
      short: "",
    };
  }
  const full = drive.size > 0 ? Math.round(((drive.size - drive.free) / drive.size) * 100) : 0;
  const back = bytesLike(drive.comesBack, drive.size);
  const later = choices.originals === "keep" ? " after 7 days" : "";
  if (choices.to === "replace") {
    // What comes back is said once something's measured: till then there's no figure to give.
    const gets = measured && drive.comesBack > 0;
    return {
      line: (
        <>
          <span className="font-mono">{bytes(drive.size)}</span> drive ·{" "}
          {gets && (
            <>
              gets back about <span className="font-mono text-accent-fg">{back}</span>
              {later} ·{" "}
            </>
          )}
          needs up to <span className="font-mono">{bytes(drive.needs)}</span> free at a time
        </>
      ),
      label: `${drive.drive} is ${full}% full; this ${gets ? `gets back about ${back}${later}, and ` : ""}needs up to ${bytes(drive.needs)} of its ${bytes(drive.free)} free at a time`,
      short: `It needs up to ${bytes(drive.needs)} free at a time, and has ${bytes(drive.free)}.`,
    };
  }
  if (drive.needs > 0) {
    return {
      line: (
        <>
          <span className="font-mono">{bytes(drive.size)}</span> drive · the copies take about{" "}
          <span className="font-mono">{bytes(drive.needs)}</span>
        </>
      ),
      label: `${drive.drive} is ${full}% full; the copies take about ${bytes(drive.needs)} of its ${bytes(drive.free)} free`,
      short: `The copies take about ${bytes(drive.needs)}, and it has ${bytes(drive.free)} free.`,
    };
  }
  return {
    line: (
      <>
        <span className="font-mono">{bytes(drive.size)}</span> drive · its videos stay as they are
      </>
    ),
    label: `${drive.drive} is ${full}% full; its videos stay as they are`,
    short: "",
  };
}

function Drives({ plan, choices }: { plan: Plan; choices: Choices }) {
  return (
    <div className="flex min-w-0 flex-1 flex-col gap-3.5">
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 text-12.5 text-muted">
        <span>Room on each drive</span>
        <RoomLegend
          needs={choices.to === "replace" ? "Needed while it works" : "Needed for the copies"}
          comesBack={choices.to === "replace"}
        />
      </div>
      {plan.drives.length === 0 && (
        <p className="text-13 text-faint">Each drive the ticked videos are on shows here.</p>
      )}
      {plan.drives.map((drive) => {
        const measured = plan.after !== null;
        const words = driveWords(drive, choices, measured);
        const away = isAway(drive);
        return (
          <div key={drive.drive} className="flex flex-col gap-1.5">
            <div className="flex items-center gap-3">
              <span className="w-5.5 shrink-0 font-medium font-mono text-14">{drive.drive}</span>
              <RoomBar
                size={drive.size}
                free={drive.free}
                comesBack={measured && !away ? drive.comesBack : 0}
                needs={away ? 0 : drive.needs}
                label={words.label}
                className="flex-1"
              />
              <span className="w-23 shrink-0 text-right font-mono text-12.5 text-muted">
                {!away && `${bytes(drive.free)} free`}
              </span>
            </div>
            {words.line && <span className="ml-8.5 text-13 text-soft">{words.line}</span>}
            {!drive.fits && (
              <Problem className="ml-8.5 text-13">
                {away
                  ? `${drive.drive} isn't connected.`
                  : `Not enough room on ${drive.drive}. ${words.short}`}
              </Problem>
            )}
          </div>
        );
      })}
    </div>
  );
}

/** "D:", "D: and F:", "D:, E: and F:". */
function listed(drives: Drive[]): string {
  const names = drives.map((drive) => drive.drive);
  return names.length < 2
    ? (names[0] ?? "the drives")
    : `${names.slice(0, -1).join(", ")} and ${names.at(-1)}`;
}

/**
 * What would let a job that doesn't fit start: a drive connected, room made, or the choice that
 * needs less.
 */
function whatFits(plan: Plan, choices: Choices): string {
  const unfit = plan.drives.filter((drive) => !drive.fits);
  const away = unfit.filter(isAway);
  if (away.length > 0)
    return choices.to === "folder"
      ? `Connect ${listed(away)}, or choose a folder on another drive.`
      : `Connect ${listed(away)}, or untick ${away.length === 1 ? "its" : "their"} videos.`;
  const short = listed(unfit);
  if (choices.to === "folder") return `Make room on ${short}, or choose a folder on another drive.`;
  return choices.originals === "keep"
    ? `Make room on ${short}, or choose Delete once checked: it needs room for one video at a time.`
    : `Make room on ${short}, or save the copies to a new folder.`;
}

/**
 * Why it can't start yet, in plain words, or null when it can: a step still to take, said
 * quietly, or a problem the engine names. A drive without the room says so by its bar, so here it's
 * what would fit.
 */
function holdUp(plan: Plan, choices: Choices): { words: string; problem: boolean } | null {
  if (plan.videos === 0) {
    const words =
      plan.inJobs > 0
        ? "Every ticked video is waiting in a job already."
        : "Tick the videos to shrink first.";
    return { words, problem: false };
  }
  if (choices.to === "folder" && !choices.folder)
    return { words: "Choose the folder the copies go to first.", problem: false };
  if (!plan.fits) return { words: whatFits(plan, choices), problem: false };
  if (plan.problem) return { words: plan.problem, problem: true };
  return null;
}

function Start({ plan, choices }: { plan: Plan; choices: Choices }) {
  const start = useStartJob();
  const navigate = useNavigate();
  const hours = useNightHours();
  const now = new Date();
  const reason = holdUp(plan, choices);
  const begin = (when: "now" | "tonight") =>
    start.mutate({ path: "/jobs", body: { when } }, { onSuccess: () => navigate("/jobs") });
  const blocked = reason !== null || start.isPending;
  return (
    <div className="flex flex-col justify-end gap-3 standard:w-56 standard:shrink-0">
      <div className="flex flex-col gap-1.25">
        <Button disabled={blocked} onClick={() => begin("tonight")}>
          <Moon size={16} strokeWidth={1.8} aria-hidden="true" />
          Start tonight
        </Button>
        <span className="text-center text-12.5 text-muted">
          {plan.finishTonight ? (
            <>
              Nights only · done{" "}
              <span className="font-mono">
                {finishAbout(plan.finishTonight, plan.giveOrTake, now, "short")}
              </span>
            </>
          ) : (
            <>
              Nights only, <span className="font-mono">{hours.nightStart}</span> to{" "}
              <span className="font-mono">{hours.nightEnd}</span>
            </>
          )}
        </span>
      </div>
      <div className="flex flex-col gap-1.25">
        <Button variant="primary" disabled={blocked} onClick={() => begin("now")}>
          <Play size={15} fill="currentColor" strokeWidth={0} aria-hidden="true" />
          Start now
        </Button>
        <span className="text-center text-12.5 text-muted">
          {plan.finishNow ? (
            <>
              Done{" "}
              <span className="font-mono">
                {finishAbout(plan.finishNow, plan.giveOrTake, now, "short")}
              </span>
            </>
          ) : (
            "Starts at once"
          )}
        </span>
      </div>
      {reason &&
        (reason.problem ? (
          <Problem className="text-12.5">{reason.words}</Problem>
        ) : (
          <p className="text-center text-12.5 text-soft">{reason.words}</p>
        ))}
      {start.isError && (
        <Problem role="alert" className="text-12.5">
          Tatami couldn't start the job. {start.error.message}
        </Problem>
      )}
    </div>
  );
}
