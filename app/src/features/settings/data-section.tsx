import { Check } from "lucide-react";
import { useState } from "react";
import { EngineProblem } from "@/components/engine-problem";
import { Problem } from "@/components/problem";
import { Loading, PanelSkeleton } from "@/components/skeleton";
import { Button } from "@/components/ui/button";
import { pickFolder } from "@/lib/dialogs";
import {
  type Backup,
  type Backups,
  type DataSizes,
  restartEngine,
  useBackups,
  useDataSizes,
  useEngine,
  useExport,
} from "@/lib/engine";
import { openFolder, showInFolder, useExplorer } from "@/lib/explorer";
import { day, madeAt, size } from "@/lib/format";
import { JobsKeptRow } from "./jobs-kept";
import { Row, Rows, Section } from "./panel";
import { type Asked, RestoreCard } from "./restore-card";

/**
 * Settings › Your data: where Tatami's records live (and opening the folder), how long finished
 * jobs are kept (and clearing them), the nightly backups (and putting one back, or an export),
 * and an export of everything.
 */
export function DataSection() {
  const sizes = useDataSizes();
  const backups = useBackups();
  return (
    <Section title="Your data">
      <EngineProblem queries={[sizes, backups]} />
      {!sizes.data ? (
        <Loading label="Loading Your data" queries={[sizes]}>
          <PanelSkeleton rows={3} />
        </Loading>
      ) : (
        <Rows>
          <RecordsRow sizes={sizes.data} />
          <JobsKeptRow />
          <BackupsRow />
          <ExportRow />
        </Rows>
      )}
    </Section>
  );
}

/** The data folder, how much Tatami's records take (its database), and opening the folder. */
function RecordsRow({ sizes }: { sizes: DataSizes }) {
  const explorer = useExplorer();
  return (
    <Row
      label="Records"
      note={
        <>
          <span className="font-mono [overflow-wrap:anywhere]">{sizes.folder}</span> ·{" "}
          <span className="font-mono">{size(sizes.database)}</span>
        </>
      }
      problem={
        explorer.problem && (
          <Problem role="alert" className="text-12.5">
            {explorer.problem}
          </Problem>
        )
      }
    >
      <Button size="sm" onClick={() => explorer.run(() => openFolder(sizes.folder))}>
        Open folder
      </Button>
    </Row>
  );
}

/** The nightly backups: how many are kept and the newest, how today's restore went, and Restore…
 * While the engine starts again to put records back, it says so. */
function BackupsRow() {
  const engine = useEngine();
  const found = useBackups();
  const [open, setOpen] = useState(false);
  const [asked, setAsked] = useState<Asked | null>(null);
  const restarted =
    engine.state === "ready" && engine.token !== asked?.token && found.data !== undefined;
  const restoring = asked !== null && !restarted;
  return (
    <Row
      label="Nightly backups"
      note={
        restoring ? (
          `Tatami is starting again to ${asked.what}.`
        ) : (
          <Kept newest={found.data?.backups[0]} loaded={found.data !== undefined} />
        )
      }
      problem={found.data && !restoring && <Outcome restored={found.data.restored} />}
    >
      <Button size="sm" disabled={!found.data || restoring} onClick={() => setOpen(true)}>
        Restore…
      </Button>
      <RestoreCard
        open={open}
        onOpenChange={setOpen}
        onAsked={(what) => {
          setAsked(what);
          setOpen(false);
          void restartEngine();
        }}
      />
    </Row>
  );
}

/** "The last 7 are kept. Newest: last night at 03:00." */
function Kept({ newest, loaded }: { newest: Backup | undefined; loaded: boolean }) {
  if (!loaded) return <>The last 7 are kept.</>;
  if (!newest)
    return (
      <>
        The last 7 are kept. The first is made tonight at <Time>03:00</Time>.
      </>
    );
  const made = new Date(newest.made);
  if (Number.isNaN(made.getTime())) return <>The last 7 are kept.</>;
  const time = made.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
  const today = made.toDateString() === new Date().toDateString();
  const when = today ? (made.getHours() < 7 ? "last night" : "today") : day(made);
  return (
    <>
      The last 7 are kept. Newest: {when} at <Time>{time}</Time>.
    </>
  );
}

function Time({ children }: { children: string }) {
  return <span className="font-mono">{children}</span>;
}

/** How today's restore went, if there was one today. */
function Outcome({ restored }: { restored: Backups["restored"] }) {
  if (!restored || new Date(restored.at).toDateString() !== new Date().toDateString()) {
    return null;
  }
  const what = / from an export( \(\d+\))?\.db$/.test(restored.name)
    ? "the export"
    : `the backup from ${madeAt(madeOf(restored.name))}`;
  return restored.problem ? (
    <Problem role="alert" className="text-12.5">
      {capitalised(what)} wasn't restored: {restored.problem}
    </Problem>
  ) : (
    <p className="flex items-center gap-2 text-12.5 text-soft">
      <Check size={15} aria-hidden="true" className="shrink-0 text-accent-fg" />
      {what === "the export" ? "Imported the export." : `Restored ${what}.`}
    </p>
  );
}

/** When a backup was made, from its name: "tatami 2026-11-22 0300.db" is "2026-11-22T03:00". */
function madeOf(name: string): string {
  const found = /^tatami (\d{4}-\d{2}-\d{2}) (\d{2})(\d{2})/.exec(name);
  return found ? `${found[1]}T${found[2]}:${found[3]}` : "";
}

function capitalised(words: string): string {
  return words.charAt(0).toUpperCase() + words.slice(1);
}

/** An export of everything, to a folder the owner picks: one zip, and where it went. */
function ExportRow() {
  const exporting = useExport();
  const explorer = useExplorer();
  const [picking, setPicking] = useState(false);
  const done = exporting.data;

  async function exportEverything() {
    setPicking(true);
    try {
      const folder = await pickFolder("Where should the export go?");
      if (folder) exporting.mutate({ path: "/export", body: { folder } });
    } finally {
      setPicking(false);
    }
  }

  const problem = exporting.error?.message ?? explorer.problem;
  return (
    <Row
      label="Export"
      note={
        done ? (
          <>
            <span className="font-mono [overflow-wrap:anywhere]">{done.path}</span> ·{" "}
            <span className="font-mono">{size(done.size)}</span>
          </>
        ) : (
          "One zip with the records, the settings and a list of what's in it."
        )
      }
      problem={
        problem && (
          <Problem role="alert" className="text-12.5">
            {problem}
          </Problem>
        )
      }
    >
      <div className="flex shrink-0 items-center gap-2">
        {done && (
          <Button
            size="sm"
            variant="ghost"
            onClick={() => explorer.run(() => showInFolder(done.path))}
          >
            Show in folder
          </Button>
        )}
        <Button
          size="sm"
          disabled={picking || exporting.isPending}
          onClick={() => void exportEverything()}
        >
          {exporting.isPending ? "Exporting…" : "Export…"}
        </Button>
      </div>
    </Row>
  );
}
