import type { ReactNode } from "react";

interface EmptyStateProps {
  title: string;
  /** What this place is for, in one or two plain sentences. */
  children: ReactNode;
  illustration?: ReactNode;
  /** The one thing to do next. */
  action?: ReactNode;
  note?: ReactNode;
}

/** A place with nothing in it yet: what it's for and the one next step, inside a dashed edge. */
export function EmptyState({ title, children, illustration, action, note }: EmptyStateProps) {
  return (
    <section className="flex animate-fade-up flex-col items-center gap-3 rounded-panel border border-field-edge border-dashed px-5 py-6.5 text-center">
      {illustration}
      <h2 className="font-bold font-display text-18">{title}</h2>
      <p className="max-w-md text-13 text-muted">{children}</p>
      {action}
      {note && <p className="text-12 text-faint">{note}</p>}
    </section>
  );
}

/** The mats of a four-and-a-half-mat room seen from above, four turning round the half mat at its
 * centre in the accent, as the logo draws them: the "nothing here yet" picture. */
export function MatsIllustration() {
  const mat = "rounded-4 border border-panel-edge bg-panel";
  return (
    <div aria-hidden="true" className="grid size-21 grid-cols-3 grid-rows-3 gap-1 p-1.5">
      <span className={`${mat} [grid-column:1/3] [grid-row:1/2]`} />
      <span className={`${mat} [grid-column:3/4] [grid-row:1/3]`} />
      <span className={`${mat} [grid-column:2/4] [grid-row:3/4]`} />
      <span className={`${mat} [grid-column:1/2] [grid-row:2/4]`} />
      <span className="rounded-2 bg-accent [grid-column:2/3] [grid-row:2/3]" />
    </div>
  );
}
