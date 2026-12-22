import { useEffect, useRef } from "react";
import { useNavigate } from "react-router";
import { Problem } from "@/components/problem";
import { PanelSkeleton } from "@/components/skeleton";
import { cardWork, PcRows, PcTesting } from "@/components/this-pc";
import { Button } from "@/components/ui/button";
import { type Pc, useChangeSettings, usePc, useSettings, useTestPc } from "@/lib/engine";
import { Footer, Panel } from "./parts";

const BOX = "flex flex-col rounded-card border border-field-edge bg-raised";

/**
 * Setup's last step, once ffmpeg is here: Tatami tests this PC by itself (each way it can shrink
 * a video, then timing what works), shows how far it has got, then what it found, as Settings ›
 * This PC shows it. A PC without a graphics card that makes HEVC 10-bit carries on too: the
 * processor does the work, more slowly. Then setup is done.
 */
export function PcStep() {
  const pc = usePc();
  const settings = useSettings(); // Finish keeps them, setUp too
  const test = useTestPc();
  const changes = useChangeSettings();
  const navigate = useNavigate();
  const found = pc.data;
  const testing = (found?.testing ?? false) || test.isPending;
  useTestOnce(found, test.mutate);

  function finish() {
    changes.change({ setUp: true }, { onSuccess: () => void navigate("/", { replace: true }) });
  }

  return (
    <Panel
      title="This PC"
      labelledBy="pc-title"
      intro="Tatami tries each way this PC can shrink a video, then times what works, so every time it tells you is this PC's own. It takes a minute or two."
    >
      {!found ? (
        <PanelSkeleton rows={3} />
      ) : (
        <>
          {(testing || found.checkedAt) && (
            <div className={BOX}>
              {testing && (
                <PcTesting pc={found} className={found.checkedAt ? "border-rule border-b" : ""} />
              )}
              {found.checkedAt && <PcRows pc={found} />}
            </div>
          )}
          {!testing && found.checkedAt && <ProcessorNote pc={found} />}
          {!testing && !found.checkedAt && (
            <div className="flex flex-wrap items-center justify-between gap-3">
              <p className="text-14 text-soft">Tatami hasn't tested this PC yet.</p>
              <Button size="sm" onClick={() => test.mutate({ path: "/pc/test" })}>
                Test this PC
              </Button>
            </div>
          )}
        </>
      )}
      {test.isError && (
        <Problem role="alert" className="text-13">
          Tatami couldn't test this PC: {test.error.message}
        </Problem>
      )}
      {changes.error && (
        <Problem role="alert" className="text-13">
          Setup couldn't finish: {changes.error.message}
        </Problem>
      )}
      <Footer note="Settings › This PC can test it again, after a new graphics card, say.">
        <Button
          variant="primary"
          disabled={!found || !settings.data || testing || changes.isPending}
          onClick={finish}
        >
          Finish
        </Button>
      </Footer>
    </Panel>
  );
}

/** Tests this PC once, as the step opens, unless it's been timed or a test is under way. */
function useTestOnce(found: Pc | undefined, start: ReturnType<typeof useTestPc>["mutate"]) {
  const asked = useRef(false);
  const due = found !== undefined && !found.timedAt && !found.testing;
  useEffect(() => {
    if (!due || asked.current) return;
    asked.current = true;
    start({ path: "/pc/test" });
  }, [due, start]);
}

/** On a PC whose graphics can't make HEVC 10-bit, plainly: the processor will do the work. */
function ProcessorNote({ pc }: { pc: Pc }) {
  const card = cardWork(pc);
  if (card.hevc !== false) return null;
  const why = pc.card
    ? `The ${pc.card.name} can't make HEVC 10-bit, so the processor will shrink your videos.`
    : "There's no graphics card here, so the processor will shrink your videos.";
  return (
    <p className="text-14 text-soft">
      {why} It makes AV1 copies, as good to look at and smaller, but slowly: hours a film.
    </p>
  );
}
