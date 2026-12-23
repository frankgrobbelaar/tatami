import { ChevronDown, Cpu } from "lucide-react";
import { type ComponentProps, useRef } from "react";
import {
  Menu,
  MenuChoice,
  MenuChoices,
  MenuHeading,
  MenuSeparator,
  MenuTick,
} from "@/components/ui/menu";
import type { Choices, Plan, Spoken } from "@/lib/engine";
import { cn } from "@/lib/utils";
import type { Choose } from "./chosen";

const QUALITY = [
  {
    value: "same",
    label: "Looks the same",
    text: "The smallest copy that looks the same, at its worst moments too.",
  },
  {
    value: "closer",
    label: "Even closer",
    text: "A little bigger, for a copy closer still to the original.",
  },
  {
    value: "smaller",
    label: "Smaller",
    text: "Smaller again: the hardest moments may look a little softer.",
  },
] as const;

const FORMAT = [
  { value: "hevc", label: "HEVC", text: "Plays everywhere." },
  {
    value: "av1",
    label: "Smallest (AV1)",
    text: "Smaller, but slower to make: the time below follows.",
  },
] as const;

const SOUND = [
  {
    value: "all",
    label: "Keep all",
    text: "Every sound track, subtitle and chapter is kept, as it is.",
  },
  {
    value: "only",
    label: "Only these languages",
    text: "Sound and subtitles in other languages are left out, to save more. A copy is never silent.",
  },
] as const;

/** A choice as a pill: its name, what's chosen, and the arrow that opens its menu. */
function Pill({
  label,
  value,
  className,
  ...props
}: ComponentProps<"button"> & { label: string; value: string }) {
  return (
    <button
      type="button"
      {...props}
      className={cn(
        "press inline-flex h-10 cursor-pointer items-center gap-2 rounded-full border border-field-edge bg-field pr-3.5 pl-4 text-13.5",
        className,
      )}
    >
      <span className="text-muted">{label}</span>
      <span className="font-semibold">{value}</span>
      <ChevronDown size={14} strokeWidth={2} aria-hidden="true" className="text-muted" />
    </button>
  );
}

/**
 * The choices under From and To, as pills that open a menu each: Quality, Format, and Sound and
 * subtitles (keep all, or only some languages). The PC's own way of making the copies sits at the
 * row's end.
 */
export function ChoicePills(props: { choices: Choices; choose: Choose; plan: Plan | undefined }) {
  const { choices, choose } = props;
  const processor = props.plan?.encoder?.place === "processor";
  const quality = QUALITY.find((option) => option.value === choices.quality) ?? QUALITY[0];
  const format = FORMAT.find((option) => option.value === choices.format) ?? FORMAT[0];
  return (
    <div className="flex animate-fade-up flex-wrap items-center gap-2.5">
      <Menu trigger={<Pill label="Quality" value={quality.label} />} className="w-80">
        <MenuChoices
          label="Quality"
          value={choices.quality}
          onChange={(value) => choose({ quality: value })}
        >
          {QUALITY.map((option) => (
            <MenuChoice key={option.value} {...option} />
          ))}
        </MenuChoices>
      </Menu>
      <Menu trigger={<Pill label="Format" value={format.label} />} className="w-80">
        <MenuChoices
          label="Format"
          value={choices.format}
          onChange={(value) => choose({ format: value })}
        >
          {FORMAT.map((option) => (
            <MenuChoice
              key={option.value}
              {...option}
              text={
                option.value === "hevc" && processor
                  ? "This PC makes the copies on its processor, which makes AV1 only."
                  : option.text
              }
              disabled={option.value === "hevc" && processor}
            />
          ))}
        </MenuChoices>
      </Menu>
      <SoundMenu choices={choices} choose={choose} plan={props.plan} />
      {props.plan?.encoder && <Encoder encoder={props.plan.encoder} />}
    </div>
  );
}

/**
 * Sound and subtitles: keep every track, or only those in the languages ticked, from the languages
 * the ticked videos have (each with how many of them have it). The first time, Windows' own
 * language is ticked, and the last ticked can't be taken away. Tracks that don't say their
 * language are always kept (Whisper names sound ones, when Settings › Shrinking has it on).
 */
function SoundMenu(props: { choices: Choices; choose: Choose; plan: Plan | undefined }) {
  const { choices, choose } = props;
  const chosen = choices.languages;
  const listed = props.plan?.languages ?? [];
  // What was ticked last, while Shrink is open: Keep all and back finds it again.
  const last = useRef<string[] | null>(null);
  const names = new Map(listed.map((each) => [each.code, each.name]));
  function pick(way: "all" | "only") {
    if (way === "all" && chosen !== null) {
      last.current = chosen;
      choose({ languages: null });
    } else if (way === "only" && chosen === null) {
      choose({ languages: last.current ?? [windowsLanguage()] });
    }
  }
  function tick(code: string, on: boolean) {
    if (chosen === null) return;
    const next = on ? [...chosen, code] : chosen.filter((each) => each !== code);
    if (next.length > 0) choose({ languages: next });
  }
  const rows = withChosen(listed, chosen ?? []);
  return (
    <Menu
      trigger={<Pill label="Sound and subtitles" value={pillWords(chosen, names)} />}
      className="w-80"
    >
      <MenuChoices
        label="Sound and subtitles"
        value={chosen === null ? "all" : "only"}
        onChange={pick}
      >
        {SOUND.map((option) => (
          <MenuChoice key={option.value} {...option} stays={option.value === "only"} />
        ))}
      </MenuChoices>
      {chosen !== null && (
        <div className="flex animate-fade-in flex-col">
          <MenuSeparator />
          <MenuHeading>Keep</MenuHeading>
          <div className="flex max-h-60 flex-col overflow-y-auto">
            {rows.map((row) =>
              row.code === null ? (
                <MenuTick
                  key="none"
                  label={row.name}
                  note="Always kept"
                  checked
                  disabled
                  onChange={() => undefined}
                />
              ) : (
                <MenuTick
                  key={row.code}
                  label={row.name}
                  note={videosWords(row.videos)}
                  checked={chosen.includes(row.code)}
                  disabled={chosen.length === 1 && chosen.includes(row.code)}
                  onChange={(on) => row.code !== null && tick(row.code, on)}
                />
              ),
            )}
          </div>
        </div>
      )}
    </Menu>
  );
}

/** The languages the plan lists, with any chosen that it doesn't (none of the ticked videos has
 * it), before "No language". */
function withChosen(listed: Spoken[], chosen: string[]): Spoken[] {
  const known = new Set(listed.map((each) => each.code));
  const missing = chosen
    .filter((code) => !known.has(code))
    .map((code) => ({ code, name: code.toUpperCase(), videos: 0 }));
  const languages = listed.filter((each) => each.code !== null);
  return [...languages, ...missing, ...listed.filter((each) => each.code === null)];
}

/** What the pill says is kept: "Keep all", "English, Japanese" or "English + 2". */
export function pillWords(chosen: string[] | null, names: Map<string | null, string>): string {
  if (chosen === null) return "Keep all";
  const named = chosen.map((code) => names.get(code) ?? code.toUpperCase());
  return named.length <= 2 ? named.join(", ") : `${named[0]} + ${named.length - 1}`;
}

function videosWords(count: number): string {
  if (count === 0) return "none of these";
  return `${count.toLocaleString("en-GB")} ${count === 1 ? "video" : "videos"}`;
}

/** Windows' own language, as two letters ("en"): what Only these languages keeps first. */
function windowsLanguage(): string {
  return (navigator.language || "en").split("-")[0]?.toLowerCase() || "en";
}

/** What makes the copies on this PC: "Using the graphics card · NVIDIA GeForce GTX 1660 Super". */
function Encoder({ encoder }: { encoder: NonNullable<Plan["encoder"]> }) {
  return (
    <p className="ml-auto flex min-w-0 items-center gap-2.5 text-13">
      <Cpu size={16} strokeWidth={1.8} aria-hidden="true" className="shrink-0 text-accent-fg" />
      <span className="text-muted">
        {encoder.place === "card" ? "Using the graphics card" : "Using the processor"}
      </span>
      {encoder.place === "card" && <span className="truncate font-medium">{encoder.label}</span>}
    </p>
  );
}
