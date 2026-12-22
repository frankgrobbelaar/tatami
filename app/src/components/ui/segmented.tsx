import { ToggleGroup } from "radix-ui";
import { cn } from "@/lib/utils";

interface SegmentedProps<T extends string> {
  label: string;
  value: T;
  /** The choices; one that can't be had here is `disabled`, and its row says why. */
  options: readonly { value: T; label: string; disabled?: boolean }[];
  onChange: (value: T) => void;
  /** The note that says what the choice means, by its id. */
  describedBy?: string;
  className?: string;
}

/**
 * One choice from a few, shown side by side in a well (Same as Windows, Light, Dark): the chosen
 * one sits raised in a field. Built on Radix's ToggleGroup, so arrow keys move between the
 * choices. A focused one is lifted over the rest, so the chosen one's field never hides its ring.
 */
export function Segmented<T extends string>({
  label,
  value,
  options,
  onChange,
  describedBy,
  className,
}: SegmentedProps<T>) {
  return (
    <ToggleGroup.Root
      type="single"
      aria-label={label}
      aria-describedby={describedBy}
      value={value}
      onValueChange={(next) => {
        if (next) onChange(next as T); // clicking the chosen one again keeps it chosen
      }}
      className={cn("inline-flex gap-0.5 rounded-full bg-well p-0.75", className)}
    >
      {options.map((option) => (
        <ToggleGroup.Item
          key={option.value}
          value={option.value}
          disabled={option.disabled}
          className="press cursor-pointer whitespace-nowrap rounded-full px-3 py-1.5 font-medium text-13 text-soft focus-visible:z-2 disabled:cursor-not-allowed disabled:opacity-50 data-[state=on]:bg-field data-[state=on]:font-semibold data-[state=on]:text-fg data-[state=on]:shadow-chosen"
        >
          {option.label}
        </ToggleGroup.Item>
      ))}
    </ToggleGroup.Root>
  );
}
