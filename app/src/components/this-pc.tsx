import type { ReactNode } from "react";
import { Problem } from "@/components/problem";
import { ProgressBar } from "@/components/progress-bar";
import { type Status, StatusMark } from "@/components/status-mark";
import type { Encoder, Pc } from "@/lib/engine";
import { aboutTime } from "@/lib/format";
import { cn } from "@/lib/utils";

/**
 * This PC as Tatami found it, for Setup's last step and Settings › This PC (the Settings board's
 * This PC section): each way it can shrink a video, whether it works here and how long an hour of
 * 1080p takes, and a test of it under way. One part for both, so they always say the same.
 */

/** The graphics makers Tatami knows, by the end of ffmpeg's name for their encoders. */
const MAKERS = {
  nvenc: { maker: "nvidia", name: "NVIDIA", short: "NVENC" },
  amf: { maker: "amd", name: "AMD", short: "AMF" },
  qsv: { maker: "intel", name: "Intel", short: "Quick Sync" },
} as const;

type Maker = (typeof MAKERS)[keyof typeof MAKERS];

function makerOf(encoder: Encoder): Maker | null {
  const end = encoder.name.split("_").at(-1);
  return end && end in MAKERS ? MAKERS[end as keyof typeof MAKERS] : null;
}

/** An hour of video: a way that takes longer than this makes copies slowly. */
const HOUR = 3600;

/**
 * What this PC can do, as the rest of Tatami asks it: whether a graphics card here makes HEVC
 * 10-bit (null before this PC is checked), its name, and whether one makes AV1 too.
 */
export function cardWork(pc: Pc | undefined): {
  hevc: boolean | null;
  av1: boolean | null;
  name: string | null;
} {
  const onCard = (pc?.encoders ?? []).filter((each) => each.place === "card");
  const can = (format: Encoder["format"]) => {
    const ways = onCard.filter((each) => each.format === format);
    if (ways.some((each) => each.works === true)) return true;
    if (pc && !pc.card) return false; // no card to make it on
    return ways.length > 0 && ways.every((each) => each.works === false) ? false : null;
  };
  const working = onCard.find((each) => each.format === "hevc" && each.works === true);
  const own = working && pc?.card && makerOf(working)?.maker === pc.card.maker;
  return {
    hevc: can("hevc"),
    av1: can("av1"),
    name: working ? (own ? (pc?.card?.name ?? null) : working.label) : (pc?.card?.name ?? null),
  };
}

/** The ways this PC is shown by: its card's own maker's (each format), any other that works,
 * and the processor's, in the order they're tried. */
function shown(pc: Pc): Encoder[] {
  const own = pc.card?.maker;
  return pc.encoders.filter(
    (each) => each.place === "processor" || makerOf(each)?.maker === own || each.works === true,
  );
}

/**
 * Every way this PC can shrink a video, a row each, its shape saying how it went (done, not
 * here, a problem, or not tested yet), with how long an hour of 1080p takes and what that's
 * measured on; then the makers looked for and not found. Rows of a panel: the caller holds them.
 */
export function PcRows({ pc }: { pc: Pc }) {
  const rows = shown(pc);
  const hevcOnCard = rows.some((each) => each.place === "card" && each.format === "hevc");
  const card = cardWork(pc);
  return (
    <>
      <ul aria-label="What this PC can do" className="flex flex-col">
        {!hevcOnCard && <NoCardRow pc={pc} />}
        {rows.map((encoder) => (
          <EncoderRow key={encoder.name} encoder={encoder} pc={pc} processorDoesIt={!card.hevc} />
        ))}
      </ul>
      {pc.checkedAt && <LookedFor pc={pc} />}
    </>
  );
}

const ROW = "flex items-center gap-3.5 border-rule border-t px-4.5 py-3.25 first:border-t-0";

/** HEVC on a card, where there's no card here that Tatami knows the encoder of. */
function NoCardRow({ pc }: { pc: Pc }) {
  return (
    <li className={ROW}>
      <StatusMark status="planned" className="size-3" />
      <Words
        name="HEVC 10-bit on the graphics card"
        what={pc.card ? pc.card.name : "No graphics card found"}
      />
      <State status={pc.card ? "Not on this card" : "Not on this PC"} quiet />
    </li>
  );
}

function EncoderRow(props: { encoder: Encoder; pc: Pc; processorDoesIt: boolean }) {
  const { encoder, pc } = props;
  const maker = makerOf(encoder);
  const own = maker !== null && maker.maker === pc.card?.maker;
  const missing = encoder.works === false && encoder.place === "card" && encoder.format === "av1";
  const failed = encoder.works === false && !missing;
  const status: Status = encoder.works ? "done" : failed ? "problem" : "planned";
  const name =
    encoder.place === "processor"
      ? "AV1 on the processor"
      : encoder.format === "hevc"
        ? "HEVC 10-bit on the graphics card"
        : "AV1 on the graphics card";
  const cores = pc.cores ? `all ${pc.cores} cores` : "all its cores";
  const what = missing
    ? "Newer cards have it. This one doesn't."
    : encoder.place === "processor"
      ? `SVT-AV1, on ${cores} · ${props.processorDoesIt ? "what shrinks every video here" : "the slow way, for Smallest"}`
      : own && pc.card
        ? `${pc.card.name} · ${maker.short}`
        : encoder.label;
  const said = maker?.short ?? "SVT-AV1";
  return (
    <li className={cn(ROW, failed && encoder.problem && "items-start")}>
      <span className={cn("flex shrink-0", failed && encoder.problem && "h-[1lh] items-center")}>
        <StatusMark status={status} className="size-3" />
      </span>
      <Words name={name} what={what}>
        {failed && encoder.problem && (
          <Problem className="mt-1.5 text-12.5">
            {said} said:{" "}
            <span className="font-mono text-12 [overflow-wrap:anywhere]">{encoder.problem}</span>
          </Problem>
        )}
      </Words>
      {encoder.works === true ? (
        <Works encoder={encoder} />
      ) : encoder.works === null ? (
        <State status="Not tested yet" quiet />
      ) : (
        <State status={missing ? "Not on this card" : "Didn't start"} quiet={missing} />
      )}
    </li>
  );
}

function Words(props: { name: string; what: string; children?: ReactNode }) {
  return (
    <div className="flex min-w-0 flex-1 flex-col gap-px">
      <span className="font-semibold">{props.name}</span>
      <span className="text-12.5 text-muted">{props.what}</span>
      {props.children}
    </div>
  );
}

function State({ status, quiet = false }: { status: string; quiet?: boolean }) {
  return (
    <span
      className={cn(
        "shrink-0 text-right text-13.5",
        quiet ? "font-medium text-muted" : "font-semibold text-fg",
      )}
    >
      {status}
    </span>
  );
}

/** A way that works: how quickly, an hour of 1080p's time here, and what that's measured on. */
function Works({ encoder }: { encoder: Encoder }) {
  const hour = encoder.hourOf1080p;
  const slow = (hour ?? (encoder.place === "processor" ? Number.POSITIVE_INFINITY : 0)) > HOUR;
  const time = hour === null ? null : aboutTime(hour);
  const videos = encoder.measuredOn;
  return (
    <span className="flex shrink-0 flex-col items-end gap-px text-right">
      <span className="font-semibold text-13.5 text-accent-fg">
        {slow ? "Works, slowly" : "Works"}
      </span>
      {time && (
        <span className="text-13 text-soft">
          An hour of 1080p in {time.word} <span className="font-mono text-fg">{time.time}</span>
        </span>
      )}
      <span className="text-12 text-faint">
        {time === null ? (
          "Not timed yet"
        ) : videos > 0 ? (
          <>
            Measured on <span className="font-mono">{videos}</span>{" "}
            {videos === 1 ? "video" : "videos"}
          </>
        ) : (
          "A guess until a first video is done"
        )}
      </span>
    </span>
  );
}

/** The makers looked for that aren't here: "Also looked for AMD and Intel graphics: none on this
 * PC." */
function LookedFor({ pc }: { pc: Pc }) {
  const own = pc.card?.maker;
  const makers = Object.values(MAKERS).filter(
    (maker) =>
      maker.maker !== own &&
      !pc.encoders.some((each) => makerOf(each)?.maker === maker.maker && each.works === true),
  );
  if (makers.length === 0) return null;
  const owned = Object.values(MAKERS).some((maker) => maker.maker === own);
  return (
    <p className="border-rule border-t px-4.5 py-2.5 text-12.5 text-faint">
      {owned ? "Also looked for" : "Looked for"} {listed(makers.map((maker) => maker.name))}{" "}
      graphics: none on this PC.
    </p>
  );
}

/** "NVIDIA, AMD and Intel". */
function listed(names: string[]): string {
  return names.length < 2
    ? (names[0] ?? "")
    : `${names.slice(0, -1).join(", ")} and ${names.at(-1)}`;
}

/**
 * A test of this PC under way: what it's doing and how far it has got, on the shared bar, which
 * glides to each figure the engine reports. Trying each way comes first, then timing what works
 * (a check while a job has the card only tries).
 */
export function PcTesting({ pc, className }: { pc: Pc; className?: string }) {
  const checking = pc.checking;
  const part = checking && checking.total > 0 ? Math.min(1, checking.done / checking.total) : 0;
  const share = !pc.timing ? part : checking?.step === "timing" ? 0.5 + part / 2 : part / 2;
  const percent = Math.round(share * 100);
  const at = checking ? `${Math.min(checking.done + 1, checking.total)} of ${checking.total}` : "";
  const doing = !checking
    ? "Starting the test"
    : checking.step === "encoders"
      ? `Trying what this PC can do · ${at}`
      : `Timing what works · ${at}`;
  return (
    <div
      role="status"
      aria-label="Testing this PC"
      className={cn("flex flex-col gap-2.5 px-4.5 py-3.5", className)}
    >
      <div className="flex items-center gap-3.5">
        <StatusMark status="working" className="size-3" />
        <span className="flex min-w-0 flex-1 flex-col gap-px">
          <span className="font-semibold">Testing this PC</span>
          <span className="text-12.5 text-muted">{doing}</span>
        </span>
        <span className="shrink-0 font-mono text-12 text-muted">{percent}%</span>
      </div>
      <ProgressBar value={percent} label="Testing this PC" />
    </div>
  );
}
