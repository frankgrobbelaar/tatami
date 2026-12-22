import { useId } from "react";
import { Panel as Card } from "@/components/panel";
import { cn } from "@/lib/utils";

/** One of Settings' panels: a title, a note under it, an action beside it. */
export function Panel(props: {
  title: string;
  note?: React.ReactNode;
  action?: React.ReactNode;
  className?: string;
  children: React.ReactNode;
}) {
  const id = useId();
  return (
    <Card
      aria-labelledby={id}
      className={cn("flex animate-fade-up flex-col gap-3 px-5.5 pt-3.5 pb-4", props.className)}
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex min-w-0 flex-col gap-0.5">
          <h2 id={id} className="font-semibold text-15">
            {props.title}
          </h2>
          {props.note && <span className="text-12.5 text-muted">{props.note}</span>}
        </div>
        {props.action}
      </div>
      {props.children}
    </Card>
  );
}

/** A row of a panel below a rule that runs the panel's width, as the boards draw Settings. */
export const ROW = "-mx-5.5 border-rule border-t px-5.5 pt-3";
