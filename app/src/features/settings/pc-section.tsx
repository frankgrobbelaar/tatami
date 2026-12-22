import { RotateCw } from "lucide-react";
import { EngineProblem } from "@/components/engine-problem";
import { Problem } from "@/components/problem";
import { Loading, PanelSkeleton } from "@/components/skeleton";
import { PcRows, PcTesting } from "@/components/this-pc";
import { Button } from "@/components/ui/button";
import { usePc, useTestPc } from "@/lib/engine";
import { Rows, Section } from "./panel";

/**
 * Settings › This PC: each way this PC can shrink a video, tried as Tatami was set up and timed
 * on every video since, and testing it again (after a new graphics card or driver, say). While a
 * test runs, how far it has got, above what the last one found.
 */
export function PcSection() {
  const pc = usePc();
  const test = useTestPc();
  const found = pc.data;
  const testing = found?.testing ?? false;
  return (
    <Section
      title="This PC"
      note="Tried when Tatami was set up, and timed on every video since: the times are this PC's own."
      action={
        <Button
          size="sm"
          disabled={!found || testing || test.isPending}
          onClick={() => test.mutate({ path: "/pc/test" })}
        >
          <RotateCw size={14} strokeWidth={2} aria-hidden="true" />
          {found && !found.checkedAt && !testing ? "Test this PC" : "Test again"}
        </Button>
      }
    >
      <EngineProblem queries={[pc]} />
      {!found ? (
        <Loading label="Loading This PC" queries={[pc]}>
          <PanelSkeleton rows={3} />
        </Loading>
      ) : (
        <Rows>
          {testing && <PcTesting pc={found} className="border-rule border-b" />}
          <PcRows pc={found} />
        </Rows>
      )}
      {test.isError && (
        <Problem role="alert" className="text-13">
          Tatami couldn't test this PC: {test.error.message}
        </Problem>
      )}
    </Section>
  );
}
