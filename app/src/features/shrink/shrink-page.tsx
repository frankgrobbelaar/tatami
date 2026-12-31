import { ArrowRight, Plus } from "lucide-react";
import { Navigate } from "react-router";
import { EmptyState, MatsIllustration } from "@/components/empty-state";
import { EngineProblem } from "@/components/engine-problem";
import { Panel } from "@/components/panel";
import { Problem } from "@/components/problem";
import { Loading, PanelSkeleton, Skeleton } from "@/components/skeleton";
import { Button } from "@/components/ui/button";
import {
  type Choices,
  type Plan,
  type Sources,
  useAfterDrives,
  useAfterReading,
  useChoices,
  useEngine,
  usePlan,
  useSettings,
  useSources,
} from "@/lib/engine";
import { ChoicePills } from "./choice-pills";
import { useChosen } from "./chosen";
import { AddMenu, FromPanel, useAdd } from "./from-panel";
import { PlanPanel } from "./plan-panel";
import { ToPanel } from "./to-panel";

/**
 * Shrink, Tatami's first page: what to shrink (From), where the smaller copies go (To), how, and
 * what it all comes to on this PC, with Start tonight and Start now. Until setup is done, it
 * leads there.
 */
export function ShrinkPage() {
  const engine = useEngine();
  const settings = useSettings();
  const sources = useSources();
  const choices = useChoices();
  const plan = usePlan();
  useAfterReading(sources.data?.reading);
  useAfterDrives(plan.data?.away);

  if (settings.data && !settings.data.setUp) return <Navigate to="/setup" replace />;

  const ready = sources.data && choices.data;
  return (
    <>
      <header className="page-top flex animate-fade-up flex-col gap-1">
        <h1 className="type-title">Shrink</h1>
        <p className="text-14 text-muted">Smaller videos that look and sound the same.</p>
      </header>

      <EngineProblem queries={[settings, sources, choices, plan]} />
      {!ready && (
        <Loading label="Loading Shrink" queries={[settings, sources, choices]}>
          <ShrinkSkeleton />
        </Loading>
      )}
      {engine.state !== "failed" &&
        sources.data &&
        choices.data &&
        (sources.data.roots.length === 0 ? (
          <NothingAdded />
        ) : (
          <Shrinking sources={sources.data} saved={choices.data} plan={plan.data} />
        ))}
    </>
  );
}

function Shrinking(props: { sources: Sources; saved: Choices; plan: Plan | undefined }) {
  const { shown, choose, problem } = useChosen(props.saved);
  const choices = shown ?? props.saved;
  return (
    <>
      <div className="flex animate-fade-up flex-col gap-4 standard:h-85 standard:flex-row standard:gap-0">
        <FromPanel
          sources={props.sources}
          className="h-85 min-w-0 standard:h-auto standard:flex-[1.25]"
        />
        <span
          aria-hidden="true"
          className="hidden w-7 shrink-0 items-center justify-center text-faint standard:flex"
        >
          <ArrowRight size={22} strokeWidth={1.8} />
        </span>
        <ToPanel
          choices={choices}
          choose={choose}
          problem={problem}
          className="standard:min-w-0 standard:flex-1"
        />
      </div>
      <ChoicePills choices={choices} choose={choose} plan={props.plan} />
      {props.plan ? (
        <PlanPanel plan={props.plan} choices={choices} />
      ) : (
        <Loading label="Working out what it comes to" queries={[]}>
          <PanelSkeleton rows={2} />
        </Loading>
      )}
    </>
  );
}

/** Nothing added yet: what Shrink is for, and the one thing to do. */
function NothingAdded() {
  const { add, problem, adding } = useAdd();
  return (
    <>
      <EmptyState
        title="Add the videos to shrink"
        illustration={<MatsIllustration />}
        action={
          <AddMenu
            add={add}
            trigger={
              <Button variant="primary" disabled={adding}>
                <Plus size={16} strokeWidth={2.2} aria-hidden="true" />
                Add folders or files
              </Button>
            }
          />
        }
        note="Tatami changes nothing until you start a job."
      >
        Folders on any drive, or single videos. Tatami reads each one and makes a smaller copy that
        looks and sounds the same.
      </EmptyState>
      {problem && (
        <Problem role="alert" className="self-center text-13">
          {problem}
        </Problem>
      )}
    </>
  );
}

/** Shrink's shape while it loads: From and To, the pills, and the numbers. */
function ShrinkSkeleton() {
  return (
    <>
      <div className="flex flex-col gap-4 standard:h-85 standard:flex-row standard:gap-7">
        <PanelSkeleton rows={6} className="standard:flex-[1.25]" />
        <PanelSkeleton rows={3} className="standard:flex-1" />
      </div>
      <div className="flex gap-2.5">
        {["quality", "format", "sound"].map((pill) => (
          <Skeleton key={pill} className="h-10 w-40 rounded-full" />
        ))}
      </div>
      <Panel className="flex h-46 items-end gap-8 px-6 py-4.5">
        <Skeleton className="h-9 w-56" />
        <Skeleton className="h-3 flex-1" />
        <Skeleton className="h-11 w-56 rounded-full" />
      </Panel>
    </>
  );
}
