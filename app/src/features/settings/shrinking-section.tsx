import { useId, useState } from "react";
import { EngineProblem } from "@/components/engine-problem";
import { Problem } from "@/components/problem";
import { Loading, PanelSkeleton } from "@/components/skeleton";
import { cardWork } from "@/components/this-pc";
import { Toggle } from "@/components/toggle";
import { Button } from "@/components/ui/button";
import { NativeSelect } from "@/components/ui/native-select";
import { Segmented } from "@/components/ui/segmented";
import {
  type Pc,
  type Settings,
  type Tool,
  useChangeSettings,
  useDownloadTool,
  usePc,
  useSettings,
  useTools,
} from "@/lib/engine";
import { bytes } from "@/lib/figures";
import { cn } from "@/lib/utils";
import { ROW, Row, Rows, Section } from "./panel";
import { TimeField } from "./time-field";

/** The least savings offered, in percent; one kept that isn't among them is offered too. */
const SAVINGS = [5, 10, 15, 20, 25, 30];

const QUALITIES: { value: Settings["quality"]; label: string; note: string }[] = [
  {
    value: "same",
    label: "Looks the same",
    note: "The smallest copy VMAF scores as looking the same, at its worst moments too.",
  },
  {
    value: "closer",
    label: "Even closer",
    note: "A copy VMAF scores closer still to the original, at its worst moments too: a little bigger.",
  },
  {
    value: "smaller",
    label: "Smaller",
    note: "A smaller copy, which VMAF lets look a little softer at its worst moments.",
  },
];

/**
 * Settings › Shrinking: what every job starts with (Shrink can change them for a job). What does
 * the work follows the PC check: on a PC whose graphics can't make HEVC 10-bit, the processor
 * does it, so the graphics card and HEVC can't be chosen, and the rows say why. Last, Whisper
 * naming sound tracks that don't say their language.
 */
export function ShrinkingSection() {
  const settings = useSettings();
  const pc = usePc();
  const changes = useChangeSettings();
  const [wrongTime, setWrongTime] = useState<string | null>(null);
  const ids = useId();
  const stored = settings.data;
  const card = cardWork(pc.data);
  // A PC whose graphics can't make HEVC 10-bit has the processor do the work, making AV1.
  const worker = card.hevc === false ? "processor" : stored?.worker;
  const format = worker === "processor" ? "av1" : stored?.format;
  const change = changes.change;
  return (
    <Section
      title="Shrinking"
      beside="What every job starts with. Shrink can change them for a job."
    >
      <EngineProblem queries={[settings, pc]} />
      {!stored ? (
        <Loading label="Loading Shrinking" queries={[settings]}>
          <PanelSkeleton rows={8} />
        </Loading>
      ) : (
        <Rows>
          <Row label="What does the work" note={workNote(pc.data, card)} noteId={`${ids}-work`}>
            <Segmented
              label="What does the work"
              describedBy={`${ids}-work`}
              value={worker ?? "card"}
              options={[
                { value: "card", label: "Graphics card", disabled: card.hevc === false },
                { value: "processor", label: "Processor" },
              ]}
              onChange={(picked) => change({ worker: picked })}
            />
          </Row>
          <Row
            label="Nights"
            note="The hours Start tonight may work in."
            noteId={`${ids}-nights`}
            problem={
              wrongTime !== null && (
                <Problem role="alert" className="text-12.5">
                  “{wrongTime}” isn't a time Tatami can read. Write it as 23:00.
                </Problem>
              )
            }
          >
            <fieldset
              aria-label="Nights"
              aria-describedby={`${ids}-nights`}
              className="flex shrink-0 items-center gap-2 text-13 text-muted"
            >
              <TimeField
                label="Nights start at"
                value={stored.nightStart}
                onChange={(time) => change({ nightStart: time })}
                onWrong={setWrongTime}
              />
              <span aria-hidden="true">to</span>
              <TimeField
                label="Nights end at"
                value={stored.nightEnd}
                onChange={(time) => change({ nightEnd: time })}
                onWrong={setWrongTime}
              />
            </fieldset>
          </Row>
          <Toggle
            className={ROW}
            label="Keep the PC awake"
            text="Till the night ends, then it sleeps as it usually would."
            checked={stored.keepAwake}
            onChange={(on) => change({ keepAwake: on })}
          />
          <Toggle
            className={ROW}
            label="Low priority"
            text="Other programs come first, so the PC stays quick to use."
            checked={stored.lowPriority}
            onChange={(on) => change({ lowPriority: on })}
          />
          <Row
            label="The least saving worth it"
            note="A video that would save less is left alone, with the reason."
            labelFor={`${ids}-saving`}
            noteId={`${ids}-saving-note`}
          >
            <NativeSelect
              id={`${ids}-saving`}
              aria-describedby={`${ids}-saving-note`}
              value={stored.leastSaving}
              onChange={(event) => change({ leastSaving: Number(event.target.value) })}
              className="font-mono text-14"
            >
              {savings(stored.leastSaving).map((percent) => (
                <option key={percent} value={percent}>
                  {percent}%
                </option>
              ))}
            </NativeSelect>
          </Row>
          <Row
            label="Replaced originals"
            note="What Replace the originals starts with. A kept one can be put back."
            noteId={`${ids}-originals`}
          >
            <Segmented
              label="Replaced originals"
              describedBy={`${ids}-originals`}
              value={stored.originals}
              options={[
                { value: "keep", label: "Keep them 7 days" },
                { value: "delete", label: "Delete once checked" },
              ]}
              onChange={(picked) => change({ originals: picked })}
            />
          </Row>
          <Row
            label="Quality"
            note={QUALITIES.find((each) => each.value === stored.quality)?.note}
            labelFor={`${ids}-quality`}
            noteId={`${ids}-quality-note`}
          >
            <NativeSelect
              id={`${ids}-quality`}
              aria-describedby={`${ids}-quality-note`}
              value={stored.quality}
              onChange={(event) => change({ quality: event.target.value as Settings["quality"] })}
              className="font-semibold text-13.5"
            >
              {QUALITIES.map((quality) => (
                <option key={quality.value} value={quality.value}>
                  {quality.label}
                </option>
              ))}
            </NativeSelect>
          </Row>
          <Row label="Format" note={formatNote(worker, card)} noteId={`${ids}-format`}>
            <Segmented
              label="Format"
              describedBy={`${ids}-format`}
              value={format ?? "hevc"}
              options={[
                { value: "hevc", label: "HEVC", disabled: worker === "processor" },
                { value: "av1", label: "Smallest (AV1)" },
              ]}
              onChange={(picked) => change({ format: picked })}
            />
          </Row>
          <NameLanguages on={stored.nameLanguages} change={change} />
        </Rows>
      )}
      {changes.error && (
        <Problem role="alert" className="text-13">
          Tatami couldn't keep that: {changes.error.message}
        </Problem>
      )}
    </Section>
  );
}

const WHISPER = "whisper-small";

/**
 * Whisper naming the sound tracks that don't say their language, for Only these languages: off
 * till it's turned on, which fetches it (once). Under it, where Whisper's download stands, with
 * Get it or Try again when it isn't here.
 */
function NameLanguages(props: { on: boolean; change: (wanted: Partial<Settings>) => void }) {
  const tools = useTools();
  const download = useDownloadTool();
  const whisper = tools.data?.find((tool) => tool.id === WHISPER);
  const away = whisper !== undefined && (whisper.state === "missing" || whisper.state === "failed");
  function get() {
    download.mutate({ path: `/tools/${WHISPER}/download` });
  }
  function turn(on: boolean) {
    props.change({ nameLanguages: on });
    if (on && away) get();
  }
  return (
    <div className={cn(ROW, "flex flex-col gap-1.5")}>
      <Toggle
        label="Name sound tracks that have no language"
        text="For Only these languages: Whisper listens to a little of each such track on this PC and names its language. It downloads once."
        checked={props.on}
        onChange={turn}
      />
      {whisper && (
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
          <span className="font-mono text-12 text-faint">
            Whisper small, {bytes(whisper.size)}
            {whisperState(whisper, props.on)}
          </span>
          {props.on && away && (
            <Button size="sm" disabled={download.isPending} onClick={get}>
              {whisper.state === "failed" ? "Try again" : "Get it"}
            </Button>
          )}
        </div>
      )}
      {whisper?.state === "failed" && whisper.problem && (
        <Problem role="alert" className="text-12.5">
          {whisper.problem}
        </Problem>
      )}
    </div>
  );
}

/** Where Whisper's download stands: ", here", ", downloading: 42%". */
function whisperState(whisper: Tool, on: boolean): string {
  switch (whisper.state) {
    case "ready":
      return ", here";
    case "downloading":
    case "unpacking":
      return `, downloading: ${Math.round((whisper.done / Math.max(whisper.size, 1)) * 100)}%`;
    case "failed":
      return ", didn't download";
    default:
      return on ? ", not downloaded yet" : ", downloaded once this is on";
  }
}

function savings(kept: number): number[] {
  return SAVINGS.includes(kept) ? SAVINGS : [...SAVINGS, kept].sort((a, b) => a - b);
}

type CardWork = ReturnType<typeof cardWork>;

/** What does the work, as the PC check found it. */
function workNote(pc: Pc | undefined, card: CardWork): string {
  if (card.hevc) return `${card.name}, found by the PC check. The processor is much slower.`;
  if (pc && !pc.card) return "No graphics card here, so the processor does the work, more slowly.";
  if (card.hevc === false) {
    return `The ${card.name ?? "graphics card"} can't make HEVC 10-bit, so the processor does the work, more slowly.`;
  }
  return "The PC check hasn't tried this PC's graphics card yet. The processor is much slower.";
}

/** What each format means on this PC. */
function formatNote(worker: Settings["worker"] | undefined, card: CardWork): string {
  if (worker === "processor") {
    return "HEVC needs the graphics card, so the processor makes AV1: smaller, but hours a film.";
  }
  if (card.av1)
    return "HEVC plays everywhere. AV1 is smaller, and this PC's graphics card makes it too.";
  if (card.av1 === false) {
    return "HEVC plays everywhere. AV1 is smaller, but this PC makes it on the processor: hours a film.";
  }
  return "HEVC plays everywhere. AV1 is smaller, and slower to make.";
}
