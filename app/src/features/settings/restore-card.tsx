import { RadioGroup } from "radix-ui";
import { useState } from "react";
import { Problem } from "@/components/problem";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogBody,
  DialogContent,
  DialogFooter,
  DialogHeader,
} from "@/components/ui/dialog";
import { pickExport } from "@/lib/dialogs";
import {
  type Backup,
  useBackUp,
  useBackups,
  useEngine,
  useImportExport,
  useRestoreBackup,
} from "@/lib/engine";
import { madeAt, size, split } from "@/lib/format";
import { cn } from "@/lib/utils";

/** What putting records back asked the engine for, said as it starts again: "restore the backup
 * from yesterday 03:00". */
export type Asked = { what: string; token: string };

const EXPORT = "export"; // the export picked, among the backups to choose from

/**
 * Settings › Your data › Restore…: a card with the backups to go back to, newest first, an export
 * to bring back instead, and a backup made now. Putting records back happens as the engine starts
 * again, which the row asks for once the engine has it (`onAsked`). Each time it opens, nothing is
 * chosen yet.
 */
export function RestoreCard(props: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onAsked: (asked: Asked) => void;
}) {
  return (
    <Dialog open={props.open} onOpenChange={props.onOpenChange}>
      <DialogContent>
        <Restore onAsked={props.onAsked} onCancel={() => props.onOpenChange(false)} />
      </DialogContent>
    </Dialog>
  );
}

/** The card's own: drawn while it's open, so what was chosen goes with it as it closes. */
function Restore(props: { onAsked: (asked: Asked) => void; onCancel: () => void }) {
  const engine = useEngine();
  const found = useBackups();
  const backUp = useBackUp();
  const restore = useRestoreBackup();
  const importing = useImportExport();
  const [chosen, setChosen] = useState<string | null>(null);
  const [picked, setPicked] = useState<string | null>(null); // an export's path
  const [picking, setPicking] = useState(false);
  const list = found.data?.backups ?? [];
  const problem = restore.error ?? importing.error ?? backUp.error ?? found.error;
  const busy = restore.isPending || importing.isPending;

  async function chooseExport() {
    setPicking(true);
    try {
      const path = await pickExport("Which Tatami export should Tatami bring back?");
      if (path) {
        setPicked(path);
        setChosen(EXPORT);
      }
    } finally {
      setPicking(false);
    }
  }

  function putBack() {
    if (!chosen || engine.state !== "ready") return;
    const { token } = engine;
    if (chosen === EXPORT && picked) {
      importing.mutate(
        { path: "/backups/import", body: { path: picked } },
        { onSuccess: () => props.onAsked({ what: `import ${split(picked)[0]}`, token }) },
      );
      return;
    }
    const backup = list.find((each) => each.name === chosen);
    if (!backup) return;
    restore.mutate(
      { path: `/backups/${encodeURIComponent(backup.name)}/restore` },
      {
        onSuccess: () =>
          props.onAsked({ what: `restore the backup from ${madeAt(backup.made)}`, token }),
      },
    );
  }

  return (
    <>
      <DialogHeader
        title="Restore your records"
        description="Tatami's records go back to a backup, or to an export. Your videos stay as they are."
      />
      {/* Room above the first backup for its focus ring, which the body's scroll would clip. */}
      <DialogBody className="pt-2">
        {list.length === 0 && !picked && found.data && (
          <p className="text-13 text-soft">No backup yet. The first is made tonight at 03:00.</p>
        )}
        {(list.length > 0 || picked) && (
          <RadioGroup.Root
            aria-label="What to restore"
            value={chosen ?? ""}
            onValueChange={setChosen}
            className="flex flex-col gap-1"
          >
            {list.map((backup) => (
              <Choice key={backup.name} value={backup.name} chosen={chosen} {...words(backup)} />
            ))}
            {picked && (
              <Choice value={EXPORT} chosen={chosen} name={split(picked)[0]} kind="an export" />
            )}
          </RadioGroup.Root>
        )}
        <div>
          <Button size="sm" variant="ghost" disabled={picking} onClick={() => void chooseExport()}>
            {picked ? "Choose another export…" : "Choose an export…"}
          </Button>
        </div>
        <p className="text-12.5 text-muted">
          {chosen === EXPORT
            ? "Tatami's records become the export's, your settings too. "
            : "Tatami's records go back to then. "}
          What Tatami knows now is backed up first, so you can come back to it.
        </p>
        {problem && (
          <Problem role="alert" className="text-13">
            {problem.message}
          </Problem>
        )}
      </DialogBody>
      <DialogFooter>
        <Button
          size="sm"
          variant="ghost"
          disabled={!found.data || backUp.isPending}
          onClick={() => backUp.mutate({ path: "/backups" })}
        >
          {backUp.isPending ? "Backing up…" : "Back up now"}
        </Button>
        <div className="flex items-center gap-2">
          <Button size="sm" variant="ghost" onClick={props.onCancel}>
            Cancel
          </Button>
          <Button size="sm" variant="primary" disabled={!chosen || busy} onClick={putBack}>
            {chosen === EXPORT ? "Import it" : "Restore it"}
          </Button>
        </div>
      </DialogFooter>
    </>
  );
}

/** A backup as it's chosen: when it was made, what kind it is when it isn't a nightly one, and
 * its size. */
function words(backup: Backup): { name: string; kind: string | null; size: string } {
  const made = madeAt(backup.made);
  return {
    name: made.charAt(0).toUpperCase() + made.slice(1),
    kind: backup.beforeRestoring
      ? "before a restore"
      : backup.fromExport
        ? "from an export"
        : backup.byHand
          ? "by hand"
          : null,
    size: size(backup.size),
  };
}

function Choice(props: {
  value: string;
  chosen: string | null;
  name: string;
  kind: string | null;
  size?: string;
}) {
  const on = props.chosen === props.value;
  return (
    <RadioGroup.Item
      value={props.value}
      aria-label={`${props.name}${props.kind ? ` · ${props.kind}` : ""}${props.size ? `, ${props.size}` : ""}`}
      className={cn(
        "press flex min-h-10 cursor-pointer items-center gap-3 rounded-card px-3 text-left text-14",
        on ? "bg-accent-soft font-semibold text-fg" : "font-medium text-soft",
      )}
    >
      <Dot on={on} />
      <span className="min-w-0 flex-1 [overflow-wrap:anywhere]">
        {props.name}
        {props.kind && <span className="font-medium text-12 text-muted"> · {props.kind}</span>}
      </span>
      {props.size && <span className="font-mono text-12 text-muted">{props.size}</span>}
    </RadioGroup.Item>
  );
}

/** A radio's dot: the accent with a hole when chosen, an empty ring in the waiting colour when
 * not. */
function Dot({ on }: { on: boolean }) {
  return on ? (
    <span
      aria-hidden="true"
      className="inline-flex size-4 shrink-0 items-center justify-center rounded-full bg-accent"
    >
      <span className="size-1.5 rounded-full bg-on-accent" />
    </span>
  ) : (
    <span aria-hidden="true" className="size-4 shrink-0 rounded-full border-[1.5px] border-wait" />
  );
}
