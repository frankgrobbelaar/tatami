import { RadioGroup } from "radix-ui";
import type { ReactNode } from "react";
import { Panel } from "@/components/panel";
import { Problem } from "@/components/problem";
import { Button } from "@/components/ui/button";
import { Segmented } from "@/components/ui/segmented";
import { pickFolder } from "@/lib/dialogs";
import type { Choices } from "@/lib/engine";
import { cn } from "@/lib/utils";
import type { Choose } from "./chosen";

const ORIGINALS = [
  { value: "keep", label: "Keep them 7 days" },
  { value: "delete", label: "Delete once checked" },
] as const;

/** What happens to the originals, in a sentence, as the choice under Replace says. */
const REPLACING = {
  keep: "Each original is kept 7 days once its smaller copy has passed every check, so it can be put back. Its room comes back after that.",
  delete:
    "Each original goes once its smaller copy has passed every check, so a drive needs room for one video at a time.",
};

/**
 * Shrink's To: replace the originals (kept 7 days, or deleted once checked), or save the smaller
 * copies to a new folder, in a card each, the chosen one raised in the accent's edge. A click
 * anywhere on a card chooses it; the arrow keys move between the two.
 */
export function ToPanel(props: {
  choices: Choices;
  choose: Choose;
  problem: string | null;
  className?: string;
}) {
  const { choices, choose } = props;
  return (
    <Panel aria-labelledby="to-heading" className={cn("flex min-h-0 flex-col", props.className)}>
      <h2 id="to-heading" className="px-4.5 pt-3.5 pb-2.5 font-semibold text-15">
        To
      </h2>
      <RadioGroup.Root
        aria-labelledby="to-heading"
        value={choices.to}
        onValueChange={(to) => choose({ to: to as Choices["to"] })}
        className="flex flex-col gap-2.5 px-3.5"
      >
        <ToCard
          value="replace"
          chosen={choices.to === "replace"}
          label="Replace the originals"
          text={REPLACING[choices.originals]}
          onChoose={() => choose({ to: "replace" })}
          options={
            <Segmented
              label="What happens to the originals"
              value={choices.originals}
              options={ORIGINALS}
              onChange={(originals) => choose({ originals })}
            />
          }
        />
        <ToCard
          value="folder"
          chosen={choices.to === "folder"}
          label="Save to a new folder"
          text="The same folders and names, in a folder you choose. The originals stay where they are."
          onChoose={() => choose({ to: "folder" })}
          after={<FolderChooser folder={choices.folder} choose={choose} />}
        />
      </RadioGroup.Root>
      {props.problem && (
        <Problem role="alert" className="px-4.5 pt-2.5 text-13">
          {props.problem}
        </Problem>
      )}
      <p className="mt-auto px-4.5 pt-2.5 pb-3.5 text-12.5 text-faint">
        Names and dates stay the same, so media server apps keep their place.
      </p>
    </Panel>
  );
}

/** One way, as a card: its round choice and name, its options while chosen, and what it does. */
function ToCard(props: {
  value: Choices["to"];
  chosen: boolean;
  label: string;
  text: string;
  onChoose: () => void;
  /** Shown while it's chosen, between its name and what it does. */
  options?: ReactNode;
  /** Shown while it's chosen, under what it does. */
  after?: ReactNode;
}) {
  const text = `to-${props.value}-text`;
  return (
    // biome-ignore lint/a11y/useKeyWithClickEvents lint/a11y/noStaticElementInteractions: a click anywhere on the card chooses it, and the keyboard has its round button
    <div
      onClick={(event) => {
        // The round button and the card's own buttons answer for themselves.
        if (!props.chosen && !(event.target as Element).closest("button")) props.onChoose();
      }}
      className={cn(
        "rounded-card border-[1.5px] px-4 py-3.5",
        props.chosen ? "border-accent bg-raised" : "cursor-pointer border-panel-edge",
      )}
    >
      <RadioGroup.Item
        value={props.value}
        aria-describedby={text}
        className="flex cursor-pointer items-center gap-2.5 rounded-field text-left font-semibold text-15"
      >
        <span
          aria-hidden="true"
          className={cn(
            "inline-flex size-4.5 shrink-0 items-center justify-center rounded-full",
            props.chosen ? "border-2 border-accent" : "border-[1.5px] border-wait",
          )}
        >
          <RadioGroup.Indicator forceMount asChild>
            <span
              className={cn(
                "size-2 rounded-full bg-accent transition-transform duration-200 ease-tatami",
                props.chosen ? "scale-100" : "scale-0",
              )}
            />
          </RadioGroup.Indicator>
        </span>
        {props.label}
      </RadioGroup.Item>
      {props.chosen && props.options && (
        <div className="mt-3 ml-7 animate-fade-in">{props.options}</div>
      )}
      <p id={text} className="mt-2.5 ml-7 text-13 text-muted">
        {props.text}
      </p>
      {props.chosen && props.after && (
        <div className="mt-2.5 ml-7 animate-fade-in">{props.after}</div>
      )}
    </div>
  );
}

/** Where the copies go: the folder chosen, and a button to choose it. */
function FolderChooser({ folder, choose }: { folder: string | null; choose: Choose }) {
  async function pick() {
    const picked = await pickFolder("Choose where the smaller copies go").catch(() => null);
    if (picked) choose({ folder: picked });
  }
  return (
    <div className="flex items-center gap-2.5">
      <span
        className={cn(
          "min-w-0 flex-1 truncate rounded-field border border-field-edge bg-field px-3 py-1.75 text-13",
          folder ? "font-mono text-fg" : "text-muted",
        )}
        title={folder ?? undefined}
      >
        {folder ?? "No folder chosen yet"}
      </span>
      <Button size="sm" onClick={pick}>
        {folder ? "Change…" : "Choose…"}
      </Button>
    </div>
  );
}
