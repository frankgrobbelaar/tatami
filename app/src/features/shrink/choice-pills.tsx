import { ChevronDown, Cpu } from "lucide-react";
import type { ComponentProps } from "react";
import { Menu, MenuChoice, MenuChoices } from "@/components/ui/menu";
import type { Choices, Plan } from "@/lib/engine";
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
 * subtitles, which keeps them all (its only choice, said in its menu). The PC's own way of making
 * the copies sits at the row's end.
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
      <Menu trigger={<Pill label="Sound and subtitles" value="Keep all" />} className="w-80">
        <MenuChoices label="Sound and subtitles" value="all" onChange={() => undefined}>
          <MenuChoice
            value="all"
            label="Keep all"
            text="Every sound track, subtitle and chapter is kept, as it is."
          />
        </MenuChoices>
      </Menu>
      {props.plan?.encoder && <Encoder encoder={props.plan.encoder} />}
    </div>
  );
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
