import { Undo2 } from "lucide-react";
import { useState } from "react";
import { Arrow } from "@/components/arrow";
import { Compare } from "@/components/compare";
import { Problem } from "@/components/problem";
import { Skeleton } from "@/components/skeleton";
import { StatusMark } from "@/components/status-mark";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogBody,
  DialogContent,
  DialogFooter,
  DialogHeader,
} from "@/components/ui/dialog";
import {
  type FileCard as Card,
  type JobSummary,
  useEngineImage,
  useFileCard,
  usePutBack,
} from "@/lib/engine";
import { showInFolder, useExplorer } from "@/lib/explorer";
import { fullDay, moment, onDay, span, videoBytes } from "@/lib/figures";
import { cn } from "@/lib/utils";

/** "Every track: 4 sound, 2 subtitles, the chapters"; "The tracks chosen: …" when Only these
 * languages left some out. */
function trackWords(tracks: Card["tracks"], leftOut: Card["leftOut"]): string {
  const parts = [
    `${tracks.sound} sound`,
    tracks.subtitles > 0 &&
      `${tracks.subtitles} ${tracks.subtitles === 1 ? "subtitle" : "subtitles"}`,
    tracks.chapters && "the chapters",
    tracks.attachments > 0 &&
      `${tracks.attachments} ${tracks.attachments === 1 ? "attachment" : "attachments"}`,
  ].filter(Boolean);
  const kept = leftOut && (leftOut.sound > 0 || leftOut.subtitles > 0);
  return `${kept ? "The tracks chosen" : "Every track"}: ${parts.join(", ")}`;
}

/** What Only these languages left out: "2 sound tracks and 3 subtitles left out: Spanish,
 * French". And when none of its sound was in a language chosen, that all of it was kept. */
export function leftOutWords(leftOut: NonNullable<Card["leftOut"]>): string[] {
  const parts = [
    leftOut.sound > 0 && `${leftOut.sound} ${leftOut.sound === 1 ? "sound track" : "sound tracks"}`,
    leftOut.subtitles > 0 &&
      `${leftOut.subtitles} ${leftOut.subtitles === 1 ? "subtitle" : "subtitles"}`,
  ].filter(Boolean);
  const words: string[] = [];
  if (parts.length > 0) {
    words.push(`${parts.join(" and ")} left out: ${leftOut.languages.join(", ")}`);
  }
  if (leftOut.everySound) {
    words.push("None of its sound was in a language chosen, so all of it was kept");
  }
  return words;
}

/**
 * A frame of the video from the engine, as it is, fading in once it's come. A wide one fills the
 * frame across, as the board draws it; one nearer square or upright (a phone's) is shown whole.
 */
function Frame({ path, label }: { path: string; label: string }) {
  const image = useEngineImage(path);
  const [whole, setWhole] = useState(false);
  if (image.problem) {
    return (
      <p className="flex size-full items-center justify-center px-10 text-center text-13 text-on-frame-soft">
        {image.problem}
      </p>
    );
  }
  if (!image.address) {
    return (
      <span
        role="status"
        aria-label={`Making the ${label} frame`}
        className="block size-full animate-pulse"
      />
    );
  }
  return (
    <img
      src={image.address}
      alt={`The ${label} frame`}
      draggable={false}
      onLoad={(event) => {
        const { naturalWidth, naturalHeight } = event.currentTarget;
        setWhole(naturalHeight > 0 && naturalWidth / naturalHeight < 1.5);
      }}
      className={cn("size-full animate-fade-in", whole ? "object-contain" : "object-cover")}
    />
  );
}

/**
 * A finished video's card: the same moment before and after, to drag between; how it scored, the
 * way people see video; what it came to; every check it passed before it took the original's
 * place; and, while the original is kept, a way to put it back, after asking.
 */
export function FileCard(props: {
  job: JobSummary;
  fileId: number;
  /** Its row's state: "putBack" once its original went back. */
  putBack: boolean;
  onClose: () => void;
}) {
  const card = useFileCard(props.job.id, props.fileId);
  const putBack = usePutBack();
  const explorer = useExplorer();
  const [asking, setAsking] = useState(false);
  const [wentBack, setWentBack] = useState(props.putBack);
  const data = card.data;
  return (
    <>
      <Dialog open={!asking} onOpenChange={(open) => !open && props.onClose()}>
        <DialogContent className="w-[min(55rem,calc(100vw-2rem))]">
          <DialogHeader
            title={data?.name ?? "A finished video"}
            description={
              <span className="font-mono text-12.5">
                {data
                  ? `${data.folder} · shrunk ${onDay(data.shrunkAt, new Date())}`
                  : "Asking the engine…"}
              </span>
            }
          />
          {card.isError && (
            <DialogBody>
              <Problem role="alert" className="text-13">
                Tatami couldn't open this video's card. {card.error.message}
              </Problem>
            </DialogBody>
          )}
          {!data && !card.isError && (
            <div role="status" aria-label="Loading the video's card" className="flex flex-col">
              <Skeleton className="h-82.5 rounded-none" />
              <div className="grid grid-cols-2 gap-7 px-5.5 py-4.5">
                <Skeleton className="h-24" />
                <Skeleton className="h-24" />
              </div>
            </div>
          )}
          {data && (
            <div className="min-h-0 flex-1 overflow-y-auto">
              <Frames card={data} wentBack={wentBack} />
              <Details card={data} replace={props.job.to === "replace"} />
            </div>
          )}
          {data && (
            <DialogFooter>
              <span className="text-13 text-muted">
                <KeptWords card={data} job={props.job} wentBack={wentBack} />
              </span>
              <div className="flex shrink-0 items-center gap-2">
                <Button
                  variant="ghost"
                  size="sm"
                  className="min-h-9.5"
                  onClick={() => explorer.run(() => showInFolder(data.path))}
                >
                  Show in folder
                </Button>
                {data.canPutBack && !wentBack && (
                  <Button size="sm" className="min-h-9.5 px-4" onClick={() => setAsking(true)}>
                    <Undo2 size={15} strokeWidth={2} aria-hidden="true" />
                    Put back the original
                  </Button>
                )}
              </div>
            </DialogFooter>
          )}
          {explorer.problem && (
            <Problem role="alert" className="px-5.5 pb-3.5 text-13">
              {explorer.problem}
            </Problem>
          )}
        </DialogContent>
      </Dialog>
      {data && (
        <Dialog open={asking} onOpenChange={setAsking}>
          <DialogContent className="w-[min(30rem,calc(100vw-2rem))]">
            <DialogHeader title="Put back the original?" description={data.name} />
            <DialogBody>
              <p className="text-14 text-soft">
                The original goes back where it was, as it was, and the smaller copy is let go:{" "}
                <span className="font-mono">{videoBytes(data.saved)}</span> comes off what's been
                saved.
              </p>
              {putBack.isError && (
                <Problem role="alert" className="text-13">
                  Tatami couldn't put it back. {putBack.error.message} Nothing was changed.
                </Problem>
              )}
            </DialogBody>
            <DialogFooter>
              <div className="ml-auto flex items-center gap-2">
                <Button variant="ghost" size="sm" onClick={() => setAsking(false)}>
                  Keep the smaller copy
                </Button>
                <Button
                  variant="primary"
                  size="sm"
                  disabled={putBack.isPending}
                  onClick={() =>
                    putBack.mutate(
                      { path: `/jobs/${props.job.id}/files/${props.fileId}/put-back` },
                      {
                        onSuccess: () => {
                          setWentBack(true);
                          setAsking(false);
                        },
                      },
                    )
                  }
                >
                  Put back the original
                </Button>
              </div>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      )}
    </>
  );
}

/** The frames to compare: both while the original is there, else the one that's left. */
function Frames({ card, wentBack }: { card: Card; wentBack: boolean }) {
  const frame = (which: "before" | "after") =>
    `/jobs/${card.jobId}/files/${card.id}/frame?at=${card.moment}&which=${which}`;
  const before = (
    <>
      Before ·{" "}
      <span className="font-mono">
        {card.before.codec} · {videoBytes(card.before.bytes)}
      </span>
    </>
  );
  const after = (
    <>
      After ·{" "}
      <span className="font-mono">
        {card.after.codec} · {videoBytes(card.after.bytes)}
      </span>
    </>
  );
  const at = <span className="font-mono">{moment(card.moment)}</span>;
  if (card.canCompare && !wentBack) {
    return (
      <Compare
        before={<Frame path={frame("before")} label="before" />}
        after={<Frame path={frame("after")} label="after" />}
        beforeLabel={before}
        afterLabel={after}
        caption={<>Drag to compare · the same moment, {at}</>}
      />
    );
  }
  const tag = "absolute rounded-full bg-frame-tag px-2.5 py-1 text-12.5 whitespace-nowrap";
  return (
    <div className="relative h-82.5 overflow-hidden bg-frame-ink">
      <Frame path={frame(wentBack ? "before" : "after")} label={wentBack ? "before" : "after"} />
      <span className={`${tag} top-3 left-3 text-on-frame`}>{wentBack ? before : after}</span>
      <span className={`${tag} bottom-3 left-3 px-3 text-on-frame-soft`}>
        {wentBack
          ? "The original is back, and the smaller copy was let go"
          : "The original is gone, so there's nothing to compare it with"}{" "}
        · {at}
      </span>
    </div>
  );
}

/** How it looks, what it came to, and the checks it passed. */
function Details({ card, replace }: { card: Card; replace: boolean }) {
  const checks = [
    {
      passed: card.checks.length,
      words: (
        <>
          Same length · <span className="font-mono">{span(card.duration)}</span>
        </>
      ),
    },
    { passed: card.checks.tracks, words: trackWords(card.tracks, card.leftOut) },
    { passed: card.checks.playsToEnd, words: "Plays to the end" },
    { passed: card.checks.nameAndDates, words: "Same name and dates" },
    ...(card.layers ? [{ passed: true, words: `${card.layers} kept on every frame` }] : []),
  ];
  const same = Math.round(card.worst) >= 93; // by the figure shown beside it
  return (
    <div className="grid gap-7 px-5.5 py-4.5 standard:grid-cols-2">
      <div className="flex flex-col gap-1">
        <p className="flex items-center gap-2.25">
          <StatusMark status="done" className="size-3" />
          <span className="font-bold font-display text-20">
            {same ? "Looks the same" : "Close to the original"}
          </span>
        </p>
        <p className="text-14 text-soft">
          Quality <span className="font-mono text-fg">{Math.round(card.quality)}</span> of 100 · its
          worst moment <span className="font-mono text-fg">{Math.round(card.worst)}</span>
        </p>
        <p className="text-12.5 text-faint">
          Scored the way people see video. 93 and up looks the same to most eyes.
        </p>
        <p className="mt-2.5 flex flex-wrap items-baseline gap-x-3">
          <span className="font-medium font-mono text-22 tracking-[-0.02em]">
            {videoBytes(card.before.bytes)} <Arrow /> {videoBytes(card.after.bytes)}
          </span>
          <span className="font-semibold text-14 text-accent-fg">
            {videoBytes(card.saved)} saved · {card.savedPercent}%
          </span>
        </p>
      </div>
      <div className="flex flex-col gap-2.25 text-13.5">
        <span className="text-12.5 text-muted">
          {replace ? "Checked before it took the original's place" : "Checked before it was saved"}
        </span>
        <ul className="flex flex-col gap-2.25">
          {checks.map((check, at) => (
            <li
              // biome-ignore lint/suspicious/noArrayIndexKey: the checks, always in this order
              key={at}
              className="flex items-center gap-2.25"
            >
              <StatusMark status={check.passed ? "done" : "problem"} />
              <span>{check.words}</span>
              {!check.passed && <span className="sr-only">, not passed</span>}
            </li>
          ))}
        </ul>
        {card.leftOut && (
          <ul className="flex flex-col gap-1 text-12.5 text-muted">
            {leftOutWords(card.leftOut).map((words) => (
              <li key={words}>{words}.</li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

/** What happens to the original, at the card's foot. */
function KeptWords({ card, job, wentBack }: { card: Card; job: JobSummary; wentBack: boolean }) {
  if (wentBack) return "The original is back where it was.";
  if (card.keptUntil) {
    return (
      <>
        The original is kept until <span className="text-fg">{fullDay(card.keptUntil)}</span>, then
        deleted.
      </>
    );
  }
  if (card.keptAway) return "The original is still kept: its drive isn't connected now.";
  if (job.to === "folder") return "The original stays where it was: this is its smaller copy.";
  if (job.originals === "keep") return "The original was kept 7 days, then deleted.";
  return "The original was deleted once this copy passed every check.";
}
