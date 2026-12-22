import { useState } from "react";
import { Panel } from "@/components/panel";
import { Problem } from "@/components/problem";
import { Button } from "@/components/ui/button";
import { restartEngine, useEngine } from "@/lib/engine";

/** What a screen asked the engine for: the parts of a query result a problem needs. */
interface Asked {
  isError: boolean;
  isFetching: boolean;
  error: Error | null;
  refetch: () => Promise<unknown>;
}

const PANEL = "flex animate-fade-up flex-col gap-3 px-5.5 pt-3.5 pb-4";

/**
 * Why a screen's data isn't there: the engine isn't running, or it couldn't answer. Names the
 * problem, says what Tatami did, and offers the next step. Shows nothing while all is well.
 */
export function EngineProblem({ queries }: { queries: Asked[] }) {
  const engine = useEngine();
  if (engine.state === "failed") {
    return <EngineFailed message={engine.message} details={engine.details} />;
  }
  const failed = queries.filter((query) => query.isError);
  const [first] = failed;
  if (!first) return null;
  return (
    <Panel role="alert" className={PANEL}>
      <Problem>
        <strong className="font-semibold">Tatami couldn't load this screen.</strong>{" "}
        {first.error?.message} Nothing in your folders was touched.
      </Problem>
      <div>
        <Button
          variant="primary"
          size="sm"
          disabled={failed.some((query) => query.isFetching)}
          onClick={() => {
            for (const query of failed) void query.refetch();
          }}
        >
          Try again
        </Button>
      </div>
    </Panel>
  );
}

/** The engine isn't running: say so, say what Tatami did, offer the next step. */
function EngineFailed({ message, details }: { message: string; details: string }) {
  const [retrying, setRetrying] = useState(false);

  return (
    <Panel role="alert" className={PANEL}>
      <Problem>
        <strong className="font-semibold">Tatami's engine isn't running.</strong> {message} Nothing
        in your folders was touched.
      </Problem>
      {details && (
        <pre className="max-h-40 overflow-auto rounded-field bg-well px-3 py-2.5 font-mono text-11 text-muted leading-[1.7]">
          {details}
        </pre>
      )}
      <div className="flex flex-wrap gap-2">
        <Button
          variant="primary"
          size="sm"
          disabled={retrying}
          onClick={() => {
            setRetrying(true);
            restartEngine().finally(() => setRetrying(false));
          }}
        >
          Try again
        </Button>
        {details && (
          <Button variant="ghost" size="sm" onClick={() => navigator.clipboard.writeText(details)}>
            Copy details
          </Button>
        )}
      </div>
    </Panel>
  );
}
