import { EllipsisVertical } from "lucide-react";
import { DropdownMenu } from "radix-ui";
import type { ReactNode } from "react";

/** A row's "More" menu: its ⋮ button, and what it can do, listed beside it in a card. Radix's
 * dropdown menu, so the arrow keys move through it and Escape closes it. It opens above a card. */
export function RowMenu({ label, children }: { label: string; children: ReactNode }) {
  return (
    <DropdownMenu.Root>
      <DropdownMenu.Trigger
        aria-label={label}
        className="press inline-flex size-8.5 shrink-0 cursor-pointer items-center justify-center rounded-full text-muted hover:text-fg"
      >
        <EllipsisVertical size={16} aria-hidden="true" />
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content
          align="end"
          sideOffset={4}
          className="z-60 flex min-w-44 flex-col rounded-card border border-panel-edge bg-panel p-1.5 text-13.5 shadow-card"
        >
          {children}
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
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
