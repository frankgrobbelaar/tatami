import { Check, EllipsisVertical } from "lucide-react";
import { DropdownMenu } from "radix-ui";
import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

const CARD =
  "z-60 flex min-w-44 flex-col rounded-card border border-panel-edge bg-panel p-1.5 text-13.5 shadow-card";

/** A row's "More" menu: its ⋮ button, and what it can do, listed beside it in a card. Radix's
 * dropdown menu, so the arrow keys move through it and Escape closes it. It opens above a card.
 * `Menu` opens the same card from a button of the screen's own, and `MenuChoices` and
 * `MenuChoice` make one choice from a few in it. */
export function RowMenu({
  label,
  children,
  className,
}: {
  label: string;
  children: ReactNode;
  /** For its button: `outline-offset-[-2px]` keeps its focus ring inside a list that scrolls. */
  className?: string;
}) {
  return (
    <DropdownMenu.Root>
      <DropdownMenu.Trigger
        aria-label={label}
        className={cn(
          "press inline-flex size-8.5 shrink-0 cursor-pointer items-center justify-center rounded-full text-muted hover:text-fg",
          className,
        )}
      >
        <EllipsisVertical size={16} aria-hidden="true" />
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content align="end" sideOffset={4} className={CARD}>
          {children}
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  );
}

/** A menu opened from a button of the screen's own (`trigger`, "Add folders or files", a choice's
 * pill), its card under it. */
export function Menu(props: {
  trigger: ReactNode;
  children: ReactNode;
  align?: "start" | "center" | "end";
  className?: string;
}) {
  return (
    <DropdownMenu.Root>
      <DropdownMenu.Trigger asChild>{props.trigger}</DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content
          align={props.align ?? "start"}
          sideOffset={6}
          className={cn(CARD, props.className)}
        >
          {props.children}
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  );
}

/** The choices in a menu, one of them chosen. */
export function MenuChoices<T extends string>(props: {
  value: T;
  onChange: (value: T) => void;
  label: string;
  children: ReactNode;
}) {
  return (
    <DropdownMenu.RadioGroup
      aria-label={props.label}
      value={props.value}
      onValueChange={(value) => props.onChange(value as T)}
      className="flex flex-col"
    >
      {props.children}
    </DropdownMenu.RadioGroup>
  );
}

/** One choice in a menu: its name, what it does under it, and a tick when it's the one chosen. */
export function MenuChoice(props: {
  value: string;
  label: string;
  text: ReactNode;
  disabled?: boolean;
}) {
  return (
    <DropdownMenu.RadioItem
      value={props.value}
      disabled={props.disabled}
      className="flex cursor-pointer gap-2.5 rounded-field px-3 py-2 outline-none data-disabled:cursor-default data-disabled:opacity-50 data-highlighted:bg-raised"
    >
      <span className="flex h-[1lh] w-4 shrink-0 items-center text-accent-fg">
        <DropdownMenu.ItemIndicator>
          <Check size={16} strokeWidth={2.4} aria-hidden="true" />
        </DropdownMenu.ItemIndicator>
      </span>
      <span className="flex min-w-0 flex-col gap-px">
        <span className="font-semibold text-fg">{props.label}</span>
        <span className="text-12.5 text-muted">{props.text}</span>
      </span>
    </DropdownMenu.RadioItem>
  );
}

/** One thing a menu does. */
export function MenuItem(props: { onSelect: () => void; children: ReactNode }) {
  return (
    <DropdownMenu.Item
      onSelect={props.onSelect}
      className="cursor-pointer rounded-field px-3 py-2 font-medium text-soft outline-none data-highlighted:bg-raised data-highlighted:text-fg"
    >
      {props.children}
    </DropdownMenu.Item>
  );
}

/** A line between a menu's groups of things. */
export function MenuSeparator() {
  return <DropdownMenu.Separator className="mx-2 my-1 h-px bg-rule" />;
}
