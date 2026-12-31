import { Plus } from "lucide-react";
import { Fragment, type ReactElement, useState } from "react";
import { Panel } from "@/components/panel";
import { Problem } from "@/components/problem";
import { StatusMark } from "@/components/status-mark";
import { Menu, MenuItem } from "@/components/ui/menu";
import { pickFolders, pickVideos } from "@/lib/dialogs";
import { type SourceNode, type Sources, useRemoveSource, useSourcesChange } from "@/lib/engine";
import { bytes } from "@/lib/figures";
import { cn } from "@/lib/utils";
import { type TreeActions, TreeRows } from "./source-tree";

/** Adds what the owner picks in Windows' pickers: folders, or videos one by one. */
export function useAdd() {
  const change = useSourcesChange();
  const [problem, setProblem] = useState<string | null>(null);
  async function add(kind: "folders" | "videos") {
    setProblem(null);
    try {
      const paths =
        kind === "folders"
          ? await pickFolders("Add folders to shrink")
          : await pickVideos("Add videos to shrink");
      if (!paths?.length) return;
      change.mutate(
        { path: "/sources", body: { paths } },
        { onError: (error) => setProblem(error.message) },
      );
    } catch (error) {
      setProblem(`Windows didn't open its picker. ${String(error)}`);
    }
  }
  return { add, problem, adding: change.isPending };
}

/** "Add folders or files": a menu of the two pickers, from the button `trigger` draws. */
export function AddMenu(props: {
  add: (kind: "folders" | "videos") => void;
  trigger: ReactElement;
}) {
  return (
    <Menu trigger={props.trigger} align="center">
      <MenuItem onSelect={() => props.add("folders")}>Folders…</MenuItem>
      <MenuItem onSelect={() => props.add("videos")}>Videos…</MenuItem>
    </Menu>
  );
}

/**
 * Shrink's From: the folders and videos added, as a tree that opens a folder at a time, each with
 * a tick (a folder's for all under it), the counts beside it, and what's left alone greyed with
 * why. All, None and Worth it tick from the roots down. A long tree scrolls in its place.
 */
export function FromPanel({ sources, className }: { sources: Sources; className?: string }) {
  const change = useSourcesChange();
  const removal = useRemoveSource();
  const { add, problem: addProblem, adding } = useAdd();
  const [open, setOpen] = useState<ReadonlySet<string>>(() => {
    const [first] = sources.roots;
    return new Set(first?.kind === "folder" ? [first.path] : []);
  });

  const actions: TreeActions = {
    open,
    reading: sources.reading,
    toggle: (path) =>
      setOpen((now) => {
        const next = new Set(now);
        if (next.has(path)) next.delete(path);
        else next.add(path);
        return next;
      }),
    tick: (node: SourceNode, ticked: boolean) =>
      change.mutate({ path: "/ticks", body: { path: node.path, ticked } }),
    remove: (path) => removal.mutate({ path: `/sources?path=${encodeURIComponent(path)}` }),
  };
  const problem = change.error?.message ?? removal.error?.message ?? addProblem;

  return (
    <Panel aria-labelledby="from-heading" className={cn("flex min-h-0 flex-col", className)}>
      <div className="flex items-center justify-between gap-3 pt-3.5 pr-4 pb-2 pl-4.5">
        <h2 id="from-heading" className="font-semibold text-15">
          From
        </h2>
        <div className="flex items-center gap-0.5 text-13">
          {(
            [
              ["All", "/ticks/all", "Tick every video"],
              ["None", "/ticks/none", "Untick every video"],
              ["Worth it", "/ticks/worth", "Tick only the videos worth shrinking"],
            ] as const
          ).map(([label, path, title], at) => (
            <Fragment key={path}>
              {at > 0 && (
                <span aria-hidden="true" className="text-faint">
                  ·
                </span>
              )}
              <button
                type="button"
                title={title}
                onClick={() => change.mutate({ path })}
                className="press cursor-pointer rounded-full px-2 py-1 font-medium text-accent-fg"
              >
                {label}
              </button>
            </Fragment>
          ))}
        </div>
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto px-2 py-1">
        <ul aria-label="Folders and videos to shrink">
          <TreeRows nodes={sources.roots} depth={0} actions={actions} />
        </ul>
        <div className="px-2 pt-1.5 pb-2">
          <AddMenu
            add={add}
            trigger={
              <button
                type="button"
                disabled={adding}
                className="press flex h-8.5 w-full cursor-pointer items-center justify-center gap-2 rounded-full border border-field-edge border-dashed font-medium text-13.5 text-soft disabled:opacity-50"
              >
                <Plus size={14} strokeWidth={2} aria-hidden="true" />
                Add folders or files
              </button>
            }
          />
        </div>
      </div>

      {problem && (
        <Problem role="alert" className="border-rule border-t px-4.5 py-2.5 text-13">
          {problem} Nothing in your folders was touched.
        </Problem>
      )}
      <div className="flex items-center justify-between gap-4 border-rule border-t px-4.5 py-2.5 text-13 text-muted">
        <span>
          <span className="font-semibold text-fg">
            {sources.ticked} of {sources.videos}
          </span>{" "}
          ticked · <span className="font-mono text-fg">{bytes(sources.tickedBytes)}</span>
        </span>
        {sources.reading ? (
          <span role="status" className="flex items-center gap-2">
            <StatusMark status="working" />
            Reading the videos
          </span>
        ) : (
          sources.leftAlone > 0 && (
            <span>
              {sources.leftAlone}{" "}
              {sources.alreadySmall === sources.leftAlone
                ? "already small, left alone"
                : "left alone"}
            </span>
          )
        )}
      </div>
    </Panel>
  );
}
