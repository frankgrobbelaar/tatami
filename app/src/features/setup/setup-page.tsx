import { EngineProblem } from "@/components/engine-problem";
import { TitleBar } from "@/components/shell/title-bar";
import { useHealth, usePc, useSettings, useTools } from "@/lib/engine";
import { PcStep } from "./pc-step";
import { ToolsStep, useToolsReady } from "./tools-step";

/** First run: the tools Tatami needs, fetched once; then this PC, tested; and then Shrink. */
export function SetupPage() {
  // Everything the steps show, so one place can say when the engine couldn't give it.
  const queries = [useHealth(), useSettings(), useTools(), usePc()];
  const ready = useToolsReady();

  return (
    <div className="flex h-screen flex-col overflow-hidden">
      <TitleBar title="Tatami setup" />
      <div className="flex-1 overflow-y-auto">
        <main className="mx-auto flex w-full max-w-250 flex-col gap-7 px-6 pt-6 pb-16">
          <header className="flex animate-fade-up flex-col gap-2">
            <span className="type-eyebrow">First run</span>
            <h1 className="type-hero">Welcome to Tatami</h1>
            <p className="max-w-170 text-15 text-muted">
              Two quick steps. Nothing on this PC changes until you review it.
            </p>
          </header>

          <EngineProblem queries={queries} />
          <ToolsStep />
          {ready ? <PcStep /> : <NextStep />}

          <p className="text-13 text-faint">
            Tatami never uploads your videos. It only goes online to fetch its tools and to check
            for updates.
          </p>
        </main>
      </div>
    </div>
  );
}

/** The step that comes once the tools are here, drawn dashed till then. */
function NextStep() {
  return (
    <section
      aria-label="Next: This PC"
      className="flex flex-col gap-1 rounded-panel border border-field-edge border-dashed px-6 py-5"
    >
      <h2 className="type-heading text-muted">This PC</h2>
      <p className="text-14 text-faint">
        Once the tools are here, Tatami tries what this PC can do: a minute or two.
      </p>
    </section>
  );
}
