import { type ReactNode, useId } from "react";
import { Panel } from "@/components/panel";
import { cn } from "@/lib/utils";

/**
 * One of Settings' sections, as the boards draw them: its title outside its panels, in the
 * display face at 20 px, with a line under it (`note`) or beside it (`beside`), and an action at
 * its end; then its panels.
 */
export function Section(props: {
  title: string;
  note?: ReactNode;
  beside?: ReactNode;
  action?: ReactNode;
  children: ReactNode;
}) {
  const id = useId();
  return (
    <section aria-labelledby={id} className="flex animate-fade-up flex-col gap-3.5">
      <div
        className={cn(
          "flex flex-wrap justify-between gap-x-4 gap-y-1.5",
          props.action ? "items-center" : "-mb-0.5 items-baseline",
        )}
      >
        <div className="flex min-w-0 flex-col gap-0.5">
          <h2 id={id} className="type-heading">
            {props.title}
          </h2>
          {props.note && <p className="text-13 text-muted">{props.note}</p>}
        </div>
        {props.beside && <p className="text-13 text-muted">{props.beside}</p>}
        {props.action}
      </div>
      {props.children}
    </section>
  );
}

/** A panel of rows, each below a rule that runs the panel's width. */
export function Rows({ className, children }: { className?: string; children: ReactNode }) {
  return <Panel className={cn("flex flex-col", className)}>{children}</Panel>;
}

/** A row's place in its panel: the board's padding, and a rule above all but the first. */
export const ROW = "border-rule border-t px-4.5 py-2.75 first:border-t-0";

/**
 * A row: its name with what it means under it, its control at the end (wrapping under it in a
 * narrow window), and what went wrong with it, under both.
 */
export function Row(props: {
  label: ReactNode;
  note?: ReactNode;
  /** The control's id, when the row's name labels it (a `<label>`). */
  labelFor?: string;
  /** The note's id, for the control to be described by it. */
  noteId?: string;
  problem?: ReactNode;
  className?: string;
  children?: ReactNode;
}) {
  return (
    <div className={cn(ROW, "flex flex-col gap-2", props.className)}>
      <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2.5">
        <div className="flex min-w-0 flex-[1_1_240px] flex-col gap-px">
          {props.labelFor ? (
            <label htmlFor={props.labelFor} className="cursor-pointer font-semibold">
              {props.label}
            </label>
          ) : (
            <span className="font-semibold">{props.label}</span>
          )}
          {props.note && (
            <span id={props.noteId} className="text-12.5 text-muted">
              {props.note}
            </span>
          )}
        </div>
        {props.children}
      </div>
      {props.problem}
    </div>
  );
}
